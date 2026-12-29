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


def test_updater_allows_voice_engine_pipeline_but_not_unapproved_new_modules():
    assert "voice_engine.py" in update_manager.ALLOWED_FILES
    assert "app.py" in update_manager.ALLOWED_FILES
    assert "voice_audio.py" not in update_manager.ALLOWED_FILES


def test_updater_helper_compiles_and_protects_existing_packages():
    import ast
    import inspect

    source = inspect.getsource(update_manager.stage_update_and_restart)
    tree = ast.parse(source)
    helper = None
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and any(
            isinstance(target, ast.Name) and target.id == "helper_code"
            for target in node.targets
        ):
            if isinstance(node.value, ast.Constant) and isinstance(node.value.value, str):
                helper = node.value.value
                break
    assert helper is not None
    compile(helper, "<lazy-update-helper>", "exec")
    assert "--dry-run" in helper
    assert "--no-cache-dir" in helper
    assert "--only-binary=:all:" in helper
    assert '"-m", "pip", "check"' in helper
    assert "would replace existing supporting packages" in helper


def test_manifest_audio_package_pins_are_exact_and_non_cloud():
    import voice_engine

    assert voice_engine.LOCAL_AUDIO_PACKAGES == (
        "echoff==0.3.0",
        "livekit==1.1.18",
        "PyAudioWPatch==0.2.12.8",
        "voice-denoisers==0.3.0",
        "soxr==1.2.0",
    )



def test_update_manifest_hashes_match_all_allowlisted_application_files():
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    manifest = json.loads((root / "update_manifest.json").read_text(encoding="utf-8"))
    for item in manifest["files"]:
        payload = (root / item["name"]).read_bytes()
        # Windows checkouts may normalize LF blobs to CRLF working-tree bytes.
        payload = payload.replace(b"\r\n", b"\n")
        assert git_blob_sha(payload) == item["git_blob_sha"], item["name"]
