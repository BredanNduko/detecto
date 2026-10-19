"""Application configuration.

All configurable values come from environment variables (see ``.env.example``).
The settings object is built once and cached, so importing this module is cheap
and there is exactly one source of truth for thresholds and limits.

Architectural note: configuration is deliberately separate from inference and
persistence. ``services/`` and ``database/`` read from this module but never
read ``os.environ`` directly.
"""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BACKEND_DIR / ".env")


def _env_bool(name: str, default: bool) -> bool:
    """Parse a boolean env var, treating an empty string as "not set"."""
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _resolve(path_str: str) -> Path:
    """Resolve a possibly-relative path against the backend directory."""
    candidate = Path(path_str)
    return candidate if candidate.is_absolute() else (BACKEND_DIR / candidate).resolve()


class Settings:
    """Typed view over the environment."""

    def __init__(self) -> None:
        # --- Application -------------------------------------------------
        self.app_name: str = os.getenv("APP_NAME", "Detecto API")
        self.version: str = "1.0.0"
        self.api_host: str = os.getenv("API_HOST", "127.0.0.1")
        self.api_port: int = int(os.getenv("API_PORT", "8000"))

        # --- Detection ---------------------------------------------------
        # MODEL_ENABLED=false lets the API start (and tests run) without
        # ever importing torch / downloading weights.
        self.model_enabled: bool = _env_bool("MODEL_ENABLED", True)
        self.model_path: str = os.getenv("MODEL_PATH", "yolov8n.pt")
        device = os.getenv("MODEL_DEVICE", "").strip()
        self.model_device: str | None = device or None
        self.confidence_threshold: float = float(os.getenv("CONFIDENCE_THRESHOLD", "0.5"))
        # COCO class index 0 is "person" in the YOLOv8 detection models.
        self.person_class_id: int = int(os.getenv("PERSON_CLASS_ID", "0"))
        # Longest side of the array handed to the model. Images larger than
        # this are downscaled for speed; boxes are mapped back to the original
        # dimensions before they are returned.
        self.inference_max_dimension: int = int(os.getenv("INFERENCE_MAX_DIMENSION", "1280"))
        # Letterbox size handed to the model (Ultralytics `imgsz`). 640 is YOLO's
        # own default and the fastest setting; 1280 markedly improves recall on
        # distant / heavily occluded people in crowds, at roughly 2-4x the
        # inference cost. The README reports measured numbers for both.
        self.inference_image_size: int = int(os.getenv("INFERENCE_IMAGE_SIZE", "640"))

        # --- Upload limits ----------------------------------------------
        self.max_upload_bytes: int = int(os.getenv("MAX_UPLOAD_BYTES", str(8 * 1024 * 1024)))
        self.max_image_dimension: int = int(os.getenv("MAX_IMAGE_DIMENSION", "4096"))
        self.return_annotated_image: bool = _env_bool("RETURN_ANNOTATED_IMAGE", True)

        # --- Storage -----------------------------------------------------
        self.database_path: Path = _resolve(os.getenv("DATABASE_PATH", "data/detecto.db"))
        self.max_history_limit: int = int(os.getenv("MAX_HISTORY_LIMIT", "500"))

        # --- Security ----------------------------------------------------
        # DELETE /reset is destructive and refuses to run unless a token is
        # configured and supplied in the X-Reset-Token header.
        self.reset_token: str = os.getenv("RESET_TOKEN", "").strip()

        raw_origins = os.getenv(
            "CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173"
        )
        self.cors_origins: list[str] = [o.strip() for o in raw_origins.split(",") if o.strip()]

    @property
    def allowed_image_formats(self) -> tuple[str, ...]:
        """Image formats accepted by /detect."""
        return ("JPEG", "PNG")

    def describe(self) -> dict[str, object]:
        """Non-sensitive summary of the runtime configuration."""
        return {
            "model_path": Path(self.model_path).name,
            "device": self.model_device or "auto",
            "confidence_threshold": self.confidence_threshold,
            "person_class_id": self.person_class_id,
            "inference_image_size": self.inference_image_size,
            "max_upload_bytes": self.max_upload_bytes,
            "return_annotated_image": self.return_annotated_image,
        }


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return the process-wide settings singleton."""
    return Settings()


def reset_settings_cache() -> None:
    """Drop the cached settings. Used by tests that patch the environment."""
    get_settings.cache_clear()
