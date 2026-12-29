# LAZY community benchmark registry

This directory stores comparable, privacy-reviewed benchmark records for LAZY's local inference stack. It is intended to grow across CPUs, GPUs, operating systems, model versions, and Ollama releases.

## First baseline

The first reviewed record is [the 29 December 2026 hardware baseline](baselines/2026-12-29-asrock-i5-12400.json). It contains two separately isolated Vulkan tests from one computer:

| Device | Text model | Average generation speed | Text response time | Vision smoke-test time |
|---|---|---:|---:|---:|
| AMD Radeon RX 9060 XT | qwen2.5:3b | 134.14 tokens/s | 0.652 s | 0.057 s |
| Intel UHD Graphics 730 | qwen2.5:3b | 8.54 tokens/s | 11.492 s | 0.280 s |

Both passed device-selection checks and reported 100% GPU allocation. The vision test is a two-token red-square recognition smoke test; its timing should not be treated as a full vision workload score. AMD ROCm was not tested because that Ollama installation did not contain the ROCm backend folder.

## Additional preserved history

The registry now includes two CPU-only inference records (28 and 29 December) and a later isolated Vulkan GPU run from 29 December. They are separate immutable records under `baselines/`; adding a new test must create a new file with a unique record ID rather than editing an earlier measurement.

The two CPU-only runs used the same reported hardware, model tags, and three-run protocol. The later run measured 13.45 tokens/s versus 10.49 tokens/s for text generation, and 0.200 s versus 0.261 s for the vision smoke test. These are inference benchmark changes, not confirmed LAZY application-version improvements.

**Important:** the uploaded inference reports did not capture the LAZY application version. Their registry records therefore use `lazy_version: null`. Do not attribute the performance differences to LAZY 6.0.8, 6.0.9, or another software revision. Version-to-version application comparisons require separate end-to-end benchmark records that explicitly record the LAZY version.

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

Open [dashboard.html](dashboard.html) in a browser. It loads public baseline and submission JSON records from this repository's GitHub API and plots text-generation throughput. Use `?ref=main` to view the published registry data. It also shows a table of device and software details. The dashboard is a comparison aid; always inspect protocol and model details before drawing conclusions.
