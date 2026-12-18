from __future__ import annotations

import os
import re
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator, Literal

DEFAULT_DB_PATH = Path(__file__).resolve().parent.parent / "healthtrack.db"
UTC_TIMESTAMP_FORMAT = "%Y-%m-%dT%H:%M:%S.%fZ"
SEQUENTIAL_PATIENT_ID_RE = re.compile(r"^P(\d+)$", re.IGNORECASE)
PATIENT_COLUMNS = "patient_id, full_name, age, gender, notes, created_at"


def _fetch_patient_row(conn: sqlite3.Connection, patient_id: str) -> sqlite3.Row | None:
    """Return the patient row for an exact patient ID, or None."""
    return conn.execute(
        f"SELECT {PATIENT_COLUMNS} FROM patients WHERE patient_id = ?",
        (patient_id,),
    ).fetchone()


class DuplicatePatientError(ValueError):
    """Raised when attempting to register a patient ID that already exists."""


def resolve_db_path(db_path: str | Path | None = None) -> Path:
    """Choose the database path from an argument, environment, or default.

    Args:
        db_path: Optional database file path.

    Returns:
        The database file path to use.
    """
    if db_path is not None:
        return Path(db_path)
    env_path = os.getenv("HEALTHTRACK_DB_PATH")
    return Path(env_path) if env_path else DEFAULT_DB_PATH


@contextmanager
def get_connection(db_path: str | Path | None = None) -> Iterator[sqlite3.Connection]:
    """Open a database connection and manage its transaction.

    Args:
        db_path: Optional database file path.

    Returns:
        An iterator yielding the open SQLite connection.
    """
    path = resolve_db_path(db_path)
    conn = sqlite3.connect(path, timeout=10.0)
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
    """Create or update the patient and symptom tables and indexes.

    Args:
        db_path: Optional database file path.

    Returns:
        None.
    """
    with get_connection(db_path) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS patients (
                patient_id TEXT PRIMARY KEY,
                full_name TEXT NOT NULL DEFAULT '',
                age INTEGER,
                gender TEXT NOT NULL DEFAULT '',
                notes TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL
            )
            """
        )
        # Migrate older databases that only stored patient_id and created_at.
        existing_cols = {
            row["name"]
            for row in conn.execute("PRAGMA table_info(patients)").fetchall()
        }
        migrations = {
            "full_name": "TEXT NOT NULL DEFAULT ''",
            "age": "INTEGER",
            "gender": "TEXT NOT NULL DEFAULT ''",
            "notes": "TEXT NOT NULL DEFAULT ''",
        }
        for col_name, col_def in migrations.items():
            if col_name not in existing_cols:
                conn.execute(f"ALTER TABLE patients ADD COLUMN {col_name} {col_def}")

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
        # Keep existing symptom-log-only databases in sync with the patients table.
        conn.execute(
            """
            INSERT OR IGNORE INTO patients (patient_id, created_at)
            SELECT patient_id, MIN(created_at)
            FROM symptom_logs
            GROUP BY patient_id
            """
        )


def _compute_next_patient_id(conn: sqlite3.Connection) -> str:
    """Find the next sequential patient ID using an open connection.

    Args:
        conn: An open SQLite connection.

    Returns:
        The next patient ID, such as P001.
    """
    rows = conn.execute("SELECT patient_id FROM patients").fetchall()
    max_num = 0
    for row in rows:
        match = SEQUENTIAL_PATIENT_ID_RE.match(row["patient_id"])
        if match:
            max_num = max(max_num, int(match.group(1)))
    return f"P{max_num + 1:03d}"


def get_next_patient_id(db_path: str | Path | None = None) -> str:
    """Preview the next sequential patient ID without reserving it.

    Args:
        db_path: Optional database file path.

    Returns:
        The next patient ID, such as P001.
    """
    with get_connection(db_path) as conn:
        return _compute_next_patient_id(conn)


def create_patient(
    patient_id: str | None = None,
    full_name: str = "",
    age: int | None = None,
    gender: str = "",
    notes: str = "",
    db_path: str | Path | None = None,
) -> dict:
    """Register a unique patient and generate an ID if needed.

    Args:
        patient_id: Optional ID to assign to the patient.
        full_name: Patient's full name.
        age: Patient's age in years.
        gender: Patient's gender.
        notes: Notes about the patient.
        db_path: Optional database file path.

    Returns:
        The created patient record.
    """
    created_at = datetime.now(timezone.utc).strftime(UTC_TIMESTAMP_FORMAT)
    path = resolve_db_path(db_path)
    conn = sqlite3.connect(path, timeout=10.0, isolation_level=None)
    conn.row_factory = sqlite3.Row

    try:
        conn.execute("BEGIN IMMEDIATE")
        resolved_id = patient_id if patient_id is not None else _compute_next_patient_id(conn)

        existing = conn.execute(
            "SELECT patient_id FROM patients WHERE LOWER(patient_id) = LOWER(?)",
            (resolved_id,),
        ).fetchone()
        if existing is not None:
            raise DuplicatePatientError(f"Patient ID '{resolved_id}' already exists.")

        conn.execute(
            """
            INSERT INTO patients (patient_id, full_name, age, gender, notes, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (resolved_id, full_name, age, gender, notes, created_at),
        )
        row = _fetch_patient_row(conn, resolved_id)
        conn.execute("COMMIT")
        return dict(row)
    except Exception:
        if conn.in_transaction:
            conn.execute("ROLLBACK")
        raise
    finally:
        conn.close()


def upsert_patient_details(
    patient_id: str,
    full_name: str = "",
    age: int | None = None,
    gender: str = "",
    notes: str = "",
    db_path: str | Path | None = None,
) -> dict:
    """Create a patient or fill missing details on an existing record.

    Args:
        patient_id: ID of the patient to create or update.
        full_name: Patient's full name.
        age: Patient's age in years.
        gender: Patient's gender.
        notes: Notes about the patient.
        db_path: Optional database file path.

    Returns:
        The patient's record.
    """
    created_at = datetime.now(timezone.utc).strftime(UTC_TIMESTAMP_FORMAT)
    with get_connection(db_path) as conn:
        existing = conn.execute(
            "SELECT patient_id, full_name FROM patients WHERE patient_id = ?",
            (patient_id,),
        ).fetchone()
        if existing is None:
            conn.execute(
                """
                INSERT INTO patients (patient_id, full_name, age, gender, notes, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (patient_id, full_name, age, gender, notes, created_at),
            )
        elif not existing["full_name"]:
            conn.execute(
                """
                UPDATE patients
                SET full_name = ?, age = ?, gender = ?, notes = ?
                WHERE patient_id = ?
                """,
                (full_name, age, gender, notes, patient_id),
            )
        row = _fetch_patient_row(conn, patient_id)
    return dict(row)


def get_patient(patient_id: str, db_path: str | Path | None = None) -> dict | None:
    """Fetch one patient's details by ID.

    Args:
        patient_id: ID of the patient to find.
        db_path: Optional database file path.

    Returns:
        The patient record, or None if no patient matches.
    """
    with get_connection(db_path) as conn:
        row = _fetch_patient_row(conn, patient_id)
    return dict(row) if row is not None else None


def list_patients_with_details(db_path: str | Path | None = None) -> list[dict]:
    """List patient records sorted by ID.

    Args:
        db_path: Optional database file path.

    Returns:
        Patient records sorted by patient ID.
    """
    with get_connection(db_path) as conn:
        rows = conn.execute(
            f"SELECT {PATIENT_COLUMNS} FROM patients ORDER BY patient_id ASC"
        ).fetchall()
    return [dict(row) for row in rows]


def insert_symptom_log(
    patient_id: str,
    symptom_description: str,
    severity: int,
    timestamp: datetime,
    db_path: str | Path | None = None,
) -> dict:
    """Save a symptom log and return the created record.

    Args:
        patient_id: ID of the patient with the symptom.
        symptom_description: Description of the symptom.
        severity: Severity score from 1 to 10.
        timestamp: Time when the symptom occurred.
        db_path: Optional database file path.

    Returns:
        The saved symptom log record.
    """
    normalized_ts = timestamp.astimezone(timezone.utc).strftime(UTC_TIMESTAMP_FORMAT)
    created_at = datetime.now(timezone.utc).strftime(UTC_TIMESTAMP_FORMAT)

    with get_connection(db_path) as conn:
        existing_patient = conn.execute(
            "SELECT patient_id FROM patients WHERE LOWER(patient_id) = LOWER(?)",
            (patient_id,),
        ).fetchone()
        canonical_patient_id = (
            existing_patient["patient_id"] if existing_patient is not None else patient_id
        )
        if existing_patient is None:
            conn.execute(
                "INSERT OR IGNORE INTO patients (patient_id, created_at) VALUES (?, ?)",
                (canonical_patient_id, created_at),
            )
        cursor = conn.execute(
            """
            INSERT INTO symptom_logs (patient_id, symptom_description, severity, timestamp, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (canonical_patient_id, symptom_description, severity, normalized_ts, created_at),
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
    """Fetch a patient's symptom logs in timestamp order.

    Args:
        patient_id: ID of the patient to search for.
        order: Sort direction, either asc or desc.
        db_path: Optional database file path.

    Returns:
        The patient's symptom log records.
    """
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
    """List all registered patient IDs in alphabetical order.

    Args:
        db_path: Optional database file path.

    Returns:
        The registered patient IDs.
    """
    with get_connection(db_path) as conn:
        rows = conn.execute(
            "SELECT patient_id FROM patients ORDER BY patient_id ASC"
        ).fetchall()
    return [row["patient_id"] for row in rows]
