"""Shared test fixtures.

Environment variables are set BEFORE ``app.main`` is imported, because
``config.get_settings`` is cached at first use. The application is therefore
imported lazily inside the fixtures, never at module import time.
"""

from __future__ import annotations

import io
import os
import tempfile
from pathlib import Path

import pytest
from PIL import Image

# --- Test environment, set before any app import -------------------------
_TMP_ROOT = Path(tempfile.mkdtemp(prefix="detecto-tests-"))

os.environ["MODEL_ENABLED"] = "false"          # never import torch in unit tests
os.environ["DATABASE_PATH"] = str(_TMP_ROOT / "tests.db")
os.environ["RESET_TOKEN"] = "test-token"
os.environ["CONFIDENCE_THRESHOLD"] = "0.5"
os.environ["RETURN_ANNOTATED_IMAGE"] = "true"
os.environ["MAX_UPLOAD_BYTES"] = "8388608"
os.environ["MAX_IMAGE_DIMENSION"] = "4096"
os.environ["INFERENCE_MAX_DIMENSION"] = "1280"
os.environ["PERSON_CLASS_ID"] = "0"


@pytest.fixture(scope="session")
def tmp_root() -> Path:
    return _TMP_ROOT


@pytest.fixture(scope="session")
def app():
    """The FastAPI application, imported after the environment is configured."""
    from app.main import app as fastapi_app

    return fastapi_app


@pytest.fixture(scope="session")
def stub_detections():
    """Two deterministic detections used by the API tests."""
    from app.services.detector import Detection

    return [
        Detection(class_name="person", class_id=0, confidence=0.94, bbox=[120.0, 80.0, 240.0, 390.0]),
        Detection(class_name="person", class_id=0, confidence=0.87, bbox=[300.0, 95.0, 410.0, 370.0]),
    ]


@pytest.fixture
def client(app, stub_detections):
    """TestClient with a stub detector installed and an empty history table."""
    from fastapi.testclient import TestClient

    from app.services.detector import StubDetector

    with TestClient(app) as test_client:
        # The lifespan built the app with MODEL_ENABLED=false, so attach a stub
        # detector here. This exercises the real route, service, validation and
        # database code paths without downloading weights or running inference.
        stub = StubDetector(stub_detections)
        app.state.detector = stub
        app.state.service.detector = stub
        app.state.repository.delete_all()
        yield test_client
        app.state.repository.delete_all()


@pytest.fixture
def client_without_detector(app):
    """TestClient with no detector at all, to assert the 503 path."""
    from fastapi.testclient import TestClient

    with TestClient(app) as test_client:
        app.state.detector = None
        app.state.service.detector = None
        yield test_client


@pytest.fixture
def repository(app):
    """The application's repository, pointing at the test database."""
    return app.state.repository


# --- Image helpers -------------------------------------------------------

def make_image_bytes(width=640, height=480, fmt="JPEG", color=(90, 120, 200)) -> bytes:
    """Create a real, decodable image in memory."""
    image = Image.new("RGB", (width, height), color)
    buffer = io.BytesIO()
    image.save(buffer, format=fmt)
    return buffer.getvalue()


@pytest.fixture
def jpeg_bytes() -> bytes:
    return make_image_bytes(640, 480, "JPEG")


@pytest.fixture
def png_bytes() -> bytes:
    return make_image_bytes(320, 240, "PNG")


@pytest.fixture
def gif_bytes() -> bytes:
    """A valid image in an unsupported format."""
    return make_image_bytes(64, 64, "GIF")
