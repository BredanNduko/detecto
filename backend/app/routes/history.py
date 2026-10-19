"""History endpoints: GET /history, GET /stats, DELETE /reset."""

from __future__ import annotations

import logging
from datetime import datetime

from fastapi import APIRouter, Header, HTTPException, Query, Request

from app.schemas.detection import (
    DetectionRecord,
    HistoryResponse,
    ResetResponse,
    StatsResponse,
)

logger = logging.getLogger("detecto.routes.history")

router = APIRouter()


@router.get("/history", response_model=HistoryResponse)
def get_history(
    request: Request,
    start_date: datetime | None = Query(None, description="ISO-8601 lower bound (inclusive)"),
    end_date: datetime | None = Query(None, description="ISO-8601 upper bound (inclusive)"),
    min_confidence: float | None = Query(
        None, ge=0.0, le=1.0, description="Only records at or above this average confidence"
    ),
    limit: int = Query(50, ge=1, description="Page size"),
    offset: int = Query(0, ge=0, description="Number of records to skip"),
) -> HistoryResponse:
    """Return stored detection records, newest first, with optional filters."""
    settings = request.app.state.settings
    repository = request.app.state.repository

    if start_date and end_date and start_date > end_date:
        raise HTTPException(status_code=400, detail="start_date must be before end_date.")

    capped_limit = min(limit, settings.max_history_limit)

    total, records = repository.list_records(
        start=start_date,
        end=end_date,
        min_confidence=min_confidence,
        limit=capped_limit,
        offset=offset,
    )

    return HistoryResponse(
        total=total,
        limit=capped_limit,
        offset=offset,
        records=[
            DetectionRecord(
                id=r.id,
                timestamp=r.timestamp,
                person_count=r.person_count,
                average_confidence=r.average_confidence,
                processing_time_ms=r.processing_time_ms,
                image_width=r.image_width,
                image_height=r.image_height,
                source_filename=r.source_filename,
                image_filename=r.image_filename,
            )
            for r in records
        ],
    )


@router.get("/stats", response_model=StatsResponse)
def get_stats(
    request: Request,
    start_date: datetime | None = Query(None),
    end_date: datetime | None = Query(None),
    min_confidence: float | None = Query(None, ge=0.0, le=1.0),
) -> StatsResponse:
    """Aggregate statistics for the history dashboard, honouring the same filters."""
    repository = request.app.state.repository
    return StatsResponse(**repository.stats(start=start_date, end=end_date, min_confidence=min_confidence))


@router.delete("/reset", response_model=ResetResponse)
def reset_history(
    request: Request,
    x_reset_token: str | None = Header(
        None, description="Must match RESET_TOKEN when that variable is configured"
    ),
) -> ResetResponse:
    """Delete all stored detection history.

    This is destructive, so it is protected:
      * If RESET_TOKEN is not configured the endpoint refuses to run (503)
        rather than silently allowing an anonymous wipe.
      * If it is configured, the X-Reset-Token header must match.

    Only rows in the ``detections`` table are removed. Model weights, the
    configuration and the database file itself are untouched.
    """
    settings = request.app.state.settings
    repository = request.app.state.repository

    if not settings.reset_token:
        raise HTTPException(
            status_code=503,
            detail=(
                "History reset is disabled because RESET_TOKEN is not configured. "
                "Set RESET_TOKEN in backend/.env to enable this endpoint."
            ),
        )

    if not x_reset_token or x_reset_token != settings.reset_token:
        raise HTTPException(status_code=401, detail="Invalid or missing X-Reset-Token header.")

    deleted = repository.delete_all()
    logger.warning("History reset: %s record(s) deleted.", deleted)
    return ResetResponse(deleted=deleted)
