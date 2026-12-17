"""Populate the local SQLite database with sample patients and symptom logs."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from app.db import (
    get_symptom_logs_for_patient,
    init_db,
    insert_symptom_log,
    upsert_patient_details,
)


def seed() -> None:
    """Add sample patients and symptom logs to the local database.

    Returns:
        None.
    """
    init_db()
    now = datetime.now(timezone.utc)

    sample_patients = [
        (
            "P001",
            "Elena Vance",
            34,
            "Female",
            "History of tension headaches and episodic migraines.",
        ),
        (
            "P002",
            "Marcus Reid",
            52,
            "Male",
            "Monitoring seasonal cough and mild shortness of breath.",
        ),
        (
            "P003",
            "Priya Nair",
            28,
            "Female",
            "New intake patient — baseline symptom monitoring.",
        ),
    ]

    for patient_id, full_name, age, gender, notes in sample_patients:
        upsert_patient_details(
            patient_id=patient_id,
            full_name=full_name,
            age=age,
            gender=gender,
            notes=notes,
        )

    sample_logs = [
        ("P001", "Mild tension headache after screen use", 3, now - timedelta(days=5, hours=3)),
        ("P001", "Throbbing pain behind right eye with light sensitivity", 7, now - timedelta(days=4, hours=2)),
        ("P001", "Migraine eased after rest and hydration", 4, now - timedelta(days=3, hours=5)),
        ("P001", "Sharp neck stiffness upon waking", 6, now - timedelta(days=2, hours=1)),
        ("P001", "Low-grade fatigue, no headache", 2, now - timedelta(days=1, hours=4)),
        ("P002", "Dry cough overnight, disrupted sleep", 6, now - timedelta(days=3, hours=2)),
        ("P002", "Shortness of breath walking uphill", 8, now - timedelta(days=2, hours=4)),
        ("P002", "Breathing steadier, occasional cough", 4, now - timedelta(hours=12)),
    ]

    inserted = 0
    existing_by_patient = {
        pid: len(get_symptom_logs_for_patient(pid)) for pid in ("P001", "P002")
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

    print(
        f"Seed complete. Ensured {len(sample_patients)} patient profiles and inserted {inserted} sample symptom logs."
    )


if __name__ == "__main__":
    seed()
