#!/usr/bin/env python3
"""Run a safe, repeatable LAZY 6.0.9 local performance benchmark.

This runner measures the running LAZY API and local Ollama inference. It does
not launch applications, type into the desktop, change settings, install
software, or alter GPU/model configuration.
"""
from __future__ import annotations

import argparse
import base64
import json
import math
import os
import platform
import statistics
import struct
import subprocess
import sys
import time
import urllib.error
import urllib.request
import uuid
import zlib
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

DEFAULT_LAZY_URL = "http://127.0.0.1:8766"
DEFAULT_OLLAMA_URL = "http://127.0.0.1:11434"
TEXT_MODEL = os.getenv("CHAT_MODEL", "qwen2.5:3b")
VISION_MODEL = os.getenv("VISION_MODEL", "qwen2.5vl:3b")
def make_red_square_png() -> str:
    """Create a deterministic 64x64 red PNG using only the Python standard library."""
    def chunk(kind: bytes, payload: bytes) -> bytes:
        body = kind + payload
        return struct.pack(">I", len(payload)) + body + struct.pack(">I", zlib.crc32(body) & 0xffffffff)
    width = height = 64
    scanline = bytes([0]) + (bytes([255, 0, 0]) * width)
    raw = scanline * height
    png = (bytes.fromhex("89504e470d0a1a0a")
           + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(raw))
           + chunk(b"IEND", b""))
    return base64.b64encode(png).decode("ascii")


def request_json(url: str, payload: dict[str, Any] | None = None, timeout: float = 90) -> dict[str, Any]:
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(
        url, data=data, headers={"Content-Type": "application/json"},
        method="GET" if payload is None else "POST",
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


def timed_request(url: str, payload: dict[str, Any] | None = None, timeout: float = 90):
    started = time.perf_counter()
    result = request_json(url, payload, timeout)
    return time.perf_counter() - started, result


def mean_or_none(values: list[float]) -> float | None:
    return round(statistics.mean(values), 4) if values else None


def percentile_95(values: list[float]) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    return round(ordered[min(len(ordered) - 1, math.ceil(0.95 * len(ordered)) - 1)], 4)


def safe_host_metadata() -> dict[str, Any]:
    """Collect model names and capacity only; never collect serials, IDs or usernames."""
    data: dict[str, Any] = {
        "os": platform.platform(),
        "python_version": platform.python_version(),
        "cpu": {"model": platform.processor() or "Not reported", "cores": os.cpu_count() or 1,
                "threads": os.cpu_count() or 1},
        "ram_gib": 0.0,
        "motherboard": None,
        "gpus": [],
    }
    if sys.platform == "win32":
        command = (
            "$proc=Get-CimInstance Win32_Processor | Select-Object -First 1;"
            "$os=Get-CimInstance Win32_OperatingSystem;"
            "$gpu=Get-CimInstance Win32_VideoController | Select-Object Name,DriverVersion;"
            "$ram=[math]::Round($os.TotalVisibleMemorySize/1MB,2);"
            "@{cpu=$proc.Name;cores=$proc.NumberOfCores;threads=$proc.NumberOfLogicalProcessors;ram_gib=$ram;gpus=@($gpu)} | ConvertTo-Json -Compress -Depth 4"
        )
        try:
            completed = subprocess.run(
                ["powershell", "-NoProfile", "-NonInteractive", "-Command", command],
                capture_output=True, text=True, timeout=8, check=True,
            )
            raw = json.loads(completed.stdout.strip())
            if raw.get("cpu"):
                data["cpu"]["model"] = raw["cpu"]
                data["cpu"]["cores"] = int(raw.get("cores") or data["cpu"]["cores"])
                data["cpu"]["threads"] = int(raw.get("threads") or data["cpu"]["threads"])
            data["ram_gib"] = float(raw.get("ram_gib") or 0)
            gpus = raw.get("gpus") or []
            if isinstance(gpus, dict):
                gpus = [gpus]
            data["gpus"] = [
                {"name": item.get("Name", "Unknown GPU"),
                 "driver_version": item.get("DriverVersion") or None}
                for item in gpus if isinstance(item, dict)
            ]
        except (OSError, subprocess.SubprocessError, ValueError, json.JSONDecodeError):
            data["metadata_note"] = "Some Windows hardware metadata could not be read."
    return data


def benchmark_generate(ollama_url: str, model: str, prompt: str,
                       runs: int, images: list[str] | None = None) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "model": model, "prompt": prompt, "stream": False, "keep_alive": "5m",
        "options": {"temperature": 0, "num_predict": 64},
    }
    if images:
        payload["images"] = images

    # Warm-up is deliberately excluded from measured averages.
    request_json(ollama_url + "/api/generate", payload, timeout=180)
    samples = []
    for _ in range(runs):
        wall, result = timed_request(ollama_url + "/api/generate", payload, timeout=180)
        eval_count = int(result.get("eval_count") or 0)
        eval_duration = int(result.get("eval_duration") or 0)
        prompt_count = int(result.get("prompt_eval_count") or 0)
        prompt_duration = int(result.get("prompt_eval_duration") or 0)
        samples.append({
            "wall_seconds": round(wall, 4),
            "model_load_seconds": round((result.get("load_duration") or 0) / 1e9, 4),
            "prompt_tokens": prompt_count,
            "generated_tokens": eval_count,
            "generation_tokens_per_second": round(eval_count / (eval_duration / 1e9), 3)
                if eval_duration > 0 else None,
            "prompt_tokens_per_second": round(prompt_count / (prompt_duration / 1e9), 3)
                if prompt_duration > 0 else None,
        })
    speeds = [s["generation_tokens_per_second"] for s in samples
              if s["generation_tokens_per_second"] is not None]
    walls = [s["wall_seconds"] for s in samples]
    return {
        "model": model, "warmup_runs": 1, "runs": samples,
        "average_wall_seconds": mean_or_none(walls),
        "median_wall_seconds": round(statistics.median(walls), 4),
        "p95_wall_seconds": percentile_95(walls),
        "average_generation_tokens_per_second": mean_or_none(speeds),
        "average_prompt_tokens_per_second": mean_or_none([
            s["prompt_tokens_per_second"] for s in samples
            if s["prompt_tokens_per_second"] is not None
        ]),
    }


def validate_local_url(url: str, label: str) -> str:
    parsed = urlparse(url)
    if parsed.scheme != "http" or parsed.hostname not in {"127.0.0.1", "::1", "localhost"}:
        raise ValueError(label + " must be an HTTP localhost URL; remote endpoints are not allowed.")
    return url.rstrip("/")


def run_benchmark(lazy_url: str, ollama_url: str, runs: int) -> dict[str, Any]:
    lazy_url = validate_local_url(lazy_url, "LAZY URL")
    ollama_url = validate_local_url(ollama_url, "Ollama URL")
    health_time, health = timed_request(lazy_url + "/health", timeout=8)
    if health.get("status") != "ok":
        raise RuntimeError("LAZY health endpoint did not return status=ok.")
    lazy_version = health.get("version")
    if not isinstance(lazy_version, str) or not lazy_version.strip() or lazy_version.strip().lower() == "unknown":
        raise RuntimeError(
            "The running LAZY /health endpoint did not provide an exact application version. "
            "The benchmark was stopped so an unversioned application result cannot be created. "
            "Update/start a LAZY build that reports its version, then retry."
        )
    lazy_version = lazy_version.strip()
    desktop_time, desktop = timed_request(lazy_url + "/api/desktop/status", timeout=8)

    tags = request_json(ollama_url + "/api/tags", timeout=8)
    try:
        ollama_version = request_json(ollama_url + "/api/version", timeout=8).get("version")
    except (OSError, ValueError, urllib.error.URLError):
        ollama_version = None
    available = {item.get("name") for item in tags.get("models", [])}
    missing = [name for name in (TEXT_MODEL, VISION_MODEL) if name not in available]
    if missing:
        raise RuntimeError("Required local model(s) not found: " + ", ".join(missing)
                           + ". No models were downloaded or changed.")

    chat_time, chat = timed_request(
        lazy_url + "/api/chat",
        {"messages": [{"role": "user", "content": "Reply briefly with the words benchmark ready."}]},
        timeout=120,
    )
    if not isinstance(chat.get("reply"), str) or not chat["reply"].strip():
        raise RuntimeError("LAZY chat endpoint did not return a valid reply.")

    text = benchmark_generate(
        ollama_url, TEXT_MODEL,
        "In one short sentence, explain what a Windows desktop assistant does.", runs,
    )
    vision = benchmark_generate(
        ollama_url, VISION_MODEL,
        "Describe the main colour in this image in one word.", runs,
        images=[make_red_square_png()],
    )
    try:
        ps = request_json(ollama_url + "/api/ps", timeout=8)
        active_models = [
            {"name": item.get("name"), "size_vram_bytes": item.get("size_vram", 0),
             "size_bytes": item.get("size", 0)}
            for item in ps.get("models", [])
        ]
    except (OSError, ValueError, urllib.error.URLError):
        active_models = []

    hardware = safe_host_metadata()
    gpu_names = hardware.pop("gpus", [])
    cpu = hardware.pop("cpu")
    ram = hardware.pop("ram_gib")
    motherboard = hardware.pop("motherboard", None)
    os_name = hardware.pop("os")
    python_version = hardware.pop("python_version")
    notes = [
        "Safe automated benchmark: no desktop applications were launched and no text was typed into other applications.",
        "Desktop task execution and typing accuracy require a separately supervised manual test.",
        "Warm-up requests are excluded from measured averages.",
        "GPU/CPU selection is reported from Ollama process allocation where available; no GPU settings are changed.",
    ]
    if desktop.get("available") is not True:
        notes.append("Desktop status endpoint did not report available=true.")
    device_name = "Ollama selected compute device (see notes)"
    backend = "Ollama runtime"
    if active_models and all(m["size_vram_bytes"] == 0 for m in active_models):
        device_name = "CPU (Ollama reports no VRAM allocation)"
        backend = "CPU"
    elif active_models and any(m["size_vram_bytes"] > 0 for m in active_models):
        device_name = "GPU (Ollama reports VRAM allocation)"
        backend = "Ollama GPU backend"
    else:
        notes.append("Ollama active device allocation could not be read; device attribution is unconfirmed.")

    return {
        "schema_version": "1.0",
        "record_id": "lazy-app-" + datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:6],
        "record_type": "community",
        "visibility": "public",
        "submitted_at_utc": datetime.now(timezone.utc).isoformat(),
        "verification": {
            "level": "community_submission", "status": "pending_review",
            "checks": ["Generated by the LAZY local benchmark runner.",
                       "LAZY health and desktop status endpoints responded.",
                       "Local Ollama text and vision inference completed."],
        },
        "software": {
            "os": os_name, "python_version": python_version,
            "ollama_version": ollama_version, "lazy_version": lazy_version,
            "benchmark_tool": "LAZY performance benchmark runner",
            "benchmark_tool_revision": "1.0",
        },
        "hardware": {
            "cpu": cpu, "ram_gib": ram if ram > 0 else None,
            "motherboard": motherboard, "gpus": gpu_names,
        },
        "models": [{"role": "text", "tag": TEXT_MODEL}, {"role": "vision", "tag": VISION_MODEL}],
        "protocol": {
            "runs_per_test": runs, "warmup_runs": 1,
            "notes": "Local API and Ollama inference benchmark. No desktop actions were executed.",
        },
        "device_results": [{
            "device": device_name, "backend": backend, "status": "PASS",
            "gpu_allocation": "See active_models and notes; no runtime configuration changed.",
            "text": {
                "model": TEXT_MODEL,
                "average_generation_tokens_per_second": text["average_generation_tokens_per_second"] or 0,
                "average_wall_seconds": text["average_wall_seconds"] or 0,
            },
            "vision": {
                "model": VISION_MODEL, "average_wall_seconds": vision["average_wall_seconds"] or 0,
                "generated_tokens": sum(x["generated_tokens"] for x in vision["runs"]),
            },
        }],
        "application_metrics": {
            "lazy_version_source": "GET /health -> version",
            "lazy_health_latency_seconds": round(health_time, 4),
            "desktop_status_latency_seconds": round(desktop_time, 4),
            "desktop_available": bool(desktop.get("available")),
            "desktop_screen": desktop.get("screen"),
            "chat_round_trip_seconds": round(chat_time, 4),
            "chat_model": chat.get("model", TEXT_MODEL),
            "chat_reply_characters": len(chat["reply"]),
            "text_inference": text,
            "vision_inference": vision,
            "ollama_active_models": active_models,
        },
        "notes": notes,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lazy-url", default=DEFAULT_LAZY_URL)
    parser.add_argument("--ollama-url", default=DEFAULT_OLLAMA_URL)
    parser.add_argument("--runs", type=int, default=3, help="Measured repetitions per inference workload (default: 3).")
    parser.add_argument("--output-dir", default="benchmark-results/local-runs",
                        help="Local output directory; results are not uploaded automatically.")
    args = parser.parse_args()
    if not 1 <= args.runs <= 10:
        parser.error("--runs must be between 1 and 10.")
    try:
        result = run_benchmark(args.lazy_url, args.ollama_url, args.runs)
    except (OSError, ValueError, RuntimeError, urllib.error.URLError) as exc:
        print("Benchmark failed safely: " + str(exc), file=sys.stderr)
        return 1
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    destination = output_dir / (result["record_id"] + ".json")
    destination.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print("Benchmark completed.")
    print("LAZY version tested: " + result["software"]["lazy_version"])
    print("Version source: " + result["application_metrics"]["lazy_version_source"])
    print("Text: " + str(result["device_results"][0]["text"]["average_generation_tokens_per_second"]) + " tokens/s")
    print("Vision: " + str(result["device_results"][0]["vision"]["average_wall_seconds"]) + " seconds")
    print("Chat round trip: " + str(result["application_metrics"]["chat_round_trip_seconds"]) + " seconds")
    print("Saved locally: " + str(destination))
    print("Review and sanitise the record before uploading it to GitHub. Nothing was uploaded.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
