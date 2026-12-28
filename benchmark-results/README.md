# LAZY community benchmark registry

This directory stores comparable, privacy-reviewed benchmark records for LAZY's local inference stack. It is intended to grow across CPUs, GPUs, operating systems, model versions, and Ollama releases.

## First baseline

The first reviewed record is [the 29 December 2026 hardware baseline](baselines/2026-12-29-asrock-i5-12400.json). It contains two separately isolated Vulkan tests from one computer:

| Device | Text model | Average generation speed | Text response time | Vision smoke-test time |
|---|---|---:|---:|---:|
| AMD Radeon RX 9060 XT | qwen2.5:3b | 134.14 tokens/s | 0.652 s | 0.057 s |
| Intel UHD Graphics 730 | qwen2.5:3b | 8.54 tokens/s | 11.492 s | 0.280 s |

Both passed device-selection checks and reported 100% GPU allocation. The vision test is a two-token red-square recognition smoke test; its timing should not be treated as a full vision workload score. AMD ROCm was not tested because that Ollama installation did not contain the ROCm backend folder.

## What makes results comparable

Every record should identify:
- CPU, RAM, GPU model(s), and graphics driver versions.
- Windows/Linux version, Python version, Ollama version, and LAZY version when known.
- Exact model tags and model digest prefixes.
- Backend and the exact GPU selected for each run.
- Repeated measurements, not a single best run.
- GPU allocation evidence and the backend/device log evidence.

Do not compare results as if they were equivalent when model tags, prompts, context, run counts, power mode, or benchmark protocol differ. The dashboard is descriptive, not a universal hardware ranking.

## Status labels

- **Verified:** the submitted report contains enough evidence to confirm the requested backend/device and successful benchmark workload.
- **Pending review:** a community submission has not yet been reviewed.
- **Inconclusive:** the workload ran but the evidence does not prove the expected device/backend.
- **Rejected:** malformed, inconsistent, or privacy-sensitive submission.

A GitHub Actions validation pass checks file structure and basic values. It does not independently prove that a contributor's hardware produced the measurements. Human review of evidence is still required for the Verified label.

## Contributing a result

Read [CONTRIBUTING.md](CONTRIBUTING.md). Submit a sanitized JSON file under `submissions/` through a pull request. Do not upload raw logs or the original unredacted diagnostic report. The registry should never contain Windows usernames, machine names, serial numbers, PNP device IDs, personal file paths, IP addresses, or other personal identifiers.

## Dashboard

Open [dashboard.html](dashboard.html) in a browser. It loads public baseline and submission JSON records from this repository's GitHub API and plots text-generation throughput. Use `?ref=main` after the dashboard is published on main, or set `?ref=testing/5.5-compatibility-python314-ollama-qwen-vosk` while reviewing this testing branch. It also shows a table of device and software details. The dashboard is a comparison aid; always inspect protocol and model details before drawing conclusions.
