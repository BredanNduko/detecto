"""Upload validation.

The important rule here: a filename and a MIME type are both attacker-supplied
strings. The only trustworthy statement about an upload is "Pillow decoded it
as a real JPEG/PNG of these dimensions". So we always decode before accepting.
"""

from __future__ import annotations

import io
from dataclasses import dataclass

from PIL import Image, UnidentifiedImageError

from app.config import get_settings


class ImageValidationError(ValueError):
    """Raised when an upload is not an acceptable image.

    Carries an HTTP-ish ``status`` and a stable ``code`` so the route can turn
    it into a useful response instead of a generic 500.
    """

    def __init__(self, message: str, *, code: str, status: int = 400) -> None:
        super().__init__(message)
        self.code = code
        self.status = status


@dataclass(frozen=True)
class ValidatedImage:
    """Result of a successful validation."""

    image: Image.Image
    format: str
    width: int
    height: int
    size_bytes: int


# Pillow refuses huge files as a decompression-bomb guard. Keep it generous but
# finite; our own limits are stricter anyway.
Image.MAX_IMAGE_PIXELS = 200_000_000


def validate_image_bytes(data: bytes) -> ValidatedImage:
    """Decode ``data`` and enforce every upload rule.

    Raises:
        ImageValidationError: empty payload, oversized payload, undecodable
            content, a format other than JPEG/PNG, or excessive dimensions.
    """
    settings = get_settings()

    if not data:
        raise ImageValidationError("Uploaded file is empty.", code="empty_upload")

    if len(data) > settings.max_upload_bytes:
        raise ImageValidationError(
            f"File is too large ({len(data)} bytes). "
            f"Maximum allowed is {settings.max_upload_bytes} bytes.",
            code="file_too_large",
            status=413,
        )

    # verify() catches truncated files, but it consumes the image object, so we
    # use a throwaway handle for the check and a fresh one for the real load.
    try:
        with Image.open(io.BytesIO(data)) as probe:
            probe.verify()
    except UnidentifiedImageError as exc:
        raise ImageValidationError(
            "File is not a decodable image. Expected a JPEG or PNG.",
            code="not_an_image",
        ) from exc
    except Exception as exc:  # noqa: BLE001 - Pillow raises many concrete types
        raise ImageValidationError(
            f"Image is corrupted or truncated: {exc}", code="corrupted_image"
        ) from exc

    # A JPEG can survive verify() and still fail a full decode (e.g. truncated
    # scan data). Decoding here means the detector only ever sees valid pixels.
    try:
        image = Image.open(io.BytesIO(data))
        image.load()
    except UnidentifiedImageError as exc:
        raise ImageValidationError("File is not a decodable image.", code="not_an_image") from exc
    except Exception as exc:  # noqa: BLE001
        raise ImageValidationError(
            f"Image could not be fully decoded: {exc}", code="corrupted_image"
        ) from exc

    image_format = (image.format or "").upper()
    if image_format not in settings.allowed_image_formats:
        raise ImageValidationError(
            f"Unsupported image format '{image_format or 'unknown'}'. "
            f"Allowed formats: {', '.join(settings.allowed_image_formats)}.",
            code="unsupported_format",
            status=415,
        )

    width, height = image.size
    if width <= 0 or height <= 0:
        raise ImageValidationError("Image has invalid dimensions.", code="invalid_dimensions")

    if max(width, height) > settings.max_image_dimension:
        raise ImageValidationError(
            f"Image is too large ({width}x{height}). "
            f"Maximum side is {settings.max_image_dimension}px.",
            code="dimensions_too_large",
            status=413,
        )

    return ValidatedImage(
        image=image,
        format=image_format,
        width=width,
        height=height,
        size_bytes=len(data),
    )
