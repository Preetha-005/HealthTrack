"""Populate the local SQLite database with sample symptom logs for demo purposes."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from app.db import get_symptom_logs_for_patient, init_db, insert_symptom_log


def seed() -> None:
    init_db()
    now = datetime.now(timezone.utc)

    sample_logs = [
        ("P-101", "Mild tension headache after screen use", 3, now - timedelta(days=5, hours=3)),
        ("P-101", "Throbbing pain behind right eye with light sensitivity", 7, now - timedelta(days=4, hours=2)),
        ("P-101", "Migraine eased after rest and hydration", 4, now - timedelta(days=3, hours=5)),
        ("P-101", "Sharp neck stiffness upon waking", 6, now - timedelta(days=2, hours=1)),
        ("P-101", "Low-grade fatigue, no headache", 2, now - timedelta(days=1, hours=4)),
        ("P-102", "Dry cough overnight, disrupted sleep", 6, now - timedelta(days=3, hours=2)),
        ("P-102", "Shortness of breath walking uphill", 8, now - timedelta(days=2, hours=4)),
        ("P-102", "Breathing steadier, occasional cough", 4, now - timedelta(hours=12)),
    ]

    inserted = 0
    existing_by_patient = {
        pid: len(get_symptom_logs_for_patient(pid)) for pid in ("P-101", "P-102")
    }

    for patient_id, description, severity, timestamp in sample_logs:
        if existing_by_patient.get(patient_id, 0) > 0:
            continue
        insert_symptom_log(
            patient_id=patient_id,
            symptom_description=description,
            severity=severity,
            timestamp=timestamp,
        )
        inserted += 1

    print(f"Seed complete. Inserted {inserted} sample symptom logs.")


if __name__ == "__main__":
    seed()
