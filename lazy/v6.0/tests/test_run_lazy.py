from pathlib import Path

import run_lazy


def test_launcher_version_is_updated_from_running_app(tmp_path):
    launcher = tmp_path / "run_windows.bat"
    launcher.write_text(
        "@echo off\necho Starting LAZY 6.0 at http://127.0.0.1:8766\npython run_lazy.py\n",
        encoding="utf-8",
    )
    run_lazy.update_launcher_version("6.0.13", launcher)
    assert "echo Starting LAZY 6.0.13 at http://127.0.0.1:8766" in launcher.read_text(encoding="utf-8")


def test_launcher_version_update_is_idempotent(tmp_path):
    launcher = tmp_path / "run_windows.bat"
    launcher.write_text(
        "echo Starting LAZY 6.0.13 at http://127.0.0.1:8766\n",
        encoding="utf-8",
    )
    run_lazy.update_launcher_version("6.0.13", launcher)
    assert launcher.read_text(encoding="utf-8").count("Starting LAZY 6.0.13") == 1


def test_startup_version_fallback_prints_actual_version(capsys, monkeypatch):
    monkeypatch.setattr(run_lazy.os, "name", "posix")
    run_lazy.show_startup_version("6.0.13")
    assert "Starting LAZY 6.0.13 at http://127.0.0.1:8766" in capsys.readouterr().out
