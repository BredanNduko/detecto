"""Validation tests: every rejection path must be reachable and explicit."""

from __future__ import annotations

import pytest

from app.utils.image_validation import ImageValidationError, validate_image_bytes
from tests.conftest import make_image_bytes


def test_valid_jpeg_is_accepted(jpeg_bytes):
    result = validate_image_bytes(jpeg_bytes)
    assert result.format == "JPEG"
    assert (result.width, result.height) == (640, 480)
    assert result.size_bytes == len(jpeg_bytes)


def test_valid_png_is_accepted(png_bytes):
    result = validate_image_bytes(png_bytes)
    assert result.format == "PNG"
    assert (result.width, result.height) == (320, 240)


def test_empty_upload_is_rejected():
    with pytest.raises(ImageValidationError) as exc:
        validate_image_bytes(b"")
    assert exc.value.code == "empty_upload"
    assert exc.value.status == 400


def test_non_image_content_is_rejected():
    """A text file renamed to .jpg must not pass validation."""
    with pytest.raises(ImageValidationError) as exc:
        validate_image_bytes(b"this is definitely not an image, just plain text")
    assert exc.value.code == "not_an_image"


def test_truncated_image_is_rejected(jpeg_bytes):
    """A JPEG cut in half must be caught, not silently half-decoded."""
    truncated = jpeg_bytes[: len(jpeg_bytes) // 2]
    with pytest.raises(ImageValidationError) as exc:
        validate_image_bytes(truncated)
    assert exc.value.code in {"corrupted_image", "not_an_image"}


def test_unsupported_format_is_rejected(gif_bytes):
    with pytest.raises(ImageValidationError) as exc:
        validate_image_bytes(gif_bytes)
    assert exc.value.code == "unsupported_format"
    assert exc.value.status == 415


def test_oversized_dimensions_are_rejected(monkeypatch):
    """Dimensions above MAX_IMAGE_DIMENSION must be refused with 413."""
    from app.config import get_settings

    settings = get_settings()
    monkeypatch.setattr(settings, "max_image_dimension", 100)
    with pytest.raises(ImageValidationError) as exc:
        validate_image_bytes(make_image_bytes(200, 200))
    assert exc.value.code == "dimensions_too_large"
    assert exc.value.status == 413


def test_oversized_payload_is_rejected(monkeypatch):
    """Payload size is checked before any decoding work happens."""
    from app.config import get_settings

    settings = get_settings()
    monkeypatch.setattr(settings, "max_upload_bytes", 100)
    with pytest.raises(ImageValidationError) as exc:
        validate_image_bytes(make_image_bytes(64, 64))
    assert exc.value.code == "file_too_large"
    assert exc.value.status == 413
