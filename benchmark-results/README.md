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

## Running the LAZY application benchmark

The repeatable local runner is [`tools/run_lazy_benchmark.py`](tools/run_lazy_benchmark.py). It is designed for Windows with the existing LAZY 6.0 installation and models; it adds no Python packages and does not install, update, or reconfigure Ollama, models, drivers, or GPU backends.

1. Start the existing LAZY 6.0 application normally and confirm it opens at `http://127.0.0.1:8766`.
2. Confirm Ollama is running with the configured text and vision models (defaults: `qwen2.5:3b` and `qwen2.5vl:3b`).
3. From the repository root, run:

   ```bat
   py -3 benchmark-results\tools\run_lazy_benchmark.py
   ```

4. The runner performs one unmeasured warm-up and three measured repetitions for text and vision inference. It also measures LAZY health, desktop-status, and chat round-trip latency.
5. The JSON result is written to `benchmark-results/local-runs/`, which is git-ignored. Nothing is uploaded automatically.
6. Review the record and share it through a pull request under `benchmark-results/submissions/` only after checking privacy and confirming the recorded LAZY version.

Use `--runs 5` for five measured repetitions (1–10 allowed). Use `--lazy-url` or `--ollama-url` only when the local services use different addresses.

The runner deliberately does **not** launch Chrome or Notepad or type into the desktop. Those are user-visible actions and remain a separately supervised manual benchmark. Likewise, a health endpoint timing is not a cold application startup measurement. We will add startup and desktop workflow timing only with an explicit, controlled test procedure.

Each generated record includes the LAZY version from its live `/health` endpoint, model tags, Ollama version, anonymised hardware model metadata, raw per-run measurements, and summary metrics. It does not collect Windows usernames, hostnames, serial numbers, PNP device IDs, IP addresses, or personal paths.

## One-click benchmark upload

For a single run that benchmarks and then offers to submit the result, double-click:

`tools/run_and_upload_lazy_benchmark_windows.bat`

To upload the newest existing local result without running another benchmark, double-click:

`tools/upload_latest_benchmark_windows.bat`

The uploader requires **Git for Windows** and the **GitHub CLI** (`gh`). Install GitHub CLI from https://cli.github.com/ and sign in once in Command Prompt with:

```bat
gh auth login
```

The uploader:
- selects the newest JSON file in `local-runs`;
- displays its LAZY version and key performance figures and asks before making it public;
- validates the record with the repository's privacy/structure validator;
- refuses to overwrite an existing record;
- creates and pushes a dedicated branch, then opens a pull request against `main`;
- leaves the local result untouched and does not merge the pull request automatically.

No GitHub token is embedded in the BAT or Python files. GitHub CLI handles authentication using its own secure sign-in.


## Contributor and machine labels

The uploader records the authenticated public GitHub login and asks for a friendly machine label (for example, “Home desktop” or “Office PC”). If left blank, it uses a readable CPU/GPU description. It does not collect Windows computer names, serial numbers or device IDs. The dashboard compares submissions with matching text models and repetition protocols, and shows each contributor and machine label alongside the hardware and verification status.


## Each contributor uses their own GitHub account

Every person submitting a benchmark must have their **own GitHub account** and authenticate GitHub CLI on their own computer with `gh auth login`. The uploader reads the currently authenticated account using `gh api user`; it does not contain, request, copy, transmit or store the project maintainer's credentials, access tokens, passwords, SSH keys or private files.

Submissions are pushed to the contributor's **own GitHub fork** (`https://github.com/<their-login>/LAYZ`) and opened as a pull request against the public `BradleyGother/LAYZ` repository. Contributors do not need write access to the maintainer's repository. The public benchmark record contains only the contributor's public GitHub login and the friendly machine label they choose, alongside the benchmark metrics. Authentication remains local to GitHub CLI and is never written into benchmark JSON, the build, the website, or the repository.

Do not share GitHub credentials. If a contributor is signed into the wrong GitHub account, they should cancel and run `gh auth logout` followed by `gh auth login` with their own account before uploading.


## Provisional development progress records

Provisional CPU/automatic-mode inference runs are included in the comparison dashboard so development progress can be tracked before a final LAZY build is designated. These records retain `lazy_version: null` when the source did not capture the running application's version. They are labelled as diagnostic/inference-only and must not be interpreted as improvements caused by a particular LAZY release. When the final build and benchmark protocol are established, provisional records can be retired or superseded without rewriting the original measurements.
