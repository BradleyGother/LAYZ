"""Safe, manifest-driven updater for LAZY 6.0 on Windows."""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path
from typing import Any

MANIFEST_URL = (
    "https://raw.githubusercontent.com/BradleyGother/LAYZ/"
    "main/lazy/v6.0/update_manifest.json"
)
ALLOWED_FILES = {
    "app.py",
    "update_manager.py",
    "agent_runtime.py",
    "desktop_agent.py",
    "voice_engine.py",
    "voice_audio.py",
    "run_lazy.py",
}
TIMEOUT = 30


def _read_url(url: str) -> bytes:
    request = urllib.request.Request(
        url, headers={"User-Agent": "LAZY-Desktop-Updater/6.0"}
    )
    with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
        payload = response.read(5_000_001)
    if len(payload) > 5_000_000:
        raise ValueError("The update download is unexpectedly large.")
    return payload


def _manifest() -> dict[str, Any]:
    data = json.loads(_read_url(MANIFEST_URL).decode("utf-8"))
    if not isinstance(data, dict) or not isinstance(data.get("files"), list):
        raise ValueError("The update manifest is invalid.")
    version = data.get("version")
    if not isinstance(version, str) or not version:
        raise ValueError("The update version is invalid.")
    _version_tuple(version)
    return data


def _version_tuple(value: str) -> tuple[int, ...]:
    # Development suffixes (for example 6.0.0-dev) compare as their numeric
    # release version. A later numeric release such as 6.0.1 is newer.
    numeric = value.split("-", 1)[0].split("+", 1)[0]
    parts = numeric.split(".")
    if not parts or any(not part.isdigit() for part in parts):
        raise ValueError(f"Invalid LAZY version: {value!r}")
    return tuple(int(part) for part in parts)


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
    entries = data["files"]
    if not entries:
        raise ValueError("The update contains no files.")
    stage = root / ".lazy_update" / "staged"
    if stage.exists():
        shutil.rmtree(stage)
    stage.mkdir(parents=True, exist_ok=True)
    seen: set[str] = set()
    try:
        for item in entries:
            if not isinstance(item, dict):
                raise ValueError("An update file entry is invalid.")
            name = item.get("name")
            digest = item.get("git_blob_sha")
            if not isinstance(name, str) or name not in ALLOWED_FILES or name in seen:
                raise ValueError(f"Update file is not allowed: {name!r}")
            if not isinstance(digest, str) or len(digest) != 40:
                raise ValueError(f"Missing Git blob checksum for {name}.")
            seen.add(name)
            url = (
                "https://raw.githubusercontent.com/BradleyGother/LAYZ/"
                "main/lazy/v6.0/"
                + name
            )
            payload = _read_url(url)
            blob = hashlib.sha1(
                f"blob {len(payload)}\0".encode("ascii") + payload
            ).hexdigest()
            if blob.lower() != digest.lower():
                raise ValueError(
                    f"Integrity check failed for {name}; nothing was installed."
                )
            (stage / name).write_bytes(payload)
    except Exception:
        shutil.rmtree(stage, ignore_errors=True)
        raise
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

    # A detached helper waits for the web server to exit before replacing files.
    helper_code = r"""
import ctypes, json, os, shutil, subprocess, sys, time
pid, root, stage = int(sys.argv[1]), os.path.abspath(sys.argv[2]), os.path.abspath(sys.argv[3])
pip_packages = json.loads(sys.argv[4])
log_dir = os.path.join(root, ".lazy_update")
os.makedirs(log_dir, exist_ok=True)
log_path = os.path.join(log_dir, "update.log")
def log(message):
    with open(log_path, "a", encoding="utf-8") as stream:
        stream.write(time.strftime("%Y-%m-%d %H:%M:%S ") + message + "\n")
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
kernel32.OpenProcess.argtypes = [ctypes.c_uint32, ctypes.c_int, ctypes.c_uint32]
kernel32.OpenProcess.restype = ctypes.c_void_p
kernel32.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
kernel32.WaitForSingleObject.restype = ctypes.c_uint32
kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
kernel32.CloseHandle.restype = ctypes.c_int
handle = kernel32.OpenProcess(0x00100000, False, pid)
if handle:
    result = kernel32.WaitForSingleObject(handle, 120000)
    kernel32.CloseHandle(handle)
    if result != 0:
        log("Timed out waiting for LAZY to stop; update not applied.")
        raise SystemExit(2)
elif ctypes.get_last_error() != 87:
    log("Could not verify that LAZY stopped; update not applied.")
    raise SystemExit(2)
allowed = {"app.py", "update_manager.py", "agent_runtime.py", "desktop_agent.py", "voice_engine.py", "voice_audio.py", "run_lazy.py"}
backup = os.path.join(log_dir, "backup")
os.makedirs(backup, exist_ok=True)
created = []
saved = []
try:
    # Install only missing, pinned audio packages. The dry run must not plan to
    # replace any distribution already present in LAZY's virtual environment.
    if pip_packages:
        python = os.path.join(root, ".venv", "Scripts", "python.exe")
        if not os.path.isfile(python):
            raise RuntimeError("LAZY's virtual-environment Python was not found; dependencies were not changed.")
        plan_path = os.path.join(log_dir, "dependency-plan.json")
        dry_run = subprocess.run(
            [python, "-m", "pip", "install", "--dry-run", "--report", plan_path,
             "--only-binary=:all:", "--disable-pip-version-check", *pip_packages],
            capture_output=True, text=True
        )
        if dry_run.returncode != 0:
            raise RuntimeError("Dependency compatibility dry run failed; no new packages were installed: " + dry_run.stderr[-1200:])
        with open(plan_path, "r", encoding="utf-8") as stream:
            plan = json.load(stream)
        import importlib.metadata
        installed = {
            dist.metadata["Name"].casefold().replace("_", "-"): dist.version
            for dist in importlib.metadata.distributions()
            if dist.metadata.get("Name")
        }
        replacements = []
        for item in plan.get("install", []):
            metadata = item.get("metadata", {})
            name = str(metadata.get("name", "")).casefold().replace("_", "-")
            version = str(metadata.get("version", ""))
            current = installed.get(name)
            if current is not None and current != version:
                replacements.append(name + " " + current + " -> " + version)
        if replacements:
            raise RuntimeError(
                "Audio update would replace existing supporting packages; "
                "update aborted without changing them: " + ", ".join(replacements)
            )
        install = subprocess.run(
            [python, "-m", "pip", "install", "--only-binary=:all:",
             "--disable-pip-version-check", *pip_packages],
            capture_output=True, text=True
        )
        if install.returncode != 0:
            raise RuntimeError("Could not install the new local audio packages: " + install.stderr[-1200:])
        check = subprocess.run(
            [python, "-m", "pip", "check"], capture_output=True, text=True
        )
        if check.returncode != 0:
            raise RuntimeError("Python dependency check failed after installation: " + check.stdout[-1200:] + check.stderr[-1200:])
        log("Pinned local audio packages installed; no existing package versions were replaced.")
    names = os.listdir(stage)
    if not names or any(name not in allowed for name in names):
        raise RuntimeError("Staged update contains missing or unexpected files.")
    for name in names:
        target = os.path.join(root, name)
        if os.path.exists(target):
            shutil.copy2(target, os.path.join(backup, name))
            saved.append(name)
        else:
            created.append(name)
        temporary = target + ".lazy-new"
        shutil.copy2(os.path.join(stage, name), temporary)
        os.replace(temporary, target)
    import urllib.request, zipfile
    model_root = os.path.join(root, "models")
    preferred = os.path.join(model_root, "vosk-model-en-us-0.22-lgraph")
    fallback = os.path.join(model_root, "vosk-model-small-en-us-0.15")
    def valid_model(path):
        return (os.path.isfile(os.path.join(path, "am", "final.mdl")) and
                os.path.isfile(os.path.join(path, "conf", "mfcc.conf")))
    if not valid_model(preferred):
        staging = os.path.join(model_root, ".vosk-model-en-us-0.22-lgraph.staging")
        archive_path = os.path.join(model_root, ".vosk-model-en-us-0.22-lgraph.zip.part")
        try:
            os.makedirs(model_root, exist_ok=True)
            shutil.rmtree(staging, ignore_errors=True)
            os.makedirs(staging, exist_ok=True)
            request = urllib.request.Request(
                "https://alphacephei.com/vosk/models/vosk-model-en-us-0.22-lgraph.zip",
                headers={"User-Agent": "LAZY-Desktop-Updater/6.0"}
            )
            log("Downloading the intermediate Vosk model from the official host. Recognition remains local/offline.")
            with urllib.request.urlopen(request, timeout=60) as response, open(archive_path, "wb") as output:
                shutil.copyfileobj(response, output)
            with zipfile.ZipFile(archive_path) as model_zip:
                staging_root = os.path.realpath(staging)
                for info in model_zip.infolist():
                    target = os.path.realpath(os.path.join(staging, info.filename))
                    if os.path.commonpath([staging_root, target]) != staging_root:
                        raise RuntimeError("Unsafe path in Vosk model archive.")
                model_zip.extractall(staging)
            extracted = os.path.join(staging, "vosk-model-en-us-0.22-lgraph")
            if not valid_model(extracted):
                raise RuntimeError("Downloaded Vosk archive did not contain a valid model.")
            if os.path.exists(preferred):
                shutil.rmtree(preferred)
            os.replace(extracted, preferred)
            log("Intermediate Vosk model installed and validated.")
        except Exception as exc:
            log("Intermediate Vosk model could not be installed: " + repr(exc))
        finally:
            try:
                os.remove(archive_path)
            except FileNotFoundError:
                pass
            shutil.rmtree(staging, ignore_errors=True)
    if not valid_model(preferred) and not valid_model(fallback):
        raise RuntimeError("No valid local Vosk model remains; previous application files will be restored.")
    if not valid_model(preferred):
        log("Using the existing small Vosk model as the local fallback.")
    log("Verified update files and local Vosk model state.")
    subprocess.Popen(["cmd.exe", "/c", os.path.join(root, "run_windows.bat")],
                     cwd=root, creationflags=0x00000010 | 0x00000200)
    log("LAZY restart launched.")
except Exception as exc:
    log("Update failed: " + repr(exc) + ". Restoring previous files.")
    for name in saved:
        shutil.copy2(os.path.join(backup, name), os.path.join(root, name))
    for name in created:
        try: os.remove(os.path.join(root, name))
        except FileNotFoundError: pass
    subprocess.Popen(["cmd.exe", "/c", os.path.join(root, "run_windows.bat")],
                     cwd=root, creationflags=0x00000010 | 0x00000200)
finally:
    shutil.rmtree(stage, ignore_errors=True)
"""
    pip_packages = data.get("pip_packages", [])
    if not isinstance(pip_packages, list) or any(
        not isinstance(package, str) or not package.strip() for package in pip_packages
    ):
        shutil.rmtree(stage, ignore_errors=True)
        raise ValueError("The update dependency list is invalid.")
    command = [
        sys.executable, "-c", helper_code, str(parent_pid), str(root), str(stage),
        json.dumps(pip_packages),
    ]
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
        "message": (
            f"Update {latest} downloaded and verified. "
            "LAZY is closing and will restart to install it."
        ),
    }
