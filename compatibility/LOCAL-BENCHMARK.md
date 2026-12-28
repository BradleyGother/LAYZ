# LAZY local performance benchmark

The original `benchmark.py` records the CPU-only and automatic baseline. It inventories AMD/Intel processors and NVIDIA/AMD/Intel graphics adapters, including integrated graphics.

## Separate GPU tests

Use `run_gpu_benchmark_windows.bat` to diagnose and benchmark each Vulkan device separately. This is the next step when the original CPU-only and automatic tests both report 100% CPU.

The GPU diagnostic:

- Locates the installed Ollama executable and its bundled Vulkan backend without replacing it.
- Runs the bundled `llama-server.exe --list-devices` to enumerate Vulkan devices. It records the exact listing, so device numbering can be mapped to the hardware names.
- Enables Ollama's integrated-GPU discovery setting and requests one Vulkan device index at a time using `GGML_VK_VISIBLE_DEVICES`.
- Starts a temporary Ollama server on a free localhost port for each device. It uses the already-installed model directory and tests the configured text and vision models independently.
- Records the temporary server logs, selected device, `ollama ps` output, text/vision timings, and any errors.
- Writes a JSON report plus one Ollama log per device under `compatibility/benchmark-results/`.

The script does not install or update Ollama, Python, drivers, packages or models; does not change persistent Windows environment variables; does not edit LAZY configuration; does not stop the normal Ollama server; and does not upload any data. Temporary test servers are terminated when each device test finishes. The existing Ollama model store is reused so no model download is required.

### Before running the GPU test

1. Confirm `qwen2.5:3b` and `qwen2.5vl:3b` are already installed.
2. Close LAZY and other GPU-heavy applications.
3. If you have just run `benchmark.py`, allow its models to unload (or wait several minutes) before starting isolated GPU tests, to avoid VRAM contention.
4. Keep the PC on the same Windows power mode used for the baseline.
5. Double-click `run_gpu_benchmark_windows.bat`.

The GPU diagnostic expects the standard Windows Ollama installation layout, including `lib/ollama/llama-server.exe` and `lib/ollama/vulkan/ggml-vulkan.dll`. If those files are absent, it records that and stops rather than changing or downloading anything. It also requires the model directory used by the existing Ollama installation to be available.

### How to interpret results

- A device is only considered successfully tested when the isolated server starts, the inference requests complete, and the server's `ollama ps` / debug logs show actual GPU allocation. Merely setting a device-selection variable is not proof of acceleration.
- The device list's Vulkan index is not assumed to match Windows adapter order. Always use the exact device label in the diagnostic output.
- If a device is absent from `--list-devices`, the report and logs help distinguish a missing backend, driver/device enumeration failure, or unsupported adapter.
- If a test runs but `ollama ps` reports CPU, the device was not actually used. If it reports a CPU/GPU split, record that as partial offload rather than full GPU acceleration.
- The diagnostic is an inference benchmark, not a synthetic GPU stress test. It tests text and vision inference, not microphone capture, Vosk, TTS or browser shutdown.

## One-click package updater

Keep the benchmark folder in place after extracting it once. To update the benchmark scripts later, close any running benchmark and double-click `update_benchmark_package.bat` in this folder.

The updater retrieves the latest approved files from the `testing/5.5-compatibility-python314-ollama-qwen-vosk` branch. It resolves a single branch commit, downloads files from that immutable commit, and verifies each file against the GitHub Git-blob SHA-1 before installing anything. It validates both Python scripts with `py -3 -m py_compile` and checks both launchers before replacing the package.

Before replacement it backs up the existing benchmark scripts, launchers and documentation to `.benchmark_update/backups/<timestamp>/`. Files are staged first and replaced individually; if an installation step fails, already-replaced files are restored from the backup. The updater itself is a small bootstrap launcher which fetches and verifies the current PowerShell updater script each time it runs.

The updater changes only these five package files: `benchmark.py`, `gpu_benchmark.py`, `run_benchmark_windows.bat`, `run_gpu_benchmark_windows.bat`, and `LOCAL-BENCHMARK.md`. It does not change `.env`, `.venv`, `models`, Ollama, Windows graphics drivers, LAZY application files, or existing benchmark result reports. It does not install dependencies or download models.

This updater follows the compatibility-testing branch only. It does not publish or install any candidate software versions, and it does not change the production `main` branch.

## Original benchmark: baseline modes

`run_benchmark_windows.bat` runs `benchmark.py` against the normal local Ollama API. It compares CPU-only (`num_gpu=0`) with Ollama automatic selection. It does not isolate individual GPUs; use the separate GPU diagnostic above for that.

## Comparison protocol

Keep the original JSON report as the CPU/automatic baseline. Keep model tags, prompts, run count, Windows power mode and background applications consistent. Test each physical GPU independently before evaluating a supporting-software upgrade. Do not replace production software or models solely because a benchmark result looks faster; follow the LAZY compatibility approval gate.
