# LAZY 5.5 compatibility test track

This directory exists only on the `testing/5.5-compatibility-python314-ollama-qwen-vosk` branch. It is an isolated candidate test area; it does not replace LAZY 5.4.1.

## Safety boundary

- The `main` branch remains the LAZY 5.4.1 baseline.
- Candidate Python dependency changes are tested from `requirements-python314.txt`.
- The existing `lazy/v5.4` application source and its installer remain unchanged during this initial test phase.
- No Ollama installer, model payload, or Vosk model payload is redistributed by this branch.
- Do not run an Ollama installer upgrade on the user's working machine as part of compatibility testing.
- A PASS from GitHub Actions covers only the automated Windows dependency/import/unit tests. It does not certify microphone hardware, GPU performance, offline installation, Ollama model inference, or browser-close shutdown on the user's PC.

## Candidate profile

- Candidate Python: 3.14.11 x64 (Windows)
- Candidate Pillow: 13.x, because the current 5.4.1 Pillow range excludes Pillow 13.
- Other dependencies retain the LAZY 5.4.1 declared version ranges pending actual test results.
- Ollama, Qwen and Vosk model/runtime integration remain separate manual/isolated-machine test gates.

## Run locally without touching the existing LAZY installation

Use a separate folder and virtual environment. Do not activate or modify the existing LAZY `.venv`.

```powershell
py -3.14 -m venv .venv-compat
.\.venv-compat\Scripts\python.exe -m pip install --upgrade pip
.\.venv-compat\Scripts\python.exe -m pip install -r compatibility\requirements-python314.txt
.\.venv-compat\Scripts\python.exe -m pytest lazy\v5.4\tests -q
```

The compatibility requirements file is a test candidate, not an approved production dependency manifest.

## Gates still required

1. Windows dependency installation and imports pass.
2. Existing LAZY unit tests pass under the candidate environment.
3. Vosk microphone capture and speech recognition pass on real Windows hardware.
4. pyttsx3 speech output passes on real Windows hardware.
5. Ollama candidate version passes chat and vision requests with both configured Qwen tags.
6. Browser close and explicit Close LAZY both stop speech, microphone capture, and the server process.
7. Clean offline install and rollback are verified.
8. Model redistribution rights are reviewed before any offline bundle includes model files.

No candidate is approved for replacement until the owner reviews the complete results and explicitly approves the exact versions.
