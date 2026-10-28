"""POST /detect - run person detection on an uploaded image."""

from __future__ import annotations

import logging

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile

from app.schemas.detection import DetectionResponse

logger = logging.getLogger("detecto.routes.detect")

router = APIRouter()

# Accepted MIME types are checked only as a fast pre-filter; the authoritative
# check is a real decode in utils/image_validation.py.
QUICK_MIME_ALLOWLIST = {"image/jpeg", "image/jpg", "image/png", "application/octet-stream"}


@router.post("/detect", response_model=DetectionResponse)
async def detect(
    request: Request,
    file: UploadFile = File(..., description="JPEG or PNG image to analyse"),
    annotate: bool = Form(True, description="Return a base64 annotated image"),
    confidence_threshold: float | None = Form(
        None,
        description=(
            "Optional per-request confidence floor. Values outside 0.0–1.0 are "
            "clamped by the service, so a misconfigured slider never raises. "
            "Overrides CONFIDENCE_THRESHOLD for this call only."
        ),
    ),
) -> DetectionResponse:
    """Detect people in an uploaded image.

    Returns the person count, per-detection bounding boxes and confidences,
    the average confidence, inference time, original image dimensions and
    optionally an annotated image. The summary is stored in history.
    """
    service = getattr(request.app.state, "service", None)
    if service is None or service.detector is None:
        raise HTTPException(
            status_code=503,
            detail=(
                "Detection model is not available. Check the server logs, verify "
                "MODEL_PATH in backend/.env, or set MODEL_ENABLED=false to run the "
                "API without detection."
            ),
        )

    if file.content_type and file.content_type not in QUICK_MIME_ALLOWLIST:
        raise HTTPException(
            status_code=415,
            detail=(
                f"Unsupported content type '{file.content_type}'. "
                "Upload a JPEG or PNG image."
            ),
        )

    data = await file.read()
    # Validation, inference and persistence all happen inside the service, in a
    # defined order. The route stays a thin adapter over HTTP concerns.
    result = service.detect(
        data,
        source_filename=file.filename,
        annotate=annotate,
        confidence_threshold=confidence_threshold,
    )
    logger.info(
        "Detected %s person(s) in %s (%.2f ms)",
        result.response.count,
        file.filename,
        result.response.processing_time_ms,
    )
    return result.response
