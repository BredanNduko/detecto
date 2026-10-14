"""Data-access layer for detection history.

Every statement is parameterised; no value is ever interpolated into SQL text.
The repository deals in scalars and dataclasses only - it never sees an image,
which keeps the persistence layer trivially unit-testable.
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.database.connection import transaction

_COLUMNS = (
    "id, timestamp, person_count, average_confidence, processing_time_ms, "
    "image_width, image_height, source_filename, image_filename"
)


@dataclass(frozen=True)
class HistoryRecord:
    """One persisted detection summary."""

    id: int
    timestamp: datetime
    person_count: int
    average_confidence: float | None
    processing_time_ms: float
    image_width: int | None
    image_height: int | None
    source_filename: str | None
    image_filename: str | None

    @classmethod
    def from_row(cls, row: sqlite3.Row) -> "HistoryRecord":
        raw_ts = row["timestamp"]
        try:
            parsed = datetime.fromisoformat(raw_ts)
        except (TypeError, ValueError):
            parsed = datetime.now(timezone.utc)
        return cls(
            id=row["id"],
            timestamp=parsed,
            person_count=row["person_count"],
            average_confidence=row["average_confidence"],
            processing_time_ms=row["processing_time_ms"],
            image_width=row["image_width"],
            image_height=row["image_height"],
            source_filename=row["source_filename"],
            image_filename=row["image_filename"],
        )


class DetectionRepository:
    """CRUD for the ``detections`` table."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = Path(db_path)

    # -- writes ---------------------------------------------------------
    def insert(
        self,
        *,
        person_count: int,
        average_confidence: float | None,
        processing_time_ms: float,
        image_width: int | None = None,
        image_height: int | None = None,
        source_filename: str | None = None,
        image_filename: str | None = None,
        timestamp: datetime | None = None,
    ) -> int:
        """Insert one detection record and return its new row id."""
        ts = (timestamp or datetime.now(timezone.utc)).isoformat()
        with transaction(self.db_path) as conn:
            cursor = conn.execute(
                """
                INSERT INTO detections (
                    timestamp, person_count, average_confidence, processing_time_ms,
                    image_width, image_height, source_filename, image_filename
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    ts,
                    int(person_count),
                    average_confidence,
                    float(processing_time_ms),
                    image_width,
                    image_height,
                    source_filename,
                    image_filename,
                ),
            )
            return int(cursor.lastrowid)

    def delete_all(self) -> int:
        """Delete every history row. Returns the number removed.

        Scoped strictly to the ``detections`` table: model weights, the
        database file itself, configuration and any other table are untouched.
        """
        with transaction(self.db_path) as conn:
            cursor = conn.execute("DELETE FROM detections")
            deleted = cursor.rowcount or 0
            # Keep ids dense after a reset, but only for this table. A failure
            # here (e.g. sqlite_sequence absent) must not fail the reset.
            try:
                conn.execute("DELETE FROM sqlite_sequence WHERE name = 'detections'")
            except sqlite3.Error:
                pass
            return int(deleted)

    # -- reads ----------------------------------------------------------
    def list_records(
        self,
        *,
        start: datetime | None = None,
        end: datetime | None = None,
        min_confidence: float | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[int, list[HistoryRecord]]:
        """Return ``(total_matching, page_of_records)`` ordered newest first."""
        clauses: list[str] = []
        params: list[Any] = []

        if start is not None:
            clauses.append("timestamp >= ?")
            params.append(start.isoformat())
        if end is not None:
            clauses.append("timestamp <= ?")
            params.append(end.isoformat())
        if min_confidence is not None:
            # NULL (nothing detected) can never satisfy a confidence filter.
            clauses.append("average_confidence IS NOT NULL AND average_confidence >= ?")
            params.append(float(min_confidence))

        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""

        with transaction(self.db_path) as conn:
            total = int(
                conn.execute(f"SELECT COUNT(*) AS n FROM detections {where}", params).fetchone()["n"]
            )
            rows = conn.execute(
                f"SELECT {_COLUMNS} FROM detections {where} "
                "ORDER BY timestamp DESC, id DESC LIMIT ? OFFSET ?",
                [*params, int(limit), int(offset)],
            ).fetchall()

        return total, [HistoryRecord.from_row(r) for r in rows]

    def get(self, record_id: int) -> HistoryRecord | None:
        """Fetch one record by id, or None."""
        with transaction(self.db_path) as conn:
            row = conn.execute(
                f"SELECT {_COLUMNS} FROM detections WHERE id = ?", (int(record_id),)
            ).fetchone()
        return HistoryRecord.from_row(row) if row else None

    def stats(
        self,
        *,
        start: datetime | None = None,
        end: datetime | None = None,
        min_confidence: float | None = None,
    ) -> dict[str, Any]:
        """Aggregate figures used by the history dashboard."""
        clauses: list[str] = []
        params: list[Any] = []
        if start is not None:
            clauses.append("timestamp >= ?")
            params.append(start.isoformat())
        if end is not None:
            clauses.append("timestamp <= ?")
            params.append(end.isoformat())
        if min_confidence is not None:
            clauses.append("average_confidence IS NOT NULL AND average_confidence >= ?")
            params.append(float(min_confidence))
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""

        with transaction(self.db_path) as conn:
            row = conn.execute(
                f"""
                SELECT COUNT(*)                   AS total_detections,
                       COALESCE(SUM(person_count), 0) AS total_people,
                       AVG(average_confidence)    AS average_confidence,
                       AVG(processing_time_ms)    AS average_processing_time_ms,
                       MAX(person_count)          AS max_count,
                       MIN(timestamp)             AS first_timestamp,
                       MAX(timestamp)             AS last_timestamp
                FROM detections {where}
                """,
                params,
            ).fetchone()

        def _dt(value: Any) -> datetime | None:
            if not value:
                return None
            try:
                return datetime.fromisoformat(value)
            except (TypeError, ValueError):
                return None

        return {
            "total_detections": int(row["total_detections"] or 0),
            "total_people": int(row["total_people"] or 0),
            "average_confidence": row["average_confidence"],
            "average_processing_time_ms": row["average_processing_time_ms"],
            "max_count": row["max_count"],
            "first_timestamp": _dt(row["first_timestamp"]),
            "last_timestamp": _dt(row["last_timestamp"]),
        }
