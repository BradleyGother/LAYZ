# LAZY local performance benchmark

This read-only benchmark captures a reproducible baseline on the Windows PC that runs LAZY. It is vendor-neutral: AMD and Intel CPUs, plus NVIDIA, AMD and Intel graphics adapters (including integrated graphics), are inventoried through Windows hardware information.

## What it measures

- Two compute modes for both text and vision models:
  - **CPU-only:** requests Ollama `num_gpu=0` to disable GPU offload for that inference.
  - **Automatic acceleration:** leaves Ollama's normal device selection enabled, allowing supported GPU acceleration.
- Text chat and vision API response wall time.
- Ollama-reported model load time, prompt processing speed, generated token count, and generation tokens/second.
- One warm-up request followed by repeated measured runs (three by default).
- CPU model/vendor, core/thread counts, Windows version, system RAM, graphics adapter names, video processor, driver versions and device IDs.
- Ollama version, installed model list, and `ollama ps` after each mode.

The benchmark does not assume CUDA. Automatic mode measures whatever backend the installed Ollama build and drivers actually expose. Integrated AMD/Intel graphics are inventoried like discrete adapters; whether Ollama can use them depends on its current backend/driver support. The benchmark does not force a particular adapter or change GPU configuration.

## Before running

1. Run LAZY normally and make sure Ollama is running.
2. Close other GPU-heavy applications where practical.
3. Confirm both existing models are already installed: `qwen2.5:3b` and `qwen2.5vl:3b`.
4. Keep the PC plugged into power and use the same Windows power mode for future comparisons.
5. Do not update Python, Ollama, drivers, or models between the baseline and first comparison.

## Run

Double-click `run_benchmark_windows.bat` from this folder, or run:

    py -3 benchmark.py

Optional:

    py -3 benchmark.py --runs 5
    py -3 benchmark.py --text-model qwen2.5:3b --vision-model qwen2.5vl:3b --runs 3

A JSON report is saved under `compatibility/benchmark-results/`. Share that report for analysis. It includes hardware model and driver details; review it before sharing publicly.

## Safety and limitations

- Uses only Python standard library.
- Sends a short fixed prompt and a generated simple red-square PNG to the local Ollama API at `127.0.0.1:11434`.
- Does not download models, modify LAZY files, install packages, change Ollama settings, or upload results.
- CPU-only mode requests Ollama's `num_gpu=0` option. Automatic mode uses Ollama's normal device selection. Verify the `ollama ps` snapshots in the report; if CPU-only and automatic show the same allocation, the installed runtime may not be exposing GPU offload.
- The script inventories every Windows video controller, including integrated adapters, but does not independently stress-test each physical GPU. Ollama selects the device(s) it supports. A machine with multiple GPUs may need separate, manually configured Ollama runs to isolate a specific adapter; this benchmark intentionally does not change environment variables or device settings.
- Benchmark runs consume CPU/GPU resources and may temporarily keep models loaded. CPU-only runs can take substantially longer.
- Compare medians and repeated runs, not a single fastest result.
- This is an application-level inference benchmark, not a synthetic hardware stress test. Microphone capture, Vosk transcription, pyttsx3 speech playback, and browser-close shutdown are separate tests.

## Comparison protocol

Capture the current working installation first and retain its JSON report as the baseline. Only after reviewing that baseline should a candidate runtime be tested. Keep model tags, prompts, run count, Windows power mode, and other running applications consistent. Compare CPU-only and automatic modes separately for text and vision. Do not replace production software or models solely because a benchmark result looks faster; follow the LAZY compatibility approval gate.
