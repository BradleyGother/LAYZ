# LAZY

Open-source LAZY assistant project. The current and supported source release is **LAZY 5.4.1**.

## Download for Windows
A Windows ZIP package is built and published through GitHub Actions:
1. Open the repository's **Actions** tab.
2. Select **Build and publish LAZY Windows package**.
3. Choose **Run workflow** and keep the tag as `v5.4.1`.
4. When the workflow finishes successfully, open **Releases** and download `LAZY-5.4.1-Windows.zip`.

The ZIP contains the LAZY application source, dependency list, example settings, and Windows install/run scripts. Python, Ollama, and the AI models are separate prerequisites; the installer installs Python packages and the offline voice model.

## Supporting applications and offline packages
The separate [LAZY Supporting Applications repository](https://github.com/BradleyGother/LAZY-Supporting-Applications) will catalogue and distribute approved Windows support installers, offline model packages, checksums, and the separate online/offline installer assets. Supporting-software versions are not upgraded until compatibility with LAZY's pinned dependencies, models, Windows requirements, and install/update scripts has been checked and approved. Large binaries will be hosted as versioned GitHub Release assets rather than added to normal Git history.

## Direct source-file download
- [Download LAZY 5.4.1 app.py](https://raw.githubusercontent.com/BradleyGother/LAYZ/main/lazy/v5.4/app.py)
- [View app.py on GitHub](https://github.com/BradleyGother/LAYZ/blob/main/lazy/v5.4/app.py)

**Note:** `app.py` is one source file, not the complete application. For a working installation, download the Windows ZIP package above so the required supporting files are included.

## Source and installation instructions
- [LAZY 5.4.1 — Desktop Assistant with voice controls](lazy/v5.4/README.md)
- [Windows release workflow](.github/workflows/windows-release.yml)

For the latest Windows installation, extract the ZIP and follow its README.

## Community benchmark registry

LAZY's benchmark results are being collected in a public, privacy-reviewed registry. See the [community benchmark records](benchmark-results/README.md), [contribution guide](benchmark-results/CONTRIBUTING.md), and [interactive comparison dashboard](benchmark-results/dashboard.html). The registry records the exact software, models, hardware and backend evidence so contributors can compare results responsibly. New submissions are reviewed before being marked verified.
