"""Download and safely extract the offline Vosk English model."""
from __future__ import annotations
import shutil, urllib.request, zipfile
from pathlib import Path
URL="https://alphacephei.com/vosk/models/vosk-model-small-en-us-0.15.zip"
ROOT=Path(__file__).resolve().parent
MODELS=ROOT/"models"
DEST=MODELS/"vosk-model-small-en-us-0.15"
ARCHIVE=MODELS/"vosk-model-small-en-us-0.15.zip"
def main():
    if DEST.is_dir():
        print("Vosk model already installed.");return
    MODELS.mkdir(exist_ok=True)
    print("Downloading offline Vosk English model…")
    urllib.request.urlretrieve(URL,ARCHIVE)
    with zipfile.ZipFile(ARCHIVE) as archive:
        root=MODELS.resolve()
        for info in archive.infolist():
            target=(MODELS/info.filename).resolve()
            if target!=root and root not in target.parents:
                raise RuntimeError("Unsafe path in model archive.")
        archive.extractall(MODELS)
    ARCHIVE.unlink(missing_ok=True)
    if not DEST.is_dir():raise RuntimeError("Vosk model extraction did not produce expected folder.")
    print("Vosk model installed.")
if __name__=="__main__":main()
