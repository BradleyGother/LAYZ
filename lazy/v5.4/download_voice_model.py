"""Download and safely unpack the small offline Vosk English model."""
import zipfile
import urllib.request
from pathlib import Path

URL = "https://alphacephei.com/vosk/models/vosk-model-small-en-us-0.15.zip"
MODELS = Path("models")
TARGET = MODELS / "vosk-model-small-en-us-0.15"
ARCHIVE = MODELS / "vosk-model-small-en-us-0.15.zip"

def main():
    MODELS.mkdir(exist_ok=True)
    if TARGET.exists():
        print("Vosk model already installed.")
        return
    print("Downloading offline English speech model (about 40 MB)…")
    urllib.request.urlretrieve(URL, ARCHIVE)
    print("Extracting speech model…")
    with zipfile.ZipFile(ARCHIVE) as zf:
        root = TARGET.resolve()
        for item in zf.infolist():
            dest = (MODELS / item.filename).resolve()
            if root not in dest.parents and dest != root:
                raise RuntimeError("Unsafe path in model archive.")
        zf.extractall(MODELS)
    ARCHIVE.unlink(missing_ok=True)
    print("Offline speech model installed.")

if __name__ == "__main__":
    main()
