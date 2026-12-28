# LAZY local performance benchmark

This read-only benchmark captures a reproducible baseline on the Windows PC that runs LAZY.

## What it measures

- Text chat and vision API response wall time.
- Ollama-reported model load time, prompt processing speed, generated token count, and generation tokens/second.
- One warm-up request followed by repeated measured runs (three by default).
- Windows version, CPU, RAM, graphics adapter names and driver versions.
- Ollama version, installed model list, and ollama ps before and after testing.

Graphics inventory is vendor-neutral and records AMD adapters. The Ollama process listing may show GPU, CPU, or split processing. The benchmark does not assume CUDA and does not install or configure a GPU backend.

## Before running

1. Run LAZY normally and make sure Ollama is running.
2. Close other GPU-heavy applications where practical.
3. Confirm both existing models are installed: qwen2.5:3b and qwen2.5vl:3b.
4. Keep the PC plugged into power and use the same Windows power mode for future comparisons.
5. Do not update Python, Ollama, drivers, or models between the baseline and first comparison.

## Run

Double-click run_benchmark_windows.bat from this folder, or run:

    py -3 benchmark.py

Optional:

    py -3 benchmark.py --runs 5
    py -3 benchmark.py --text-model qwen2.5:3b --vision-model qwen2.5vl:3b --runs 3

A JSON report is saved under compatibility/benchmark-results/. Share that report for analysis. It includes hardware model and driver details; review it before sharing publicly.

## Safety and limitations

- Uses only Python standard library.
- Sends a short fixed prompt and a generated simple red-square PNG to the local Ollama API at 127.0.0.1:11434.
- Does not download models, modify LAZY files, install packages, change Ollama settings, or upload results.
- Benchmark runs consume CPU/GPU resources and may temporarily keep models loaded.
- Compare medians and repeated runs, not a single fastest result.
- This is an application-level baseline, not a synthetic GPU stress test. Actual AMD acceleration depends on the installed Ollama build and driver; the report records ollama ps so CPU fallback can be identified.
- Microphone capture, Vosk transcription, pyttsx3 speech playback, and browser-close shutdown are separate tests and are not included here.

## Comparison protocol

Capture the current working installation first and retain its JSON report as the baseline. Only after reviewing that baseline should a candidate runtime be tested. Keep model tags, prompts, run count, Windows power mode, and other running applications consistent. Compare text and vision separately. Do not replace production software or models solely because a benchmark result looks faster; follow the LAZY compatibility approval gate.
