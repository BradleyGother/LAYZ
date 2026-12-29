import io
import zipfile
from pathlib import Path

import download_voice_model


def _model_archive(model_name):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr(f"{model_name}/am/final.mdl", b"model")
        archive.writestr(f"{model_name}/conf/mfcc.conf", b"config")
    return buffer.getvalue()


def test_valid_model_is_not_downloaded_again(tmp_path, monkeypatch):
    models = tmp_path / "models"
    target = models / "vosk-model-en-us-0.22-lgraph"
    (target / "am").mkdir(parents=True)
    (target / "conf").mkdir()
    (target / "am" / "final.mdl").write_bytes(b"model")
    (target / "conf" / "mfcc.conf").write_bytes(b"config")
    monkeypatch.setattr(download_voice_model, "MODELS", models)

    def unexpected_download(*args, **kwargs):
        raise AssertionError("Existing model should not be downloaded again")

    monkeypatch.setattr(download_voice_model.urllib.request, "urlopen", unexpected_download)
    assert download_voice_model.install_model(target.name, "https://example.invalid/model.zip")
    assert (target / "am" / "final.mdl").read_bytes() == b"model"


def test_download_extracts_and_validates_model_atomically(tmp_path, monkeypatch):
    models = tmp_path / "models"
    monkeypatch.setattr(download_voice_model, "MODELS", models)
    payload = _model_archive("vosk-model-en-us-0.22-lgraph")
    monkeypatch.setattr(
        download_voice_model.urllib.request,
        "urlopen",
        lambda *args, **kwargs: io.BytesIO(payload),
    )

    assert download_voice_model.install_model(
        "vosk-model-en-us-0.22-lgraph",
        "https://alphacephei.com/vosk/models/vosk-model-en-us-0.22-lgraph.zip",
    )
    assert download_voice_model.valid_model(models / "vosk-model-en-us-0.22-lgraph")
    assert not list(models.glob("*.part"))


def test_unsafe_archive_is_rejected_and_existing_small_model_is_preserved(tmp_path, monkeypatch):
    models = tmp_path / "models"
    monkeypatch.setattr(download_voice_model, "MODELS", models)
    small = models / "vosk-model-small-en-us-0.15"
    (small / "am").mkdir(parents=True)
    (small / "conf").mkdir()
    (small / "am" / "final.mdl").write_bytes(b"last-known-good")
    (small / "conf" / "mfcc.conf").write_bytes(b"config")

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("../outside.txt", b"bad")
    monkeypatch.setattr(
        download_voice_model.urllib.request,
        "urlopen",
        lambda *args, **kwargs: io.BytesIO(buffer.getvalue()),
    )

    assert not download_voice_model.install_model(
        "vosk-model-en-us-0.22-lgraph",
        "https://alphacephei.com/vosk/models/vosk-model-en-us-0.22-lgraph.zip",
    )
    assert (small / "am" / "final.mdl").read_bytes() == b"last-known-good"
