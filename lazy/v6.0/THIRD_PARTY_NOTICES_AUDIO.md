# Third-party audio processing notices

LAZY 6.0.16 adds optional local speech-processing components:

- **Echoff 0.3.0** — MIT License. https://github.com/KoljaB/echoff
- **LiveKit Python SDK 1.1.18** — Apache License 2.0. https://github.com/livekit/python-sdks
- **PyAudioWPatch 0.2.12.8** — Apache License 2.0. https://github.com/s0d3s/PyAudioWPatch
- **voice-denoisers 0.3.0** — MIT License. https://github.com/di-osc/Denoise.rs
- **Hush model weights** bundled by voice-denoisers — Apache License 2.0; the package includes the model's Hush-LICENSE file. https://huggingface.co/weya-ai/hush
- **soxr 1.2.0** — LGPL-2.1-or-later. https://github.com/chirlu/soxr

All audio processing runs on the Windows PC. LAZY does not send microphone or speaker audio to these projects or to a cloud service. The audio pipeline does not create diagnostic WAVs or audio recordings.
