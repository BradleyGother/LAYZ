"""Opt-in real Ollama integration tests for the isolated Windows candidate runner."""
import base64
import io
import os

import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw

pytestmark = pytest.mark.skipif(
    os.getenv("LAZY_LIVE_OLLAMA") != "1",
    reason="Set LAZY_LIVE_OLLAMA=1 only in the isolated Ollama integration job.",
)

import app as lazy_app


def test_real_qwen_text_model_through_lazy_chat_api():
    with TestClient(lazy_app.app) as client:
        response = client.post(
            "/api/chat",
            json={"message": "Reply with a short greeting."},
        )

    assert response.status_code == 200, response.text
    answer = response.json()["response"]
    assert isinstance(answer, str)
    assert answer.strip()


def test_real_qwen_vision_model_through_lazy_screen_api(monkeypatch):
    image = Image.new("RGB", (256, 256), "white")
    draw = ImageDraw.Draw(image)
    draw.rectangle((48, 48, 208, 208), fill="red")
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    encoded_image = base64.b64encode(buffer.getvalue()).decode("ascii")

    monkeypatch.setattr(lazy_app, "capture_screen", lambda: encoded_image)

    with TestClient(lazy_app.app) as client:
        response = client.post(
            "/api/desktop/ask-screen",
            json={"question": "What is the main color of the large square?"},
        )

    assert response.status_code == 200, response.text
    answer = response.json()["response"]
    assert isinstance(answer, str)
    assert answer.strip()
    assert "red" in answer.lower(), f"Vision model did not identify the red square: {answer}"
