"""Bounded, local-only echo cancellation and speech denoising for LAZY.

No audio is written to disk. Echoff's raw microphone/reference blocks are passed
through synchronously and released; only a small bounded queue of AEC-cleaned
frames is retained for Hush and Vosk.
"""
from __future__ import annotations

import queue
import threading
import time
from typing import Any

AEC_RATE = 48_000
ASR_RATE = 16_000
AEC_BLOCK_SECONDS = 0.020
AEC_OUTPUT_QUEUE_FRAMES = 6  # 120 ms maximum of cleaned float32 audio.


class LocalVoiceAudioPipeline:
    """WASAPI loopback AEC -> Hush speech denoising -> 16 kHz PCM for Vosk."""

    def __init__(self, *, output_queue_frames: int = AEC_OUTPUT_QUEUE_FRAMES) -> None:
        if output_queue_frames < 1 or output_queue_frames > 12:
            raise ValueError("output_queue_frames must be between 1 and 12")
        self._frames: queue.Queue[tuple[float, ...]] = queue.Queue(maxsize=output_queue_frames)
        self._capture: Any | None = None
        self._keepalive: Any | None = None
        self._denoiser: Any | None = None
        self._resampler: Any | None = None
        self._numpy: Any | None = None
        self._running = False
        self._closed = False
        self._lock = threading.Lock()
        self.dropped_clean_frames = 0
        self.processed_frames = 0

    @staticmethod
    def _write_silence(outdata: Any, frames: int, timing: Any, status: Any) -> None:
        # A silent render stream keeps Windows WASAPI loopback callbacks active
        # when no application is currently playing audio. It produces no sound.
        outdata.fill(0)

    def _on_aec_frame(self, frame: Any) -> None:
        # Do not retain AecFrame: it also contains raw microphone and speaker
        # samples. Copy only the cleaned microphone samples into a tiny queue.
        cleaned = tuple(frame.microphone_clean)
        try:
            self._frames.put_nowait(cleaned)
        except queue.Full:
            try:
                self._frames.get_nowait()
            except queue.Empty:
                pass
            with self._lock:
                self.dropped_clean_frames += 1
            try:
                self._frames.put_nowait(cleaned)
            except queue.Full:
                with self._lock:
                    self.dropped_clean_frames += 1

    def start(self) -> None:
        if self._closed:
            raise RuntimeError("The local voice audio pipeline has been closed.")
        if self._running:
            return
        try:
            import numpy as np
            import sounddevice as sd
            import soxr
            from denoise_rs import Hush
            from echoff import AecCapture, AecConfig

            self._numpy = np
            self._denoiser = Hush()
            self._resampler = soxr.ResampleStream(
                AEC_RATE, ASR_RATE, 1, dtype="float32"
            )

            # The output is digital silence. Its only purpose is to keep the
            # Windows render endpoint active so WASAPI loopback remains clocked.
            output_info = sd.query_devices(kind="output")
            output_channels = min(2, int(output_info.get("max_output_channels") or 0))
            if output_channels < 1:
                raise RuntimeError("No default Windows playback endpoint is available for loopback reference.")
            self._keepalive = sd.OutputStream(
                samplerate=AEC_RATE,
                blocksize=960,
                channels=output_channels,
                dtype="float32",
                callback=self._write_silence,
            )
            self._keepalive.start()

            config = AecConfig(
                sample_rate=AEC_RATE,
                channels=1,
                block_duration_s=AEC_BLOCK_SECONDS,
                stream_delay_ms=50,
                noise_suppression=False,
                high_pass_filter=True,
                automatic_gain_control=False,
                queue_fatal_s=0.5,
                startup_timeout_s=5.0,
            )
            self._capture = AecCapture(
                config,
                on_frame=self._on_aec_frame,
                output_dir=None,
                console_diagnostics=False,
            )
            self._capture.start()
            self._running = True
        except Exception as exc:
            self.stop()
            raise RuntimeError(
                "Local echo cancellation and Hush could not start. "
                "LAZY will not fall back to unfiltered microphone audio: "
                f"{exc}"
            ) from exc

    def read_pcm(self, timeout: float = 0.2) -> bytes | None:
        """Return one short 16 kHz Hush-cleaned PCM16 frame, or None on timeout."""
        if not self._running:
            raise RuntimeError("The local voice audio pipeline is not running.")
        deadline = time.monotonic() + max(0.0, timeout)
        while self._running:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return None
            try:
                cleaned_48k = self._frames.get(timeout=remaining)
            except queue.Empty:
                return None
            try:
                incoming = self._numpy.asarray(cleaned_48k, dtype=self._numpy.float32)
                at_16k = self._resampler.resample_chunk(incoming, last=False)
                del cleaned_48k, incoming
                if at_16k.size == 0:
                    continue
                enhanced = self._denoiser.push(at_16k)
                del at_16k
                if enhanced.size == 0:
                    continue
                pcm = (
                    self._numpy.clip(enhanced, -1.0, 1.0) * 32767.0
                ).astype(self._numpy.int16).tobytes()
                del enhanced
                with self._lock:
                    self.processed_frames += 1
                return pcm
            except Exception as exc:
                self.stop()
                raise RuntimeError(f"Local voice filtering failed: {exc}") from exc
        return None

    def clear_pending_audio(self) -> None:
        """Discard queued cleaned frames; raw microphone audio is never queued."""
        while True:
            try:
                self._frames.get_nowait()
            except queue.Empty:
                return

    def status(self) -> dict[str, int | bool]:
        with self._lock:
            return {
                "running": self._running,
                "queued_clean_frames": self._frames.qsize(),
                "max_clean_frames": self._frames.maxsize,
                "queued_clean_audio_ms": self._frames.qsize() * 20,
                "max_queued_clean_audio_ms": self._frames.maxsize * 20,
                "aec_capture_queue_limit_ms": 500,
                "dropped_clean_frames": self.dropped_clean_frames,
                "processed_frames": self.processed_frames,
                "records_to_disk": False,
            }

    def stop(self) -> None:
        self._running = False
        capture, self._capture = self._capture, None
        if capture is not None:
            try:
                capture.stop()
            except Exception:
                pass
        keepalive, self._keepalive = self._keepalive, None
        if keepalive is not None:
            try:
                keepalive.stop()
            except Exception:
                pass
            try:
                keepalive.close()
            except Exception:
                pass
        denoiser, self._denoiser = self._denoiser, None
        if denoiser is not None:
            try:
                # close() discards the denoiser's pending audio buffer.
                denoiser.close()
            except Exception:
                pass
        self._resampler = None
        self._numpy = None
        self.clear_pending_audio()

    def close(self) -> None:
        self.stop()
        self._closed = True
