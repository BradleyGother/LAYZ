"""Start LAZY and display the actual installed application version."""
from __future__ import annotations

import os
import re
import sys
from pathlib import Path

import uvicorn
from app import app


def update_launcher_version(version: str, launcher: Path | None = None) -> None:
    """Keep the batch launcher's next startup message in sync with app.version."""
    path = launcher or Path(__file__).resolve().with_name("run_windows.bat")
    if not path.is_file():
        return
    content = path.read_text(encoding="utf-8")
    updated, count = re.subn(
        r"(?im)^echo Starting LAZY [^\r\n]*",
        f"echo Starting LAZY {version} at http://127.0.0.1:8766",
        content,
        count=1,
    )
    if count and updated != content:
        path.write_text(updated, encoding="utf-8", newline="")


def show_startup_version(version: str, stream=None) -> None:
    """Replace the launcher's preceding generic/stale line where VT is available."""
    output = stream or sys.stdout
    message = f"Starting LAZY {version} at http://127.0.0.1:8766"
    if os.name == "nt" and output.isatty():
        try:
            import ctypes

            kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
            kernel32.GetStdHandle.argtypes = [ctypes.c_uint32]
            kernel32.GetStdHandle.restype = ctypes.c_void_p
            kernel32.GetConsoleMode.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint32)]
            kernel32.GetConsoleMode.restype = ctypes.c_int
            kernel32.SetConsoleMode.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
            kernel32.SetConsoleMode.restype = ctypes.c_int
            handle = kernel32.GetStdHandle(0xFFFFFFF5)
            mode = ctypes.c_uint()
            if handle and kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
                if kernel32.SetConsoleMode(handle, mode.value | 0x0004):
                    output.write("\x1b[1A\x1b[2K" + message + "\n")
                    output.flush()
                    return
        except (AttributeError, OSError, ValueError):
            pass
    print(message, file=output, flush=True)


if __name__ == "__main__":
    update_launcher_version(app.version)
    show_startup_version(app.version)
    uvicorn.run("app:app", host="127.0.0.1", port=8766, log_level="info")
