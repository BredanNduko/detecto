"""Integration tests for POST /detect.

These run the real route, real validation, real preprocessing, real annotation
and the real SQLite write. Only the model itself is stubbed.
"""

from __future__ import annotations

import base64
import io

from PIL import Image

from tests.conftest import make_image_bytes


def _upload(client, data, filename="frame.jpg", content_type="image/jpeg", annotate=True):
    return client.post(
        "/detect",
        files={"file": (filename, data, content_type)},
        data={"annotate": str(annotate).lower()},
    )


def test_detect_returns_expected_schema(client, jpeg_bytes):
    response = _upload(client, jpeg_bytes)
    assert response.status_code == 200

    body = response.json()
    for field in (
        "count",
        "detections",
        "average_confidence",
        "processing_time_ms",
        "total_request_ms",
        "image_width",
        "image_height",
        "image_format",
        "annotated_image",
        "timestamp",
    ):
        assert field in body, f"missing field: {field}"

    assert body["count"] == 2
    assert body["image_width"] == 640
    assert body["image_height"] == 480
    assert body["image_format"] == "JPEG"


def test_detections_have_class_confidence_and_four_point_bbox(client, jpeg_bytes):
    body = _upload(client, jpeg_bytes).json()
    for detection in body["detections"]:
        assert detection["class_name"] == "person"
        assert 0.0 <= detection["confidence"] <= 1.0
        assert len(detection["bbox"]) == 4
        x1, y1, x2, y2 = detection["bbox"]
        assert x2 > x1 and y2 > y1


def test_average_confidence_matches_manual_calculation(client, jpeg_bytes):
    body = _upload(client, jpeg_bytes).json()
    expected = sum(d["confidence"] for d in body["detections"]) / len(body["detections"])
    assert abs(body["average_confidence"] - expected) < 0.01


def test_inference_and_total_timing_are_separate_fields(client, jpeg_bytes):
    body = _upload(client, jpeg_bytes).json()
    assert body["processing_time_ms"] >= 0
    # total_request_ms covers the whole request, so it cannot be smaller.
    assert body["total_request_ms"] >= body["processing_time_ms"]


def test_annotated_image_is_valid_base64_jpeg(client, jpeg_bytes):
    body = _upload(client, jpeg_bytes).json()
    assert body["annotated_image"]
    raw = base64.b64decode(body["annotated_image"])
    # Decoding it proves it is a real image, not a truncated string.
    image = Image.open(io.BytesIO(raw))
    assert image.format == "JPEG"
    assert image.size == (640, 480)


def test_annotation_can_be_disabled(client, jpeg_bytes):
    body = _upload(client, jpeg_bytes, annotate=False).json()
    assert body["annotated_image"] is None
    assert body["count"] == 2


def test_png_upload_is_accepted_without_annotation(client, png_bytes):
    response = _upload(client, png_bytes, filename="shot.png", content_type="image/png", annotate=False)
    assert response.status_code == 200
    assert response.json()["image_format"] == "PNG"


def test_no_person_image_returns_zero_and_null_confidence(app, client, png_bytes):
    """Swap in an empty stub to exercise the zero-detection contract."""
    from app.services.detector import StubDetector

    original = app.state.service.detector
    app.state.service.detector = StubDetector([])
    try:
        body = _upload(client, png_bytes, annotate=False).json()
    finally:
        app.state.service.detector = original

    assert body["count"] == 0
    assert body["detections"] == []
    assert body["average_confidence"] is None


def test_empty_upload_is_rejected(client):
    response = _upload(client, b"")
    assert response.status_code == 400
    assert response.json()["code"] == "empty_upload"


def test_unsupported_content_type_is_rejected(client, jpeg_bytes):
    response = _upload(client, jpeg_bytes, filename="notes.txt", content_type="text/plain")
    assert response.status_code == 415


def test_file_with_image_extension_but_text_content_is_rejected(client):
    """Filename and MIME type both say JPEG; the bytes say otherwise."""
    response = _upload(client, b"not an image at all" * 10, filename="fake.jpg")
    assert response.status_code == 400
    assert response.json()["code"] in {"not_an_image", "corrupted_image"}


def test_corrupted_image_is_rejected(client, jpeg_bytes):
    response = _upload(client, jpeg_bytes[: len(jpeg_bytes) // 3])
    assert response.status_code == 400
    assert response.json()["code"] in {"corrupted_image", "not_an_image"}


def test_gif_is_rejected_as_unsupported_format(client, gif_bytes):
    response = _upload(client, gif_bytes, filename="anim.gif", content_type="image/gif")
    assert response.status_code == 415


def test_detect_returns_503_when_model_is_unavailable(client_without_detector, jpeg_bytes):
    response = _upload(client_without_detector, jpeg_bytes)
    assert response.status_code == 503
    assert "model" in response.json()["detail"].lower()


def test_detection_is_recorded_in_history(client, jpeg_bytes):
    body = _upload(client, jpeg_bytes, annotate=False).json()
    assert body["record_id"] is not None

    history = client.get("/history").json()
    assert history["total"] >= 1
    assert history["records"][0]["person_count"] == body["count"]


def test_health_reports_model_readiness(client):
    body = client.get("/health").json()
    assert body["status"] == "ok"
    assert body["model_ready"] is True
