from __future__ import annotations

"""Tests for HealthTrack API endpoints and validation."""

import re
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.db import get_connection, init_db
from app.main import STATIC_DIR, create_app


@pytest.fixture()
def client(tmp_path: Path) -> TestClient:
    """Create a test client with a temporary database.

    Args:
        tmp_path: Temporary directory provided by pytest.

    Returns:
        A test client connected to the test application.
    """
    db_file = tmp_path / "test_healthtrack.db"
    test_app = create_app(db_path=db_file)
    with TestClient(test_app) as test_client:
        yield test_client


def test_health_and_frontend_served(client: TestClient) -> None:
    """Check that the health API and home page are served.

    Args:
        client: Test client for the application.

    Returns:
        None.
    """
    health_res = client.get("/api/health")
    assert health_res.status_code == 200
    assert health_res.json() == {"status": "ok"}

    index_res = client.get("/")
    assert index_res.status_code == 200
    assert "HealthTrack" in index_res.text


def test_create_symptom_log_and_default_timestamp(client: TestClient) -> None:
    """Check symptom creation and the default timestamp.

    Args:
        client: Test client for the application.

    Returns:
        None.
    """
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
    """Check that invalid symptom severity values are rejected.

    Args:
        client: Test client for the application.
        bad_severity: Invalid severity value to submit.

    Returns:
        None.
    """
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
    """Check that empty symptom descriptions are rejected.

    Args:
        client: Test client for the application.
        bad_description: Empty or whitespace-only description to submit.

    Returns:
        None.
    """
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
    """Check that invalid patient IDs are rejected for symptom logs.

    Args:
        client: Test client for the application.
        bad_patient_id: Invalid patient ID to submit.

    Returns:
        None.
    """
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
    """Check that invalid timestamp formats are rejected.

    Args:
        client: Test client for the application.

    Returns:
        None.
    """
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
    """Check patient log filtering and chronological sorting.

    Args:
        client: Test client for the application.

    Returns:
        None.
    """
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
    """Check that a patient with no logs gets an empty response.

    Args:
        client: Test client for the application.

    Returns:
        None.
    """
    res = client.get("/api/patients/P-999/symptoms")
    assert res.status_code == 200
    assert res.json() == {
        "patient_id": "P-999",
        "count": 0,
        "order": "asc",
        "logs": [],
    }


def test_invalid_sort_order_returns_422(client: TestClient) -> None:
    """Check that an invalid log sort order is rejected.

    Args:
        client: Test client for the application.

    Returns:
        None.
    """
    res = client.get("/api/patients/P-101/symptoms?order=random")
    assert res.status_code == 422


def test_list_patients_returns_distinct_sorted_ids(client: TestClient) -> None:
    """Check that patient IDs are listed once and in sorted order.

    Args:
        client: Test client for the application.

    Returns:
        None.
    """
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
    """Check that a new patient is saved with no symptom logs.

    Args:
        client: Test client for the application.

    Returns:
        None.
    """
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
    """Check that duplicate patient IDs are rejected regardless of case.

    Args:
        client: Test client for the application.

    Returns:
        None.
    """
    first = client.post("/api/patients", json={"patient_id": "P-401"})
    assert first.status_code == 201

    exact_dup = client.post("/api/patients", json={"patient_id": "P-401"})
    assert exact_dup.status_code == 409
    assert "already exists" in exact_dup.json()["detail"].lower()

    case_dup = client.post("/api/patients", json={"patient_id": "p-401"})
    assert case_dup.status_code == 409


@pytest.mark.parametrize("bad_patient_id", ["", "   ", "P/401", "../admin"])
def test_register_patient_rejects_invalid_id(client: TestClient, bad_patient_id: str) -> None:
    """Check that invalid IDs are rejected when registering patients.

    Args:
        client: Test client for the application.
        bad_patient_id: Invalid patient ID to submit.

    Returns:
        None.
    """
    res = client.post("/api/patients", json={"patient_id": bad_patient_id})
    assert res.status_code == 422


def test_registered_patient_persists_across_app_restart(tmp_path: Path) -> None:
    """Check that patient data remains after restarting the application.

    Args:
        tmp_path: Temporary directory provided by pytest.

    Returns:
        None.
    """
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
    """Check that patient details can be saved and fetched.

    Args:
        client: Test client for the application.

    Returns:
        None.
    """
    create_res = client.post(
        "/api/patients",
        json={
            "patient_id": "P-601",
            "full_name": "  Jordan Lee  ",
            "age": 41,
            "gender": "  Prefer not to say ",
            "notes": "  Seasonal allergies  ",
        },
    )
    assert create_res.status_code == 201
    created = create_res.json()
    assert created["patient_id"] == "P-601"
    assert created["full_name"] == "Jordan Lee"
    assert created["age"] == 41
    assert created["gender"] == "Prefer not to say"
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
    """Check that invalid patient ages are rejected.

    Args:
        client: Test client for the application.
        bad_age: Invalid age value to submit.

    Returns:
        None.
    """
    res = client.post(
        "/api/patients",
        json={"patient_id": "P-602", "age": bad_age},
    )
    assert res.status_code == 422


def test_migrates_legacy_patients_table_without_details(tmp_path: Path) -> None:
    """Check that older patient tables gain the missing detail fields.

    Args:
        tmp_path: Temporary directory provided by pytest.

    Returns:
        None.
    """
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


def test_auto_generates_sequential_patient_ids_and_previews_next(client: TestClient) -> None:
    """Check patient ID previews and automatic ID generation.

    Args:
        client: Test client for the application.

    Returns:
        None.
    """
    preview_1 = client.get("/api/patients/next-id")
    assert preview_1.status_code == 200
    assert preview_1.json() == {"next_patient_id": "P001"}

    first = client.post("/api/patients", json={"full_name": "Alice Kim", "gender": "Female"})
    assert first.status_code == 201
    assert first.json()["patient_id"] == "P001"

    second = client.post("/api/patients", json={"full_name": "Bob Diaz", "gender": "Male"})
    assert second.status_code == 201
    assert second.json()["patient_id"] == "P002"

    # If P005 exists, the next auto-generated ID must jump to P006.
    p5 = client.post("/api/patients", json={"patient_id": "P005", "full_name": "Chris Park"})
    assert p5.status_code == 201

    preview_next = client.get("/api/patients/next-id")
    assert preview_next.status_code == 200
    assert preview_next.json() == {"next_patient_id": "P006"}

    sixth = client.post("/api/patients", json={"full_name": "Dana Fox"})
    assert sixth.status_code == 201
    assert sixth.json()["patient_id"] == "P006"


def test_auto_generation_preserves_legacy_ids_and_persists_across_restart(tmp_path: Path) -> None:
    """Check automatic IDs with legacy IDs and an application restart.

    Args:
        tmp_path: Temporary directory provided by pytest.

    Returns:
        None.
    """
    db_file = tmp_path / "sequential_restart.db"

    app_one = create_app(db_path=db_file)
    with TestClient(app_one) as client_one:
        # Existing legacy patient with symptom log
        symptom = client_one.post(
            "/api/symptoms",
            json={
                "patient_id": "P-101",
                "symptom_description": "Legacy entry",
                "severity": 4,
            },
        )
        assert symptom.status_code == 201

        created = client_one.post("/api/patients", json={"full_name": "New Patient"})
        assert created.status_code == 201
        assert created.json()["patient_id"] == "P001"

    app_two = create_app(db_path=db_file)
    with TestClient(app_two) as client_two:
        assert client_two.get("/api/patients/P-101/symptoms").json()["count"] == 1
        assert client_two.get("/api/patients/next-id").json() == {"next_patient_id": "P002"}

        next_created = client_two.post("/api/patients", json={"full_name": "Another Patient"})
        assert next_created.status_code == 201
        assert next_created.json()["patient_id"] == "P002"


def test_concurrent_patient_registrations_produce_unique_sequential_ids(tmp_path: Path) -> None:
    """Check concurrent registrations receive unique sequential IDs.

    Args:
        tmp_path: Temporary directory provided by pytest.

    Returns:
        None.
    """
    db_file = tmp_path / "concurrent.db"
    test_app = create_app(db_path=db_file)

    with TestClient(test_app) as client:
        def register_one(idx: int) -> tuple[int, str]:
            """Register a patient and return the response status and ID.

            Args:
                idx: Number used in the test patient's name.

            Returns:
                The HTTP status code and generated patient ID.
            """
            res = client.post("/api/patients", json={"full_name": f"Patient {idx}"})
            return res.status_code, res.json()["patient_id"]

        with ThreadPoolExecutor(max_workers=8) as pool:
            results = list(pool.map(register_one, range(10)))

        assert all(status_code == 201 for status_code, _ in results)
        generated_ids = sorted(pid for _, pid in results)
        assert generated_ids == [f"P{i:03d}" for i in range(1, 11)]


@pytest.mark.parametrize("bad_gender", ["Non-binary", "Other", "Unknown"])
def test_rejects_disallowed_gender_values(client: TestClient, bad_gender: str) -> None:
    """Check that unsupported gender values are rejected.

    Args:
        client: Test client for the application.
        bad_gender: Unsupported gender value to submit.

    Returns:
        None.
    """
    res = client.post("/api/patients", json={"full_name": "Alex", "gender": bad_gender})
    assert res.status_code == 422


def test_rejects_description_over_max_length_and_missing_fields(client: TestClient) -> None:
    """Check max description length and required fields on symptom creation."""
    too_long = client.post(
        "/api/symptoms",
        json={
            "patient_id": "P001",
            "symptom_description": "x" * 501,
            "severity": 5,
        },
    )
    assert too_long.status_code == 422

    missing_severity = client.post(
        "/api/symptoms",
        json={"patient_id": "P001", "symptom_description": "Headache"},
    )
    assert missing_severity.status_code == 422


def test_subsecond_and_identical_timestamp_sorting(client: TestClient) -> None:
    """Check sub-second precision and deterministic id tie-breaking on identical timestamps."""
    logs = [
        {
            "patient_id": "P001",
            "symptom_description": "Later subsecond",
            "severity": 5,
            "timestamp": "2026-12-10T10:00:00.500Z",
        },
        {
            "patient_id": "P001",
            "symptom_description": "Earlier subsecond",
            "severity": 3,
            "timestamp": "2026-12-10T10:00:00.100Z",
        },
        {
            "patient_id": "P001",
            "symptom_description": "Same time first",
            "severity": 4,
            "timestamp": "2026-12-10T12:00:00Z",
        },
        {
            "patient_id": "P001",
            "symptom_description": "Same time second",
            "severity": 6,
            "timestamp": "2026-12-10T12:00:00Z",
        },
    ]
    for item in logs:
        assert client.post("/api/symptoms", json=item).status_code == 201

    asc_logs = client.get("/api/patients/P001/symptoms?order=asc").json()["logs"]
    assert [row["symptom_description"] for row in asc_logs] == [
        "Earlier subsecond",
        "Later subsecond",
        "Same time first",
        "Same time second",
    ]

    desc_logs = client.get("/api/patients/P001/symptoms?order=desc").json()["logs"]
    assert [row["symptom_description"] for row in desc_logs] == [
        "Same time second",
        "Same time first",
        "Later subsecond",
        "Earlier subsecond",
    ]


def test_symptom_submission_resolves_canonical_patient_case(client: TestClient) -> None:
    """Check symptom logging with different casing does not duplicate patient records."""
    reg = client.post("/api/patients", json={"full_name": "Elena Vance"})
    assert reg.status_code == 201
    assert reg.json()["patient_id"] == "P001"

    log_res = client.post(
        "/api/symptoms",
        json={
            "patient_id": "p001",
            "symptom_description": "Mild fatigue",
            "severity": 3,
        },
    )
    assert log_res.status_code == 201
    assert log_res.json()["patient_id"] == "P001"
    assert client.get("/api/patients").json() == {"patients": ["P001"]}


def test_get_patient_symptoms_rejects_invalid_patient_id(client: TestClient) -> None:
    """Check invalid path patient IDs return 422."""
    res = client.get("/api/patients/%20%20/symptoms")
    assert res.status_code == 422


def test_sqlite_check_constraint_enforces_severity_bounds(tmp_path: Path) -> None:
    """Verify the SQLite CHECK constraint enforces severity 1-10 even directly."""
    db_file = tmp_path / "constraint_check.db"
    init_db(db_file)

    with pytest.raises(sqlite3.IntegrityError):
        with get_connection(db_file) as conn:
            conn.execute(
                """
                INSERT INTO symptom_logs (patient_id, symptom_description, severity, timestamp, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                ("P001", "Invalid severity", 11, "2026-12-10T10:00:00.000000Z", "2026-12-10T10:00:00.000000Z"),
            )


def test_security_headers_and_static_assets_served(client: TestClient) -> None:
    """Check security headers and static JS/CSS delivery."""
    health_res = client.get("/api/health")
    assert health_res.headers.get("x-content-type-options") == "nosniff"
    assert health_res.headers.get("x-frame-options") == "DENY"
    assert health_res.headers.get("referrer-policy") == "strict-origin-when-cross-origin"

    js_res = client.get("/static/app.js")
    css_res = client.get("/static/styles.css")
    assert js_res.status_code == 200
    assert css_res.status_code == 200
    assert "#03396C" in css_res.text


def test_frontend_dom_ids_match_html() -> None:
    """Verify every DOM ID referenced by static/app.js exists in static/index.html."""
    html_text = (STATIC_DIR / "index.html").read_text(encoding="utf-8")
    js_text = (STATIC_DIR / "app.js").read_text(encoding="utf-8")

    referenced_ids = set(re.findall(r'getElementById\("([^"]+)"\)', js_text))
    html_ids = set(re.findall(r'id="([^"]+)"', html_text))

    missing = referenced_ids - html_ids
    assert not missing, f"Missing DOM IDs in index.html: {sorted(missing)}"
