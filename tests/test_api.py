from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import create_app


@pytest.fixture()
def client(tmp_path: Path) -> TestClient:
    db_file = tmp_path / "test_healthtrack.db"
    test_app = create_app(db_path=db_file)
    with TestClient(test_app) as test_client:
        yield test_client


def test_health_and_frontend_served(client: TestClient) -> None:
    health_res = client.get("/api/health")
    assert health_res.status_code == 200
    assert health_res.json() == {"status": "ok"}

    index_res = client.get("/")
    assert index_res.status_code == 200
    assert "HealthTrack" in index_res.text


def test_create_symptom_log_and_default_timestamp(client: TestClient) -> None:
    response = client.post(
        "/api/symptoms",
        json={
            "patient_id": "  P-101  ",
            "symptom_description": "  Mild morning headache  ",
            "severity": 4,
        },
    )
    assert response.status_code == 201
    body = response.json()
    assert body["id"] == 1
    assert body["patient_id"] == "P-101"
    assert body["symptom_description"] == "Mild morning headache"
    assert body["severity"] == 4

    parsed_ts = datetime.fromisoformat(body["timestamp"].replace("Z", "+00:00"))
    assert parsed_ts.tzinfo == timezone.utc


@pytest.mark.parametrize("bad_severity", [0, -2, 11, 100, 5.5, True, False, "high", None])
def test_rejects_invalid_severity(client: TestClient, bad_severity: object) -> None:
    response = client.post(
        "/api/symptoms",
        json={
            "patient_id": "P-101",
            "symptom_description": "Dizziness",
            "severity": bad_severity,
        },
    )
    assert response.status_code == 422


@pytest.mark.parametrize("bad_description", ["", "   ", "\n\t  "])
def test_rejects_empty_symptom_description(client: TestClient, bad_description: str) -> None:
    response = client.post(
        "/api/symptoms",
        json={
            "patient_id": "P-101",
            "symptom_description": bad_description,
            "severity": 5,
        },
    )
    assert response.status_code == 422


@pytest.mark.parametrize("bad_patient_id", ["", "   ", "P/101", "../admin"])
def test_rejects_invalid_patient_id(client: TestClient, bad_patient_id: str) -> None:
    response = client.post(
        "/api/symptoms",
        json={
            "patient_id": bad_patient_id,
            "symptom_description": "Nausea",
            "severity": 3,
        },
    )
    assert response.status_code == 422


def test_rejects_invalid_timestamp_format(client: TestClient) -> None:
    response = client.post(
        "/api/symptoms",
        json={
            "patient_id": "P-101",
            "symptom_description": "Fatigue",
            "severity": 6,
            "timestamp": "not-a-timestamp",
        },
    )
    assert response.status_code == 422


def test_retrieves_patient_logs_sorted_by_timestamp_and_isolated(client: TestClient) -> None:
    entries = [
        {
            "patient_id": "P-101",
            "symptom_description": "Afternoon migraine",
            "severity": 8,
            "timestamp": "2026-12-10T15:30:00Z",
        },
        {
            "patient_id": "P-202",
            "symptom_description": "Other patient cough",
            "severity": 3,
            "timestamp": "2026-12-09T08:00:00Z",
        },
        {
            "patient_id": "P-101",
            "symptom_description": "Early morning stiffness",
            "severity": 4,
            "timestamp": "2026-12-09T09:00:00+02:00",  # 07:00:00Z
        },
        {
            "patient_id": "P-101",
            "symptom_description": "Evening recovery",
            "severity": 2,
            "timestamp": "2026-12-11T20:00:00Z",
        },
    ]

    for item in entries:
        res = client.post("/api/symptoms", json=item)
        assert res.status_code == 201

    asc_res = client.get("/api/patients/P-101/symptoms")
    assert asc_res.status_code == 200
    asc_body = asc_res.json()
    assert asc_body["patient_id"] == "P-101"
    assert asc_body["count"] == 3
    assert asc_body["order"] == "asc"
    assert [row["symptom_description"] for row in asc_body["logs"]] == [
        "Early morning stiffness",
        "Afternoon migraine",
        "Evening recovery",
    ]
    assert asc_body["logs"][0]["timestamp"].startswith("2026-12-09T07:00:00")

    desc_res = client.get("/api/patients/P-101/symptoms?order=desc")
    assert desc_res.status_code == 200
    assert [row["symptom_description"] for row in desc_res.json()["logs"]] == [
        "Evening recovery",
        "Afternoon migraine",
        "Early morning stiffness",
    ]


def test_empty_patient_returns_zero_logs(client: TestClient) -> None:
    res = client.get("/api/patients/P-999/symptoms")
    assert res.status_code == 200
    assert res.json() == {
        "patient_id": "P-999",
        "count": 0,
        "order": "asc",
        "logs": [],
    }


def test_invalid_sort_order_returns_422(client: TestClient) -> None:
    res = client.get("/api/patients/P-101/symptoms?order=random")
    assert res.status_code == 422


def test_list_patients_returns_distinct_sorted_ids(client: TestClient) -> None:
    client.post(
        "/api/symptoms",
        json={"patient_id": "P-200", "symptom_description": "Cough", "severity": 2},
    )
    client.post(
        "/api/symptoms",
        json={"patient_id": "P-100", "symptom_description": "Fever", "severity": 7},
    )
    client.post(
        "/api/symptoms",
        json={"patient_id": "P-200", "symptom_description": "Fatigue", "severity": 4},
    )

    res = client.get("/api/patients")
    assert res.status_code == 200
    assert res.json() == {"patients": ["P-100", "P-200"]}


def test_register_patient_persists_with_empty_logs(client: TestClient) -> None:
    create_res = client.post("/api/patients", json={"patient_id": "  P-301  "})
    assert create_res.status_code == 201
    body = create_res.json()
    assert body["patient_id"] == "P-301"
    assert "created_at" in body

    list_res = client.get("/api/patients")
    assert list_res.status_code == 200
    assert list_res.json() == {"patients": ["P-301"]}

    logs_res = client.get("/api/patients/P-301/symptoms")
    assert logs_res.status_code == 200
    assert logs_res.json()["count"] == 0
    assert logs_res.json()["logs"] == []


def test_register_patient_rejects_duplicates_exact_and_case_insensitive(client: TestClient) -> None:
    first = client.post("/api/patients", json={"patient_id": "P-401"})
    assert first.status_code == 201

    exact_dup = client.post("/api/patients", json={"patient_id": "P-401"})
    assert exact_dup.status_code == 409
    assert "already exists" in exact_dup.json()["detail"].lower()

    case_dup = client.post("/api/patients", json={"patient_id": "p-401"})
    assert case_dup.status_code == 409


@pytest.mark.parametrize("bad_patient_id", ["", "   ", "P/401", "../admin"])
def test_register_patient_rejects_invalid_id(client: TestClient, bad_patient_id: str) -> None:
    res = client.post("/api/patients", json={"patient_id": bad_patient_id})
    assert res.status_code == 422


def test_registered_patient_persists_across_app_restart(tmp_path: Path) -> None:
    db_file = tmp_path / "restart_check.db"

    app_one = create_app(db_path=db_file)
    with TestClient(app_one) as client_one:
        res = client_one.post("/api/patients", json={"patient_id": "P-500"})
        assert res.status_code == 201

    app_two = create_app(db_path=db_file)
    with TestClient(app_two) as client_two:
        list_res = client_two.get("/api/patients")
        assert list_res.status_code == 200
        assert "P-500" in list_res.json()["patients"]

        # Logging a symptom for the registered patient also works seamlessly.
        symptom_res = client_two.post(
            "/api/symptoms",
            json={
                "patient_id": "P-500",
                "symptom_description": "Mild sore throat",
                "severity": 3,
            },
        )
        assert symptom_res.status_code == 201
        assert client_two.get("/api/patients/P-500/symptoms").json()["count"] == 1


def test_register_and_fetch_patient_details(client: TestClient) -> None:
    create_res = client.post(
        "/api/patients",
        json={
            "patient_id": "P-601",
            "full_name": "  Jordan Lee  ",
            "age": 41,
            "gender": "  Non-binary ",
            "notes": "  Seasonal allergies  ",
        },
    )
    assert create_res.status_code == 201
    created = create_res.json()
    assert created["patient_id"] == "P-601"
    assert created["full_name"] == "Jordan Lee"
    assert created["age"] == 41
    assert created["gender"] == "Non-binary"
    assert created["notes"] == "Seasonal allergies"

    details_res = client.get("/api/patients/details")
    assert details_res.status_code == 200
    assert details_res.json()["patients"][0]["full_name"] == "Jordan Lee"

    single_res = client.get("/api/patients/P-601")
    assert single_res.status_code == 200
    assert single_res.json()["notes"] == "Seasonal allergies"

    missing_res = client.get("/api/patients/P-999")
    assert missing_res.status_code == 404


@pytest.mark.parametrize("bad_age", [-1, 131, True, "thirty"])
def test_register_patient_rejects_invalid_age(client: TestClient, bad_age: object) -> None:
    res = client.post(
        "/api/patients",
        json={"patient_id": "P-602", "age": bad_age},
    )
    assert res.status_code == 422


def test_migrates_legacy_patients_table_without_details(tmp_path: Path) -> None:
    db_file = tmp_path / "legacy.db"
    conn = sqlite3.connect(db_file)
    conn.execute(
        "CREATE TABLE patients (patient_id TEXT PRIMARY KEY, created_at TEXT NOT NULL)"
    )
    conn.execute(
        "INSERT INTO patients (patient_id, created_at) VALUES (?, ?)",
        ("P-OLD", "2026-12-01T00:00:00.000000Z"),
    )
    conn.commit()
    conn.close()

    migrated_app = create_app(db_path=db_file)
    with TestClient(migrated_app) as test_client:
        res = test_client.get("/api/patients/details")
        assert res.status_code == 200
        assert len(res.json()["patients"]) == 1
        assert res.json()["patients"][0]["patient_id"] == "P-OLD"
        assert res.json()["patients"][0]["full_name"] == ""
