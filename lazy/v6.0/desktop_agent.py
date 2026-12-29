"""Validated, local Windows desktop primitives for LAZY 6.0."""
from __future__ import annotations
import base64, io, os, shutil, subprocess, time
from pathlib import Path
from typing import Any
import pyautogui
from PIL import Image

pyautogui.FAILSAFE = True
pyautogui.PAUSE = 0.12


def screen_size() -> dict[str, int]:
    w, h = pyautogui.size()
    return {"width": int(w), "height": int(h)}

def capture_screen(max_width: int = 1440) -> str:
    image = pyautogui.screenshot().convert("RGB")
    if image.width > max_width:
        image = image.resize((max_width, round(image.height * max_width / image.width)), Image.Resampling.LANCZOS)
    out = io.BytesIO()
    image.save(out, format="JPEG", quality=75, optimize=True)
    return base64.b64encode(out.getvalue()).decode("ascii")

def copy_text_to_clipboard(text: str) -> dict[str, Any]:
    """Copy user-requested text to the local Windows clipboard without a dependency."""
    if not isinstance(text, str) or len(text) > 100000:
        raise ValueError("Clipboard text must be a string of at most 100,000 characters.")
    if __import__("os").name != "nt":
        raise RuntimeError("Native clipboard access is available only on Windows.")
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.WinDLL("user32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    user32.OpenClipboard.argtypes = [wintypes.HWND]
    user32.OpenClipboard.restype = wintypes.BOOL
    user32.EmptyClipboard.restype = wintypes.BOOL
    user32.SetClipboardData.argtypes = [wintypes.UINT, wintypes.HANDLE]
    user32.SetClipboardData.restype = wintypes.HANDLE
    user32.CloseClipboard.restype = wintypes.BOOL
    kernel32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
    kernel32.GlobalAlloc.restype = wintypes.HGLOBAL
    kernel32.GlobalLock.argtypes = [wintypes.HGLOBAL]
    kernel32.GlobalLock.restype = ctypes.c_void_p
    kernel32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
    kernel32.GlobalUnlock.restype = wintypes.BOOL
    kernel32.GlobalFree.argtypes = [wintypes.HGLOBAL]
    kernel32.GlobalFree.restype = wintypes.HGLOBAL

    payload = (text + chr(0)).encode("utf-16-le")
    if not user32.OpenClipboard(None):
        raise OSError("Could not open the Windows clipboard.")
    handle = None
    try:
        if not user32.EmptyClipboard():
            raise OSError("Could not clear the Windows clipboard.")
        handle = kernel32.GlobalAlloc(0x0002, len(payload))
        if not handle:
            raise MemoryError("Could not allocate clipboard memory.")
        pointer = kernel32.GlobalLock(handle)
        if not pointer:
            raise OSError("Could not lock clipboard memory.")
        ctypes.memmove(pointer, payload, len(payload))
        kernel32.GlobalUnlock(handle)
        if not user32.SetClipboardData(13, handle):
            raise OSError("Could not publish text to the Windows clipboard.")
        handle = None  # Windows owns the allocation after SetClipboardData succeeds.
    finally:
        if handle:
            kernel32.GlobalFree(handle)
        user32.CloseClipboard()
    return {"status": "copied", "characters": len(text)}


def execute_action(action: dict[str, Any]) -> dict[str, Any]:
    """Execute one validated local desktop action; launches never use a shell."""
    if not isinstance(action, dict) or set(action) - {"type", "application", "x", "y", "x1", "y1", "x2", "y2", "button", "text", "key", "amount", "seconds"}:
        raise ValueError("Action contains unsupported fields.")
    kind = action.get("type")
    fields_by_action = {
        "launch": {"type", "application"},
        "launch_search": {"type", "application"},
        "move": {"type", "x", "y"},
        "drag": {"type", "x1", "y1", "x2", "y2"},
        "click": {"type", "x", "y", "button"},
        "type": {"type", "text"},
        "press": {"type", "key"},
        "hotkey": {"type", "text"},
        "scroll": {"type", "amount"},
        "wait": {"type", "seconds"},
        "finish": {"type"},
    }
    if kind not in fields_by_action or set(action) - fields_by_action[kind]:
        raise ValueError("Action contains fields that are not valid for its action type.")
    if kind == "launch":
        application = action.get("application")
        if not isinstance(application, str):
            raise ValueError("Application must be a name or an executable path.")
        application = application.strip().strip(chr(34))
        if not application or len(application) > 260 or any(ord(char) < 32 for char in application):
            raise ValueError("Application name or executable path is invalid.")
        candidate = Path(application).expanduser()
        has_path = "\\" in application or "/" in application
        if has_path or candidate.is_file():
            if candidate.suffix.lower() != ".exe" or not candidate.is_file():
                raise FileNotFoundError(f"Executable does not exist: {application}")
            executable = str(candidate.resolve())
            subprocess.Popen([executable], shell=False, cwd=str(candidate.resolve().parent))
            return {"status": "launched", "application": executable}
        if application.casefold() in {"notepad", "notepad.exe"}:
            # Prefer the real Windows executable over Start-menu search so the
            # following typing action targets the launched editor, not the Start menu.
            windows_root = Path(os.environ.get("WINDIR", r"C:\\Windows"))
            notepad_exe = windows_root / "System32" / "notepad.exe"
            if notepad_exe.is_file():
                executable = str(notepad_exe.resolve())
                subprocess.Popen([executable], shell=False, cwd=str(notepad_exe.parent))
                return {"status": "launched", "application": executable}
        if candidate.suffix.lower() == ".exe":
            # Resolve bare executable names through PATH first (e.g. cmd.exe);
            # if not found there, try the installed-app Start menu index.
            executable = shutil.which(application)
            if executable:
                executable_path = Path(executable).resolve()
                subprocess.Popen([str(executable_path)], shell=False, cwd=str(executable_path.parent))
                return {"status": "launched", "application": str(executable_path)}
            application = candidate.stem
        return execute_action({"type": "launch_search", "application": application})
    if kind == "launch_search":
        name = action.get("application")
        if not isinstance(name, str) or not name.strip() or len(name) > 120:
            raise ValueError("Application search must contain 1–120 characters.")
        name = " ".join(name.split())
        known_names = {"steam": "Steam", "notepad": "Notepad", "calculator": "Calculator", "file explorer": "File Explorer"}
        name = known_names.get(name.casefold(), name)
        if any(ord(char) < 32 for char in name):
            raise ValueError("Application search contains control characters.")
        pyautogui.press("win")
        time.sleep(0.35)
        pyautogui.write(name, interval=0.04)
        time.sleep(0.8)
        pyautogui.press("enter")
        return {"status": "search_launched", "application": name}
    if kind == "move":
        x,y=action.get("x"),action.get("y")
        size=screen_size()
        if type(x) is not int or type(y) is not int or not (0<=x<size["width"] and 0<=y<size["height"]):
            raise ValueError("Move coordinates must be integers within the screen.")
        pyautogui.moveTo(x,y,duration=0.2)
        return {"status":"moved","x":x,"y":y}
    if kind == "drag":
        x1,y1,x2,y2=(action.get(k) for k in ("x1","y1","x2","y2"))
        size=screen_size()
        if any(type(v) is not int for v in (x1,y1,x2,y2)) or not all(0<=x<size["width"] and 0<=y<size["height"] for x,y in ((x1,y1),(x2,y2))):
            raise ValueError("Drag coordinates must be integers within the screen.")
        pyautogui.moveTo(x1,y1,duration=0.15)
        pyautogui.dragTo(x2,y2,duration=0.45,button="left")
        return {"status":"dragged","from":[x1,y1],"to":[x2,y2]}
    if kind == "click":
        x, y = action.get("x"), action.get("y")
        if type(x) is not int or type(y) is not int:
            raise ValueError("Click coordinates must be integers.")
        size = screen_size()
        if not (0 <= x < size["width"] and 0 <= y < size["height"]):
            raise ValueError("Click coordinates are outside the screen.")
        button = action.get("button", "left")
        if button not in {"left", "right", "middle"}:
            raise ValueError("Unsupported mouse button.")
        pyautogui.click(x=x, y=y, button=button)
        return {"status": "clicked", "x": x, "y": y, "button": button}
    if kind == "type":
        value = action.get("text")
        if not isinstance(value, str) or not value or len(value) > 500 or not value.isascii():
            raise ValueError("Typed text must be 1–500 ASCII characters.")
        pyautogui.write(value, interval=0.04)
        return {"status": "typed", "characters": len(value)}
    if kind == "press":
        key = action.get("key")
        allowed = {"enter", "tab", "esc", "escape", "space", "backspace", "up", "down", "left", "right", "home", "end", "ctrl", "alt", "shift", "win"}
        if not isinstance(key, str) or key.lower() not in allowed:
            raise ValueError("Key is not on the approved key list.")
        pyautogui.press("esc" if key.lower() == "escape" else key.lower())
        return {"status": "key_pressed", "key": key.lower()}
    if kind == "hotkey":
        keys = action.get("text")
        allowed = {"ctrl+c", "ctrl+v", "ctrl+a", "ctrl+f", "ctrl+l", "alt+tab", "win+e"}
        if not isinstance(keys, str) or keys.lower() not in allowed:
            raise ValueError("Shortcut is not on the approved shortcut list.")
        pyautogui.hotkey(*keys.lower().split("+"))
        return {"status": "shortcut_pressed", "shortcut": keys.lower()}
    if kind == "scroll":
        amount = action.get("amount")
        if type(amount) is not int or amount == 0 or not -8 <= amount <= 8:
            raise ValueError("Scroll amount must be between -8 and 8, excluding zero.")
        pyautogui.scroll(amount)
        return {"status": "scrolled", "amount": amount}
    if kind == "wait":
        seconds = action.get("seconds", 1)
        if type(seconds) not in {int, float} or not 0 <= seconds <= 3:
            raise ValueError("Wait must be between 0 and 3 seconds.")
        time.sleep(seconds)
        return {"status": "waited", "seconds": seconds}
    if kind == "finish":
        return {"status": "finished"}
    raise ValueError("Unknown action type.")
