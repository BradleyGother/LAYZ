import pytest

from desktop_agent import ALLOWED_APPS, launch_app, screen_size


def test_app_allowlist_is_limited():
    assert set(ALLOWED_APPS) == {"notepad", "calculator", "file explorer", "paint"}


def test_unknown_app_is_rejected():
    with pytest.raises(ValueError):
        launch_app("powershell")


def test_screen_size_has_positive_dimensions():
    size = screen_size()
    assert size["width"] > 0
    assert size["height"] > 0
