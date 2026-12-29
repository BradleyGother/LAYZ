"""Install local Vosk US English models without replacing existing models.

The intermediate lgraph model is preferred. The existing small model is retained
as a fallback. Downloads happen only during installation; recognition is offline.
"""
from __future__ import annotations

import shutil
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
MODELS = ROOT / "models"
MODEL_SPECS = (
    ("vosk-model-en-us-0.22-lgraph", "https://alphacephei.com/vosk/models/vosk-model-en-us-0.22-lgraph.zip"),
    ("vosk-model-small-en-us-0.15", "https://alphacephei.com/vosk/models/vosk-model-small-en-us-0.15.zip"),
)


def valid_model(path: Path) -> bool:
    return (path / "am" / "final.mdl").is_file() and (path / "conf" / "mfcc.conf").is_file()


def install_model(name: str, url: str) -> bool:
    MODELS.mkdir(parents=True, exist_ok=True)
    destination = MODELS / name
    if valid_model(destination):
        print(f"{name} already installed.")
        return True

    archive_path = MODELS / f".{name}.zip.part"
    staging = MODELS / f".{name}.staging"
    shutil.rmtree(staging, ignore_errors=True)
    archive_path.unlink(missing_ok=True)
    try:
        print(f"Downloading {name} from the official Vosk host (one-time install download)…")
        request = urllib.request.Request(url, headers={"User-Agent": "LAZY-Offline-Installer"})
        with urllib.request.urlopen(request, timeout=60) as response, archive_path.open("wb") as output:
            shutil.copyfileobj(response, output)

        with zipfile.ZipFile(archive_path) as archive:
            root = staging.resolve()
            for info in archive.infolist():
                target = (staging / info.filename).resolve()
                if target != root and root not in target.parents:
                    raise RuntimeError("Unsafe path in model archive.")
            archive.extractall(staging)

        extracted = staging / name
        if not valid_model(extracted):
            raise RuntimeError(f"Archive did not contain a valid {name} model.")

        # Keep the old folder untouched until the new model has been fully validated.
        if destination.exists():
            shutil.rmtree(destination)
        extracted.replace(destination)
        print(f"{name} installed successfully.")
        return True
    except Exception as exc:
        print(f"Could not install {name}: {exc}")
        return False
    finally:
        archive_path.unlink(missing_ok=True)
        shutil.rmtree(staging, ignore_errors=True)


def main():
    MODELS.mkdir(exist_ok=True)
    results = {name: install_model(name, url) for name, url in MODEL_SPECS}
    if not any(results.values()):
        raise RuntimeError("No usable Vosk model is installed. Check the connection and rerun install_windows.bat.")
    if not results[MODEL_SPECS[0][0]]:
        print("The intermediate model is unavailable; LAZY will use the small local fallback if present.")
    if not results[MODEL_SPECS[1][0]]:
        print("The small fallback is unavailable; the intermediate model remains usable if installed.")
    print("Vosk installation complete. Speech recognition runs locally/offline after model download.")


if __name__ == "__main__":
    main()
