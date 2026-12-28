# LAZY 6.0 — isolated software upgrade comparison

> Candidate-only test track. Nothing in this folder is an approved production upgrade. LAZY 5.4.1 and the main LAZY 6.0 development branch are unchanged.

## Why this exists

This track compares the existing LAZY stack with candidate software on the same Windows PC and hardware. It uses a separate Python virtual environment, a portable Ollama installation, its own model directory, and a separate localhost port. It does not replace the installed Python or Ollama, change system environment variables, or touch the user's existing Ollama model store.

## Current baseline and candidate matrix

| Component | Current baseline | Candidate |
|---|---|---|
| Python | Existing LAZY environment (record the exact version in the report) | Python 3.14.11 and 3.15.3 |
| Pillow | LAZY 6.0 pin: <12 | Pillow 13.0.0 in candidate-only profiles |
| Ollama | User's currently installed server (previous local report: 0.14.3; re-check at test time) | Portable Ollama 0.40.26 |
| Text model | qwen2.5:3b | qwen3.5:4b; optional qwen3.5:9b |
| Vision model | qwen2.5vl:3b | qwen3.5:4b; optional qwen3.5:9b |

Python 3.15.3 is the newest stable Python maintenance release identified for this test plan. Python 3.14.11 is included as a more conservative comparison point. Pillow 13 is explicitly candidate-only because the current LAZY 6.0 requirement caps Pillow below 12; Pillow's own support table lists version 13 for Python 3.14 and 3.15.

Ollama 0.40.26 is pinned to the official [Windows x64 standalone ZIP](https://github.com/ollama/ollama/releases/download/v0.40.26/ollama-windows-amd64.zip), SHA-256 `29af00634c3e9122d0c48bc4973b96b5a1fd62ce359b0a25043c36c522bfc891`, verified against the official GitHub release metadata. It is isolated on port 11435 and uses a separate model store. The old installed Ollama server remains on its normal port.

### GPU backend compatibility gate

The target PC uses Windows 11 with an AMD Radeon RX 9060 XT and Intel UHD 730. Ollama's current official GPU support page lists the RX 9060 XT for Linux ROCm, but does **not** list it under Windows ROCm support. Windows Vulkan is the supported fallback and is enabled by default. Therefore this candidate track uses the standard Windows x64 Ollama archive and tests Vulkan selection; it deliberately does not install the Windows ROCm package or change AMD drivers. The user's existing Vulkan benchmark already demonstrated successful AMD GPU inference. Revisit ROCm only if Ollama's official Windows support list adds the RX 9060 XT and a separate compatibility review confirms the driver requirements.

Qwen3.5 is a unified text-and-vision model family. The 4B tag is the primary candidate for this PC. The 9B tag is an optional higher-quality / higher-memory test. Qwen4 35B is deliberately not in the test matrix: its listed 37 GB model size is beyond this PC's 16 GB VRAM and 24 GB system RAM, so it is not a sensible local candidate without a different memory/offload plan.

## Test steps

1. Keep LAZY closed, but leave the normal Ollama server running as usual.
2. Run `start_candidate_ollama.bat`. It downloads the official portable Ollama 0.40.26 ZIP, verifies the pinned SHA-256, extracts it under `.upgrade-test\`, starts it on 127.0.0.1:11435, and creates a separate model store there.
3. The launcher pulls the baseline Qwen 2.5 models and candidate Qwen 3.5 4B. It does not pull the optional 9B model unless explicitly selected.
4. Run `run_comparison_windows.bat`. It benchmarks (a) the normal installed server with Qwen 2.5, (b) candidate Ollama with the same Qwen 2.5 models, and (c) candidate Ollama with Qwen 3.5 4B. Each suite uses the same prompts, warm-ups, run counts, CPU-only and automatic-acceleration modes.
5. Optionally run the 9B test from the candidate server after checking free VRAM.
6. Upload both JSON reports and the log files for comparison.
7. Run `stop_candidate_ollama.bat` when finished. It stops only the process started by this candidate test.

## Python compatibility checks

The isolated `lazy-6-upgrade-candidates.yml` workflow tests Windows x64 dependency installation, compilation and LAZY 6.0 unit/API tests separately on Python 3.14.11 and 3.15.3 using the candidate Pillow 13 profile. A separate job also tests Python 3.14.11 against the unmodified `lazy/v6.0/requirements.txt` constraints (including Pillow<12). Python 3.15 with the existing Pillow<12 constraint is not yet approved; it needs its own pinned-dependency compatibility result before any production use. Candidate requirements are not shared with the production environment. If a package lacks a compatible wheel or a test fails, that Python version is HOLD/BLOCKED until resolved.

For the same checks on the user's PC, install the official [Python 3.14.11](https://www.python.org/downloads/release/python-31411/) and [Python 3.15.3](https://www.python.org/downloads/release/python-3153/) x64 runtimes side-by-side, then run `test_candidate_python_windows.bat`. It creates separate virtual environments under `.upgrade-test\\` and does not change the normal LAZY environment.

## Benchmark method

- Same machine, power mode, display, GPU driver, prompts and run count.
- One warm-up per test; warm-up excluded from averages.
- CPU-only and automatic GPU selection measured separately.
- Text: wall time, prompt processing, generated tokens/sec, model load and token counts.
- Vision: same generated 256x256 image prompt and timing fields.
- Capture API version and model tag list from the exact Ollama server being measured.
- Capture GPU allocation via that server's `/api/ps` endpoint, plus the local GPU diagnostic logs when available.
- Do not compare a CPU-only result against a GPU-accelerated result as if they were equivalent.

The benchmark is a performance measurement, not proof of functional compatibility by itself. The Python matrix and the LAZY API/integration tests are separate compatibility gates.

## Decision rules

- **PASS:** installer/dependencies, imports, LAZY tests, API text and vision tests all pass; local benchmark completes and hardware use is evidenced.
- **HOLD:** tests pass but performance, GPU selection, or Windows edge cases remain uncertain.
- **BLOCKED:** required packages cannot install, tests fail, or the candidate is incompatible with LAZY.
- A faster result alone never authorises a production update. The user reviews the results and explicitly approves exact versions first.

## Safety and rollback

- No software is installed system-wide by these scripts.
- No existing Ollama process is stopped or overwritten.
- No existing models are deleted or changed.
- Candidate models and portable runtime live under `.upgrade-test\` only.
- Keep the old runtime and model tags as rollback points.
- The candidate Ollama ZIP is large (about 1.8 GB) and model downloads require additional disk space.
