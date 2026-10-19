"""SQLite connection handling and schema initialisation.

Persistence lives here and in ``repository.py`` only. Route handlers never
build SQL, and the detection service never opens a connection directly.
"""

from __future__ import annotations

import logging
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

logger = logging.getLogger("detecto.database")

SCHEMA = """
CREATE TABLE IF NOT EXISTS detections (
    id                 INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp          TEXT    NOT NULL,
    person_count       INTEGER NOT NULL,
    average_confidence REAL,
    processing_time_ms REAL    NOT NULL,
    image_width        INTEGER,
    image_height       INTEGER,
    source_filename    TEXT,
    image_filename     TEXT
);

CREATE INDEX IF NOT EXISTS idx_detections_timestamp
    ON detections (timestamp);

CREATE INDEX IF NOT EXISTS idx_detections_confidence
    ON detections (average_confidence);
"""


def init_database(db_path: Path) -> Path:
    """Create the database file, its parent directory and the schema.

    Safe to call on every startup: every statement is ``IF NOT EXISTS``.
    """
    db_path = Path(db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(db_path) as conn:
        conn.executescript(SCHEMA)
        conn.commit()
    logger.info("Database initialised at %s", db_path)
    return db_path


def connect(db_path: Path) -> sqlite3.Connection:
    """Open a connection with row access by name and FK enforcement.

    ``check_same_thread=False`` is required because FastAPI may run the
    synchronous route handlers on a different thread than the one that
    created the connection.
    """
    conn = sqlite3.connect(db_path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    # WAL improves concurrent read/write behaviour for a small service.
    conn.execute("PRAGMA journal_mode = WAL")
    return conn


@contextmanager
def transaction(db_path: Path) -> Iterator[sqlite3.Connection]:
    """Run a block inside a transaction, committing on success.

    Any exception rolls back, so a failed insert can never leave a half-written
    history row behind.
    """
    conn = connect(db_path)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
