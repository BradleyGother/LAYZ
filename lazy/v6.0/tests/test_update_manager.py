import hashlib
import json
import pytest
import update_manager


def git_blob_sha(payload: bytes) -> str:
    return hashlib.sha1(f"blob {len(payload)}\0".encode("ascii") + payload).hexdigest()


def test_version_comparison_accepts_development_suffix():
    assert update_manager._version_tuple("6.0.0-dev") == (6, 0, 0)
    assert update_manager._version_tuple("6.0.1") > update_manager._version_tuple("6.0.0-dev")


def test_check_for_updates_reports_newer_version(monkeypatch):
    monkeypatch.setattr(update_manager, "_manifest", lambda: {
        "version": "6.0.1", "notes": "Test update", "files": []
    })
    result = update_manager.check_for_updates("6.0.0-dev")
    assert result["update_available"] is True
    assert result["latest_version"] == "6.0.1"


def test_check_for_updates_reports_current_version(monkeypatch):
    monkeypatch.setattr(update_manager, "_manifest", lambda: {
        "version": "6.0.0", "notes": "", "files": []
    })
    assert update_manager.check_for_updates("6.0.0-dev")["update_available"] is False


def test_download_stage_verifies_git_blob_hash(tmp_path, monkeypatch):
    payload = b"print('LAZY updater test')\\n"
    monkeypatch.setattr(update_manager, "_read_url", lambda url: payload)
    data = {"files": [{"name": "app.py", "git_blob_sha": git_blob_sha(payload)}]}
    stage = update_manager._download_and_stage(tmp_path, data)
    assert (stage / "app.py").read_bytes() == payload


def test_download_stage_rejects_unapproved_file(tmp_path):
    with pytest.raises(ValueError, match="not allowed"):
        update_manager._download_and_stage(tmp_path, {
            "files": [{"name": "dangerous.bat", "git_blob_sha": "0" * 40}]
        })


def test_download_stage_rejects_checksum_mismatch(tmp_path, monkeypatch):
    monkeypatch.setattr(update_manager, "_read_url", lambda url: b"untrusted")
    with pytest.raises(ValueError, match="Integrity check failed"):
        update_manager._download_and_stage(tmp_path, {
            "files": [{"name": "app.py", "git_blob_sha": "0" * 40}]
        })


def test_manifest_requires_file_list(monkeypatch):
    monkeypatch.setattr(update_manager, "_read_url", lambda url: json.dumps({
        "version": "6.0.1"
    }).encode())
    with pytest.raises(ValueError, match="manifest is invalid"):
        update_manager._manifest()


def test_check_for_updates_does_not_repeat_installed_version(monkeypatch):
    monkeypatch.setattr(update_manager, "_manifest", lambda: {
        "version": "6.0.1", "notes": "Installed release", "files": []
    })
    result = update_manager.check_for_updates("6.0.1")
    assert result["current_version"] == "6.0.1"
    assert result["latest_version"] == "6.0.1"
    assert result["update_available"] is False


def test_update_manifest_can_stage_offline_model_installer(tmp_path, monkeypatch):
    payload = b"print('install local Vosk model')\\n"
    monkeypatch.setattr(update_manager, "_read_url", lambda url: payload)
    data = {"files": [{"name": "download_voice_model.py", "git_blob_sha": git_blob_sha(payload)}]}
    stage = update_manager._download_and_stage(tmp_path, data)
    assert (stage / "download_voice_model.py").read_bytes() == payload
