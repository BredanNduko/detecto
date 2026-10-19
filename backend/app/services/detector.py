"""Person detector: the only module that talks to the model.

Design rules enforced here:
  * The model object is created once (``PersonDetector.load``) and reused.
    Nothing in this module is called per-request construction.
  * Inference timing is measured around the model call alone, so
    ``processing_time_ms`` reported by the API excludes decoding and HTTP.
  * Only the configured person class survives filtering.
  * Ultralytics is imported lazily, so the rest of the app (and the unit
    tests) can run without torch installed.
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from typing import Any

import numpy as np

from app.config import get_settings
from app.utils.preprocessing import clamp_box

logger = logging.getLogger("detecto.detector")


class ModelLoadError(RuntimeError):
    """Raised when weights or the inference runtime cannot be initialised."""


@dataclass
class Detection:
    """One person detection in original-image pixel coordinates."""

    class_name: str
    class_id: int
    confidence: float
    bbox: list[float] = field(default_factory=list)


@dataclass
class InferenceResult:
    """Everything the caller needs, with timings kept separate."""

    detections: list[Detection]
    inference_ms: float
    image_width: int
    image_height: int

    @property
    def count(self) -> int:
        return len(self.detections)

    @property
    def average_confidence(self) -> float | None:
        """Mean confidence per detection, or None when nothing was detected.

        Per-detection (not per-image) averaging is used consistently across the
        API, the tests and the evaluation script.
        """
        if not self.detections:
            return None
        return float(np.mean([d.confidence for d in self.detections]))


class PersonDetector:
    """Thin, explicit wrapper around a pretrained YOLO detector."""

    def __init__(
        self,
        model: Any,
        *,
        confidence_threshold: float,
        person_class_id: int,
        device: str | None,
        names: dict[int, str] | None = None,
        image_size: int = 640,
    ) -> None:
        self._model = model
        self.confidence_threshold = confidence_threshold
        self.person_class_id = person_class_id
        self.device = device
        self._names = names or {}
        self.image_size = image_size
        self.loaded_wall_ms: float = 0.0

    # -- construction ---------------------------------------------------
    @classmethod
    def load(
        cls,
        *,
        model_path: str,
        device: str | None = None,
        confidence_threshold: float | None = None,
        person_class_id: int | None = None,
        image_size: int | None = None,
    ) -> "PersonDetector":
        """Load pretrained weights. Called once, from the app lifespan."""
        settings = get_settings()
        threshold = (
            settings.confidence_threshold if confidence_threshold is None else confidence_threshold
        )
        class_id = settings.person_class_id if person_class_id is None else person_class_id
        size = settings.inference_image_size if image_size is None else image_size

        try:
            from ultralytics import YOLO
        except ImportError as exc:  # pragma: no cover - depends on environment
            raise ModelLoadError(
                "Ultralytics is not installed. Install the backend dependencies:\n"
                "  pip install torch torchvision --index-url https://download.pytorch.org/whl/cpu\n"
                "  pip install -r requirements.txt"
            ) from exc

        started = time.perf_counter()
        try:
            model = YOLO(model_path)
        except Exception as exc:  # noqa: BLE001 - ultralytics raises broadly
            raise ModelLoadError(
                f"Could not load model weights '{model_path}': {exc}\n"
                "Check MODEL_PATH in backend/.env. Ultralytics downloads well-known "
                "weights (e.g. yolov8n.pt) automatically on first use if the machine "
                "has internet access; offline machines should run "
                "'python scripts/download_model.py' first."
            ) from exc

        # Fail fast if the configured class index is not the person class.
        names = {int(k): str(v) for k, v in (getattr(model, "names", {}) or {}).items()}
        if names and class_id not in names:
            raise ModelLoadError(
                f"PERSON_CLASS_ID={class_id} is not present in this model. "
                f"Available classes include: {sorted(names.values())[:10]}"
            )
        if names and names.get(class_id, "").lower() != "person":
            logger.warning(
                "PERSON_CLASS_ID=%s maps to class '%s', not 'person'. "
                "Detections will be labelled with that class name.",
                class_id,
                names.get(class_id),
            )

        detector = cls(
            model,
            confidence_threshold=threshold,
            person_class_id=class_id,
            device=device,
            names=names,
            image_size=size,
        )
        detector.loaded_wall_ms = (time.perf_counter() - started) * 1000.0
        return detector

    # -- introspection --------------------------------------------------
    def describe(self) -> dict[str, Any]:
        """Non-sensitive, human-readable summary for /health."""
        return {
            "model": str(getattr(self._model, "ckpt_path", "unknown")).split("/")[-1],
            "class_name": self._names.get(self.person_class_id, "person"),
            "device": self.device or "auto",
            "confidence_threshold": self.confidence_threshold,
            "image_size": self.image_size,
        }

    # -- inference ------------------------------------------------------
    def predict(self, image_rgb: np.ndarray, *, scale: float = 1.0) -> InferenceResult:
        """Detect people in an RGB uint8 array.

        ``scale`` is the downscale factor already applied to the array relative
        to the original image, so boxes can be mapped back by dividing by it.
        """
        if image_rgb is None or image_rgb.size == 0:
            raise ValueError("Cannot run inference on an empty image array.")

        height, width = image_rgb.shape[:2]

        predict_kwargs: dict[str, Any] = {
            "source": image_rgb,
            "conf": self.confidence_threshold,
            "classes": [self.person_class_id],  # class filtering happens in the model
            "imgsz": self.image_size,
            "verbose": False,
        }
        if self.device:
            predict_kwargs["device"] = self.device

        started = time.perf_counter()
        try:
            results = self._model.predict(**predict_kwargs)
        except Exception as exc:  # noqa: BLE001
            raise RuntimeError(f"Model inference failed: {exc}") from exc
        inference_ms = (time.perf_counter() - started) * 1000.0

        original_width = int(round(width / scale)) if scale > 0 else width
        original_height = int(round(height / scale)) if scale > 0 else height

        detections: list[Detection] = []
        for result in results or []:
            boxes = getattr(result, "boxes", None)
            if boxes is None:
                continue
            for box in boxes:
                class_id = int(box.cls[0]) if box.cls is not None else self.person_class_id
                # Defensive: models may ignore the classes filter in odd builds.
                if class_id != self.person_class_id:
                    continue
                confidence = float(box.conf[0]) if box.conf is not None else 0.0
                if confidence < self.confidence_threshold:
                    continue
                x1, y1, x2, y2 = (float(v) for v in box.xyxy[0].tolist())
                inv = 1.0 / scale if scale > 0 else 1.0
                bbox = clamp_box(
                    (x1 * inv, y1 * inv, x2 * inv, y2 * inv),
                    original_width,
                    original_height,
                )
                detections.append(
                    Detection(
                        class_name=self._names.get(class_id, "person"),
                        class_id=class_id,
                        confidence=confidence,
                        bbox=bbox,
                    )
                )

        # Highest confidence first: deterministic output for tests and a sane
        # ordering for the UI table.
        detections.sort(key=lambda d: d.confidence, reverse=True)

        return InferenceResult(
            detections=detections,
            inference_ms=inference_ms,
            image_width=original_width,
            image_height=original_height,
        )


class StubDetector:
    """Deterministic stand-in used by unit tests and ``MODEL_ENABLED=false``.

    It returns a fixed set of detections so the whole HTTP + persistence stack
    can be exercised without downloading weights or paying for inference.
    """

    def __init__(
        self,
        detections: list[Detection] | None = None,
        *,
        confidence_threshold: float = 0.5,
        person_class_id: int = 0,
    ) -> None:
        self._detections = detections if detections is not None else []
        self.confidence_threshold = confidence_threshold
        self.person_class_id = person_class_id
        self.device = None
        self.image_size = 640

    def describe(self) -> dict[str, Any]:
        return {
            "model": "stub",
            "class_name": "person",
            "device": "none",
            "confidence_threshold": self.confidence_threshold,
            "image_size": self.image_size,
        }

    def predict(self, image_rgb: np.ndarray, *, scale: float = 1.0) -> InferenceResult:
        height, width = image_rgb.shape[:2]
        return InferenceResult(
            detections=[d for d in self._detections if d.confidence >= self.confidence_threshold],
            inference_ms=1.0,
            image_width=int(round(width / scale)) if scale > 0 else width,
            image_height=int(round(height / scale)) if scale > 0 else height,
        )
