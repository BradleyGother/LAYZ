"""Local desktop capabilities for LAZY 5.4.

Only exposes explicit, bounded actions. Never executes arbitrary shell commands.
"""
from __future__ import annotations

import base64
import io
import subprocess
from typing import Any

import pyautogui
from PIL import Image

# Keep the emergency corner fail-safe enabled.
pyautogui.FAILSAFE = True
pyautogui.PAUSE = 0.15

ALLOWED_APPS = {
    "notepad": ["notepad.exe"],
    "calculator": ["calc.exe"],
    "file explorer": ["explorer.exe"],
    "paint": ["mspaint.exe"],
}


def screen_size() -> dict[str, int]:
    width, height = pyautogui.size()
    return {"width": int(width), "height": int(height)}


def capture_screen(max_width: int = 1440) -> str:
    """Capture the primary display, downscale, and return JPEG base64."""
    image = pyautogui.screenshot().convert("RGB")
    if image.width > max_width:
        new_height = round(image.height * max_width / image.width)
        image = image.resize((max_width, new_height), Image.Resampling.LANCZOS)
    buffer = io.BytesIO()
    image.save(buffer, format="JPEG", quality=72, optimize=True)
    return base64.b64encode(buffer.getvalue()).decode("ascii")


def launch_app(name: str) -> dict[str, str]:
    key = name.strip().lower()
    command = ALLOWED_APPS.get(key)
    if not command:
        raise ValueError(
            "That application is not on LAZY's safe launch list. "
            f"Available applications: {', '.join(ALLOWED_APPS)}."
        )
    subprocess.Popen(command, shell=False)
    return {"status": "started", "application": key}


def click_screen(x: int, y: int, button: str = "left") -> dict[str, Any]:
    bounds = screen_size()
    if not (0 <= x < bounds["width"] and 0 <= y < bounds["height"]):
        raise ValueError("Click coordinates are outside the screen.")
    if button not in {"left", "right", "middle"}:
        raise ValueError("Unsupported mouse button.")
    pyautogui.click(x=x, y=y, button=button)
    return {"status": "clicked", "x": x, "y": y, "button": button}


def type_text(text: str) -> dict[str, str]:
    if not text or len(text) > 500:
        raise ValueError("Text must contain between 1 and 500 characters.")
    if not text.isascii():
        raise ValueError("For this initial release, typed text must use ASCII characters.")
    pyautogui.write(text, interval=0.01)
    return {"status": "typed", "characters": str(len(text))}


def scroll_screen(amount: int) -> dict[str, int]:
    if not -10 <= amount <= 10 or amount == 0:
        raise ValueError("Scroll amount must be between -10 and 10, excluding zero.")
    pyautogui.scroll(amount)
    return {"status": "scrolled", "amount": amount}
