"""Safe, manifest-driven updater for LAZY 5.4 (Windows)."""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import shutil
import sys
import time
import urllib.request
from pathlib import Path
from typing import Any

MANIFEST_URL = (
    "https://raw.githubusercontent.com/BradleyGother/LAYZ/main/"
    "lazy/v5.4/update_manifest.json"
)
# Only application source files explicitly listed here may ever be replaced.
ALLOWED_FILES = {"app.py", "update_manager.py", "voice_engine.py", "desktop_agent.py"}
TIMEOUT = 30


def _read_url(url: str) -> bytes:
    request = urllib.request.Request(
        url, headers={"User-Agent": "LAZY-Desktop-Updater/5.4"}
    )
    with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
        return response.read(5_000_001)


def _manifest() -> dict[str, Any]:
    raw = _read_url(MANIFEST_URL)
    if len(raw) > 5_000_000:
        raise ValueError("The update manifest is unexpectedly large.")
    data = json.loads(raw.decode("utf-8"))
    if not isinstance(data, dict) or not isinstance(data.get("files"), list):
        raise ValueError("The update manifest is invalid.")
    version = data.get("version")
    if not isinstance(version, str) or not version.replace(".", "").isdigit():
        raise ValueError("The update version is invalid.")
    return data


def _version_tuple(value: str) -> tuple[int, ...]:
    return tuple(int(part) for part in value.split("."))


def check_for_updates(current_version: str) -> dict[str, Any]:
    data = _manifest()
    latest = data["version"]
    return {
        "current_version": current_version,
        "latest_version": latest,
        "update_available": _version_tuple(latest) > _version_tuple(current_version),
        "notes": str(data.get("notes", ""))[:500],
    }


def _download_and_stage(root: Path, data: dict[str, Any]) -> Path:
    stage = root / ".lazy_update" / "staged"
    if stage.exists():
        shutil.rmtree(stage)
    stage.mkdir(parents=True, exist_ok=True)
    entries = data["files"]
    if not entries:
        raise ValueError("The update contains no files.")
    seen: set[str] = set()
    for item in entries:
        if not isinstance(item, dict):
            raise ValueError("An update file entry is invalid.")
        name = item.get("name")
        digest = item.get("git_blob_sha")
        if name not in ALLOWED_FILES or name in seen:
            raise ValueError(f"Update file is not allowed: {name!r}")
        if not isinstance(digest, str) or len(digest) != 40:
            raise ValueError(f"Missing Git blob checksum for {name}.")
        seen.add(name)
        url = f"https://raw.githubusercontent.com/BradleyGother/LAYZ/main/lazy/v5.4/{name}"
        payload = _read_url(url)
        blob = hashlib.sha1(f"blob {len(payload)}\0".encode("ascii") + payload).hexdigest()
        if blob.lower() != digest.lower():
            raise ValueError(f"Integrity check failed for {name}; nothing was installed.")
        (stage / name).write_bytes(payload)
    return stage


def stage_update_and_restart(current_version: str, parent_pid: int) -> dict[str, str]:
    if os.name != "nt":
        raise RuntimeError("The one-click updater currently supports Windows only.")
    root = Path(__file__).resolve().parent
    data = _manifest()
    latest = str(data["version"])
    if _version_tuple(latest) <= _version_tuple(current_version):
        raise RuntimeError("LAZY is already up to date.")
    stage = _download_and_stage(root, data)

    # A detached helper waits for this server process to exit, then replaces only
    # the verified allowlisted source files and launches the normal run script.
    helper_code = r"""
import ctypes, os, shutil, subprocess, sys, time
pid, root, stage = int(sys.argv[1]), sys.argv[2], sys.argv[3]
root, stage = os.path.abspath(root), os.path.abspath(stage)
log_path = os.path.join(root, ".lazy_update", "update.log")
os.makedirs(os.path.dirname(log_path), exist_ok=True)
def log(message):
    with open(log_path, "a", encoding="utf-8") as f:
        f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + message + "\n")
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
kernel32.OpenProcess.argtypes = [ctypes.c_uint32, ctypes.c_int, ctypes.c_uint32]
kernel32.OpenProcess.restype = ctypes.c_void_p
kernel32.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
kernel32.WaitForSingleObject.restype = ctypes.c_uint32
kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
kernel32.CloseHandle.restype = ctypes.c_int
handle = kernel32.OpenProcess(0x00100000, False, pid)  # SYNCHRONIZE
if handle:
    result = kernel32.WaitForSingleObject(handle, 120000)
    kernel32.CloseHandle(handle)
    if result != 0:
        log("Timed out waiting for LAZY to stop; update not applied.")
        raise SystemExit(2)
else:
    # If the process has already exited, Windows reports ERROR_INVALID_PARAMETER.
    if ctypes.get_last_error() != 87:
        log("Could not verify that LAZY stopped; update not applied.")
        raise SystemExit(2)
allowed = {"app.py", "update_manager.py", "voice_engine.py", "desktop_agent.py"}
backup = os.path.join(root, ".lazy_update", "backup")
os.makedirs(backup, exist_ok=True)
try:
    for name in os.listdir(stage):
        if name not in allowed:
            raise RuntimeError("Unexpected staged file: " + name)
        target = os.path.join(root, name)
        if os.path.exists(target):
            shutil.copy2(target, os.path.join(backup, name))
        shutil.copy2(os.path.join(stage, name), target)
    log("Verified update files installed.")
    subprocess.Popen(["cmd.exe", "/c", os.path.join(root, "run_windows.bat")],
                     cwd=root, creationflags=0x00000010 | 0x00000200)
    log("LAZY restart launched.")
except Exception as exc:
    log("Update failed: " + repr(exc) + ". Restoring backups.")
    for name in allowed:
        saved = os.path.join(backup, name)
        if os.path.exists(saved):
            shutil.copy2(saved, os.path.join(root, name))
    subprocess.Popen(["cmd.exe", "/c", os.path.join(root, "run_windows.bat")],
                     cwd=root, creationflags=0x00000010 | 0x00000200)
"""
    command = [sys.executable, "-c", helper_code, str(parent_pid), str(root), str(stage)]
    creationflags = getattr(subprocess, "DETACHED_PROCESS", 0x00000008) | getattr(
        subprocess, "CREATE_NEW_PROCESS_GROUP", 0x00000200
    )
    subprocess.Popen(
        command,
        cwd=str(root),
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        close_fds=True,
        creationflags=creationflags,
    )
    return {
        "status": "staged",
        "message": f"Update {latest} downloaded and verified. LAZY is restarting to install it.",
    }
