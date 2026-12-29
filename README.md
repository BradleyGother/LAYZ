# LAZY

Open-source LAZY assistant project.

## Latest Windows download: LAZY 6.0.8 public preview

**[Download LAZY 6.0.8 for Windows](https://github.com/BradleyGother/LAYZ/releases/download/v6.0.8/LAZY-6.0.8-Windows.zip)**

LAZY 6.0.8 is the current public testing release. It introduces local conversational chat, voice features and explicitly confirmed desktop task control. It is still a preview: real-PC acceptance testing is required before it should be treated as a fully production-ready replacement.

- [LAZY 6.0.8 release notes and installation instructions](lazy/v6.0/README.md)
- [View all releases](https://github.com/BradleyGother/LAYZ/releases)

## Legacy stable version: LAZY 5.4.1

The previous 5.4.1 Windows release remains available as a rollback option:

**[Download LAZY 5.4.1 for Windows](https://github.com/BradleyGother/LAYZ/releases/download/v5.4.1/LAZY-5.4.1-Windows.zip)**

5.4.1 is retained unchanged. It is no longer the latest version, but users who need the older release can continue to download it.

## Installation notes

LAZY 6.0.8 is distributed as a ZIP package. Extract it into its own folder, read the included README, run `install_windows.bat`, then `run_windows.bat`. It uses port 8766; LAZY 5.4.1 uses port 8765. Keep the two versions in separate folders.

Python, Ollama and the required AI models are separate prerequisites. The installer installs the Python dependencies and the offline voice model; it does not silently replace Ollama or download the Qwen models. See the version-specific README for the exact setup.

## Supporting applications and offline packages

The separate [LAZY Supporting Applications repository](https://github.com/BradleyGother/LAZY-Supporting-Applications) will catalogue and distribute approved Windows support installers, offline model packages, checksums, and separate online/offline installer assets. Supporting-software versions are not upgraded until compatibility with LAZY's pinned dependencies, models, Windows requirements, and install/update scripts has been checked and approved. Large binaries will be hosted as versioned GitHub Release assets rather than added to normal Git history.

## Source code

- [LAZY 6.0 source](lazy/v6.0/)
- [LAZY 5.4.1 source](lazy/v5.4/)
- [Windows release workflow](.github/workflows/windows-release.yml)
- [Benchmark website](https://bradleygother.github.io/LAYZ/)
