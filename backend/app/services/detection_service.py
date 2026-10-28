"""Orchestration layer.

``DetectionService`` is the single place that knows the full pipeline order:

    validate -> preprocess -> infer -> summarise -> annotate -> persist

Routes call this and nothing else. Keeping the order in one function is what
makes the behaviour testable: the tests can substitute a stub detector and a
temporary database and exercise exactly what the API does.
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Protocol

from app.config import Settings, get_settings
from app.database.repository import DetectionRepository, HistoryRecord
from app.schemas.detection import BoundingBox, DetectionResponse
from app.services.detector import Detection, InferenceResult, PersonDetector, StubDetector
from app.utils.image_validation import ImageValidationError, validate_image_bytes
from app.utils.preprocessing import annotate_image, prepare_for_inference

logger = logging.getLogger("detecto.service")


def _normalise_threshold(value: float | None) -> float | None:
    """Return a clamped threshold, or None when the caller did not specify one.

    Clamping keeps the filter honest even if a client sends 1.5 or -0.2: the
    service never raises on an out-of-range slider value, it just snaps it.
    """
    if value is None:
        return None
    return min(1.0, max(0.0, float(value)))


class DetectorLike(Protocol):
    """Structural type covering PersonDetector and StubDetector."""

    confidence_threshold: float
    person_class_id: int

    def describe(self) -> dict: ...
    def predict(self, image_rgb, *, scale: float = 1.0) -> InferenceResult: ...


@dataclass
class ServiceResult:
    """Internal result: the API response plus what was stored."""

    response: DetectionResponse
    record: HistoryRecord | None


class DetectionService:
    def __init__(
        self,
        detector: DetectorLike | None,
        repository: DetectionRepository,
        settings: Settings | None = None,
    ) -> None:
        self.detector = detector
        self.repository = repository
        self.settings = settings or get_settings()

    # -- main entry point ----------------------------------------------
    def detect(
        self,
        data: bytes,
        *,
        source_filename: str | None = None,
        annotate: bool | None = None,
        persist: bool = True,
        confidence_threshold: float | None = None,
    ) -> ServiceResult:
        """Run the whole pipeline for one uploaded image.

        ``confidence_threshold`` is an optional per-request override. When set
        it is clamped to [0.0, 1.0] and applied *after* inference, so the shared
        detector is never mutated: two concurrent requests can each filter the
        same model output at different floors without racing.

        Raises:
            ImageValidationError: the payload is not a usable image.
            RuntimeError: the detector is unavailable or inference failed.
        """
        request_started = time.perf_counter()

        if self.detector is None:
            raise RuntimeError(
                "Detector is not loaded. Set MODEL_ENABLED=true and check the startup logs."
            )

        # 1. Validate by decoding, never by trusting filename or MIME type.
        validated = validate_image_bytes(data)

        # 2. Prepare a model-ready array and remember the downscale factor.
        prepared = prepare_for_inference(validated.image, self.settings.inference_max_dimension)

        # 3. Infer. inference_ms covers the model call only.
        result: InferenceResult = self.detector.predict(prepared.array, scale=prepared.scale)

        # 3b. Optional per-request confidence filter. Applied after inference so
        # the detector instance stays immutable and thread-safe across requests.
        threshold = _normalise_threshold(confidence_threshold)
        if threshold is not None and result.detections:
            result = InferenceResult(
                detections=[d for d in result.detections if d.confidence >= threshold],
                inference_ms=result.inference_ms,
                image_width=result.image_width,
                image_height=result.image_height,
            )

        # 4. Summarise.
        average_confidence = result.average_confidence
        timestamp = datetime.now(timezone.utc)

        wants_annotation = (
            self.settings.return_annotated_image if annotate is None else bool(annotate)
        )
        annotated_b64: str | None = None
        if wants_annotation:
            try:
                annotated_b64 = annotate_image(
                    validated.image,
                    [(d.bbox, d.confidence) for d in result.detections],
                )
            except Exception as exc:  # noqa: BLE001 - annotation must never break detection
                logger.warning("Annotation failed, returning result without image: %s", exc)

        total_request_ms = (time.perf_counter() - request_started) * 1000.0

        # 5. Persist the summary (never the image bytes).
        record: HistoryRecord | None = None
        if persist:
            record_id = self.repository.insert(
                person_count=result.count,
                average_confidence=average_confidence,
                processing_time_ms=result.inference_ms,
                image_width=result.image_width,
                image_height=result.image_height,
                source_filename=source_filename,
                timestamp=timestamp,
            )
            record = self.repository.get(record_id)

        response = DetectionResponse(
            count=result.count,
            detections=[
                BoundingBox(
                    class_name=d.class_name,
                    class_id=d.class_id,
                    confidence=round(d.confidence, 4),
                    bbox=d.bbox,
                )
                for d in result.detections
            ],
            average_confidence=(
                round(average_confidence, 4) if average_confidence is not None else None
            ),
            processing_time_ms=round(result.inference_ms, 2),
            total_request_ms=round(total_request_ms, 2),
            image_width=result.image_width,
            image_height=result.image_height,
            image_format=validated.format,
            annotated_image=annotated_b64,
            record_id=record.id if record else None,
            timestamp=timestamp,
        )
        return ServiceResult(response=response, record=record)

    # -- helpers used by the API layer ---------------------------------
    def detector_status(self) -> dict | None:
        return self.detector.describe() if self.detector else None


def build_detector(settings: Settings) -> DetectorLike | None:
    """Create the detector for application startup.

    Returns None when ``MODEL_ENABLED=false`` so the API can still serve
    /history and /health (and tests can run without torch).
    """
    if not settings.model_enabled:
        logger.warning("MODEL_ENABLED=false: starting without a detector.")
        return None
    # Imported here so importing this module never requires ultralytics.
    return PersonDetector.load(
        model_path=settings.model_path,
        device=settings.model_device,
    )


def build_repository(settings: Settings) -> DetectionRepository:
    """Convenience factory, mostly for scripts and tests."""
    return DetectionRepository(Path(settings.database_path))


__all__ = [
    "Detection",
    "DetectionService",
    "DetectorLike",
    "ImageValidationError",
    "PersonDetector",
    "ServiceResult",
    "StubDetector",
    "build_detector",
    "build_repository",
]
