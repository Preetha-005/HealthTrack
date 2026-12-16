from __future__ import annotations

import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator, Literal

DEFAULT_DB_PATH = Path(__file__).resolve().parent.parent / "healthtrack.db"
UTC_TIMESTAMP_FORMAT = "%Y-%m-%dT%H:%M:%S.%fZ"


def resolve_db_path(db_path: str | Path | None = None) -> Path:
    if db_path is not None:
        return Path(db_path)
    env_path = os.getenv("HEALTHTRACK_DB_PATH")
    return Path(env_path) if env_path else DEFAULT_DB_PATH


@contextmanager
def get_connection(db_path: str | Path | None = None) -> Iterator[sqlite3.Connection]:
    path = resolve_db_path(db_path)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db(db_path: str | Path | None = None) -> None:
    """Create the symptom_logs table and index if they do not exist."""
    with get_connection(db_path) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS symptom_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                patient_id TEXT NOT NULL,
                symptom_description TEXT NOT NULL,
                severity INTEGER NOT NULL CHECK (severity BETWEEN 1 AND 10),
                timestamp TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_symptom_logs_patient_time
                ON symptom_logs (patient_id, timestamp)
            """
        )


def insert_symptom_log(
    patient_id: str,
    symptom_description: str,
    severity: int,
    timestamp: datetime,
    db_path: str | Path | None = None,
) -> dict:
    """Persist a validated symptom log and return the created row."""
    normalized_ts = timestamp.astimezone(timezone.utc).strftime(UTC_TIMESTAMP_FORMAT)
    created_at = datetime.now(timezone.utc).strftime(UTC_TIMESTAMP_FORMAT)

    with get_connection(db_path) as conn:
        cursor = conn.execute(
            """
            INSERT INTO symptom_logs (patient_id, symptom_description, severity, timestamp, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (patient_id, symptom_description, severity, normalized_ts, created_at),
        )
        row = conn.execute(
            """
            SELECT id, patient_id, symptom_description, severity, timestamp, created_at
            FROM symptom_logs
            WHERE id = ?
            """,
            (cursor.lastrowid,),
        ).fetchone()

    return dict(row)


def get_symptom_logs_for_patient(
    patient_id: str,
    order: Literal["asc", "desc"] = "asc",
    db_path: str | Path | None = None,
) -> list[dict]:
    """Fetch all symptom logs for a patient sorted chronologically by timestamp."""
    direction = "DESC" if order == "desc" else "ASC"
    query = f"""
        SELECT id, patient_id, symptom_description, severity, timestamp, created_at
        FROM symptom_logs
        WHERE patient_id = ?
        ORDER BY timestamp {direction}, id {direction}
    """
    with get_connection(db_path) as conn:
        rows = conn.execute(query, (patient_id,)).fetchall()
    return [dict(row) for row in rows]


def list_patient_ids(db_path: str | Path | None = None) -> list[str]:
    """Return distinct patient IDs that have at least one logged symptom."""
    with get_connection(db_path) as conn:
        rows = conn.execute(
            "SELECT DISTINCT patient_id FROM symptom_logs ORDER BY patient_id ASC"
        ).fetchall()
    return [row["patient_id"] for row in rows]
