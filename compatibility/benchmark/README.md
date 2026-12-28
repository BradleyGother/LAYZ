# LAZY local performance benchmark

This is an isolated candidate benchmark utility stored on main for versioned access. It does not change the supported LAZY 5.4.1 release, the existing LAZY installation, dependencies, Ollama installation, or model files.

## Measurements

- End-to-end LAZY chat response time using the configured Qwen text model.
- End-to-end LAZY screen-analysis response time using the configured Qwen vision model.
- Median, minimum and maximum times over repeated runs.
- Windows version, CPU identity/count, RAM when psutil is installed, NVIDIA GPU name/VRAM when nvidia-smi is available.
- Selected Python interpreter, LAZY version, Ollama version, model tags, and Ollama loaded-model snapshot when available.

The first model warm-up is excluded. Use the median as the primary comparison. Run each profile three times under similar conditions, with heavy applications closed and the PC in the same power mode.

## Privacy and safety

The vision benchmark captures the current primary display through LAZY and sends that screenshot to the Ollama URL you specify. With the default URL, the screenshot is sent to Ollama on this PC (127.0.0.1), not to a cloud service by this script. Close private windows and remove sensitive information from the screen first. Use --skip-vision to avoid screen capture.

The script starts its own LAZY process on 127.0.0.1:8765, refuses to run if another LAZY instance is already listening there, and requests graceful shutdown when finished. It does not install, upgrade, delete, or modify Python, Ollama, models, .env, or the existing .venv.

## Prepare a separate Python candidate environment

From the repository root in PowerShell:

    py -3.14 -m venv .venv-compat
    .\.venv-compat\Scripts\python.exe -m pip install --upgrade pip
    .\.venv-compat\Scripts\python.exe -m pip install -r compatibility\requirements-python314.txt

Keep the existing LAZY environment untouched. The --python argument selects which interpreter launches the LAZY server.

## Run the existing baseline

Close the normal LAZY browser and server first. Ensure Ollama is running and both configured models are available. Run from the repository root:

    python compatibility\benchmark\benchmark_lazy.py --python "C:\path\to\existing\LAZY\.venv\Scripts\python.exe" --label baseline

Replace the example path with the Python executable inside the existing LAZY installation.

## Compare Python 3.14 against the same Ollama runtime

After the baseline, run:

    python compatibility\benchmark\benchmark_lazy.py --python ".\.venv-compat\Scripts\python.exe" --label python314

This compares the old and candidate Python environments while keeping the Ollama runtime and model tags unchanged.

## Compare Ollama separately

To isolate Ollama, use the same selected Python interpreter and models against each Ollama server in turn, passing --ollama-url. Do not upgrade the working Ollama service just to create a comparison. Use a separately extracted, isolated Ollama candidate on another port and a separate model directory, or keep the current Ollama version as baseline until an isolated candidate server is prepared. Never point two Ollama servers at the same model directory simultaneously.

Example command shape:

    python compatibility\benchmark\benchmark_lazy.py --python ".\.venv-compat\Scripts\python.exe" --ollama-url "http://127.0.0.1:11435" --label ollama-candidate

The candidate server must already be running at that address and have both configured model tags. The script does not start or upgrade Ollama.

## Results and interpretation

Each run creates a timestamped JSON report and LAZY server log under benchmark-results. Keep the reports together. A valid comparison requires the same PC, power mode, model tags, prompts, run count and comparable background load. Do not compare CI runner speed with your PC's speed.

Faster median time is useful only if response quality remains acceptable. Record text and vision separately. RAM/GPU telemetry may be unavailable. This benchmark does not measure physical microphone latency, Vosk accuracy, pyttsx3 speech latency, or browser-close shutdown reliability; those require separate hardware checks.

Benchmark results are evidence for review, not approval to replace production versions. Preserve last-known-good versions and obtain explicit approval before publishing any supporting-software/version change.
