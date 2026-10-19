"""Pydantic request/response schemas.

One response model (``DetectionResponse``) is reused by the API route, the
evaluation script and the tests. That is deliberate: a field rename cannot
silently drift between the backend, the CSV export and the frontend contract.
"""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


class BoundingBox(BaseModel):
    """A single detection box in ORIGINAL image pixel coordinates.

    Format is ``[x1, y1, x2, y2]`` measured from the top-left corner, which is
    what the frontend canvas overlay expects.
    """

    class_name: str = Field(..., examples=["person"])
    class_id: int = Field(..., examples=[0])
    confidence: float = Field(..., ge=0.0, le=1.0, examples=[0.94])
    bbox: list[float] = Field(
        ...,
        min_length=4,
        max_length=4,
        description="[x1, y1, x2, y2] in original image pixels",
        examples=[[120.0, 80.0, 240.0, 390.0]],
    )


class DetectionRecord(BaseModel):
    """A persisted detection summary, as returned by GET /history."""

    id: int
    timestamp: datetime
    person_count: int
    average_confidence: float | None = Field(
        None,
        description="Null when no person was detected. See README: a genuine "
        "low-confidence average is never confused with 'nothing detected'.",
    )
    processing_time_ms: float = Field(..., description="Inference-only duration.")
    image_width: int | None = None
    image_height: int | None = None
    source_filename: str | None = None
    image_filename: str | None = None


class DetectionResponse(BaseModel):
    """Response body of POST /detect."""

    count: int = Field(..., ge=0, description="Number of people detected.")
    detections: list[BoundingBox] = Field(default_factory=list)
    average_confidence: float | None = Field(
        None,
        description="Mean confidence over the returned person detections. "
        "Null when count == 0.",
    )
    processing_time_ms: float = Field(
        ...,
        description="Inference time only, in milliseconds. Total HTTP request "
        "duration is logged separately and is NOT this field.",
    )
    total_request_ms: float = Field(
        ..., description="Wall-clock duration of the whole request, for diagnostics."
    )
    image_width: int
    image_height: int
    image_format: str
    annotated_image: str | None = Field(
        None, description="base64-encoded JPEG of the annotated image, when requested."
    )
    record_id: int | None = Field(None, description="Row id of the stored history record.")
    timestamp: datetime


class HistoryResponse(BaseModel):
    """Response body of GET /history."""

    total: int = Field(..., description="Number of records matching the filter, ignoring pagination.")
    limit: int
    offset: int
    records: list[DetectionRecord]


class ResetResponse(BaseModel):
    """Response body of DELETE /reset."""

    deleted: int = Field(..., description="Number of history rows removed.")


class StatsResponse(BaseModel):
    """Response body of GET /stats - aggregate figures for the dashboard."""

    total_detections: int
    total_people: int
    average_confidence: float | None
    average_processing_time_ms: float | None
    max_count: int | None
    first_timestamp: datetime | None
    last_timestamp: datetime | None


class HealthResponse(BaseModel):
    """Response body of GET /health. Exposes no paths or credentials."""

    status: str
    service: str
    version: str
    model_ready: bool
    model: dict | None = None


class ErrorResponse(BaseModel):
    """Consistent error envelope used by the exception handlers."""

    detail: str
    code: str | None = None
