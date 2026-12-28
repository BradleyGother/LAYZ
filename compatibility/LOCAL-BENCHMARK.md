# LAZY local performance benchmark

The original `benchmark.py` records the CPU-only and automatic baseline. It inventories AMD/Intel processors and NVIDIA/AMD/Intel graphics adapters, including integrated graphics.

## Separate GPU tests

Use \`run_gpu_benchmark_windows.bat\` to test the AMD Radeon and Intel UHD graphics adapters independently. The launcher offers three choices: AMD only, Intel only, or both in separate isolated runs.

The updated GPU diagnostic uses explicit Ollama backend selection, not just a device visibility variable:

- **AMD ROCm:** tests the installed \`rocm_v7_1\` backend by itself, with Vulkan disabled for that run. This captures errors such as a missing ROCm Tensile library.
- **AMD Vulkan:** tests only the AMD adapter exposed by Vulkan, using \`OLLAMA_LLM_LIBRARY=vulkan\` and the AMD Vulkan device index.
- **Intel Vulkan:** tests only the Intel UHD 730 adapter exposed by Vulkan, using \`OLLAMA_LLM_LIBRARY=vulkan\`, \`OLLAMA_IGPU_ENABLE=1\`, and the Intel Vulkan device index.
- The Vulkan indexes are discovered from the actual Ollama device listing; the script does not assume Windows adapter order or hard-code AMD as index 0 and Intel as index 1.
- Each backend test starts a temporary Ollama server on its own localhost port, runs the existing text and vision models, captures \`ollama ps\` and debug logs, then terminates that temporary server before the next test.
- Separate JSON reports and log files are saved under \`compatibility/benchmark-results/\`. Filenames identify the selected GPU/backend.

The diagnostic checks the actual \`inference compute\` log evidence for the expected backend and adapter, in addition to the \`ollama ps\` GPU allocation report. A completed response alone is not treated as proof that the requested GPU was used. Each test is classified as PASS, INCONCLUSIVE or FAIL.

### Before running the GPU test

1. Confirm \`qwen2.5:3b\` and \`qwen2.5vl:3b\` are already installed.
2. Close LAZY and other GPU-heavy applications.
3. Allow any previous Ollama model sessions to unload before starting the isolated tests.
4. Keep the PC on the same Windows power mode used for the baseline.
5. Double-click \`run_gpu_benchmark_windows.bat\` and choose AMD or Intel. You can run them separately and upload each report/log set before proceeding to the other adapter.

The script expects the standard Windows Ollama installation layout. It does not install or update Ollama, Python, drivers, packages or models; does not change persistent Windows environment variables; does not edit LAZY configuration; does not stop the normal Ollama server; and does not upload data. It reuses the existing Ollama model store.

### How to interpret results

- **PASS:** the test completed and its Ollama debug log identifies the expected backend and exact adapter, while \`ollama ps\` reports GPU allocation.
- **INCONCLUSIVE:** inference completed, but the log and allocation evidence did not prove that the requested adapter was used.
- **FAIL:** the isolated server or inference test failed. The per-test log should contain the underlying error.
- AMD ROCm and AMD Vulkan are separate tests. A ROCm failure does not automatically mean AMD Vulkan is unusable.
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


## Public benchmark registry and community submissions

After running a benchmark, keep the original JSON report privately and prepare a sanitized record for the [LAZY community benchmark registry](../benchmark-results/README.md). Follow the [contribution guide](../benchmark-results/CONTRIBUTING.md). Do not upload raw reports or logs without checking for Windows usernames, personal paths, PNP device IDs, serial numbers, or other identifying information. Automated validation checks structure and privacy fields; a maintainer must review device/backend evidence before a result is marked verified.
