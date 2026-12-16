# HealthTrack — Patient Symptom Tracker

HealthTrack is a lightweight web application that lets patients log symptoms with a 1–10 severity rating over time and review their chronological history and severity trends in a clean interface designed for sharing with healthcare providers.

## Features

- **Patient Registry & Symptom Data Model**: Persists unique `patient_id` records and profile details (`full_name`, `age`, `gender`, `notes`) in a `patients` table alongside `symptom_logs` (`patient_id`, `symptom_description`, `severity` 1–10, `timestamp`, and `created_at`) in SQLite with a composite `(patient_id, timestamp)` index.
- **Validated Submission & Patient APIs**: `POST /api/patients` registers unique patient IDs and optional profile details (preventing duplicates with `409 Conflict`), and `POST /api/symptoms` validates non-empty descriptions, integer severity (`1–10`), and normalizes timestamps to UTC ISO-8601.
- **Sorted Patient History API**: `GET /api/patients/{patient_id}/symptoms` returns all logs for a patient sorted chronologically (`?order=asc` or `?order=desc`).
- **Patient-Facing Web UI**: Clickable patient code badges, patient selection dropdown, inline **Add Patient** form (with profile details) synchronized with the symptom form, patient details bar, summary stats, sortable history table, empty states, and an interactive severity-over-time SVG line chart with hover tooltips.
- **Frontend Error Handling**: Handles client-side validation errors, HTTP 4xx/5xx API validation errors, request timeouts, and unreachable-server states with clear user feedback and retry controls.

## Project Structure

```text
.
├── app/
│   ├── __init__.py
│   ├── db.py          # SQLite connection, schema initialization, and queries
│   ├── main.py        # FastAPI app factory, API routes, and static serving
│   └── schemas.py     # Pydantic input validation and response models
├── static/
│   ├── app.js         # Form submission, error handling, table & SVG line chart
│   ├── index.html     # Semantic UI layout
│   └── styles.css     # Clean clinical styling
├── tests/
│   └── test_api.py    # Automated API and validation tests (pytest)
├── requirements.txt
├── seed.py            # Optional script to populate sample patient data
└── README.md
```

## Setup & Running Locally

### 1. Create a virtual environment and install dependencies

**Windows (PowerShell):**
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

**macOS / Linux:**
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 2. (Optional) Seed sample symptom history

To populate sample entries for patients `P-101` and `P-102` across several days:
```bash
python seed.py
```

### 3. Start the application

```bash
uvicorn app.main:app --reload
```

Open [http://127.0.0.1:8000](http://127.0.0.1:8000) in your browser. Interactive API docs are also available at [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs).

## Running Tests

```bash
pytest -v
```

Tests run against an isolated temporary SQLite database (`tmp_path`) via `create_app(db_path=...)`, so they never modify local development data.

## API Reference

### `POST /api/symptoms`
Create a new symptom log entry.

**Request body:**
```json
{
  "patient_id": "P-101",
  "symptom_description": "Throbbing headache behind right eye",
  "severity": 7,
  "timestamp": "2026-12-16T09:30:00Z"
}
```
- `timestamp` is optional; if omitted, the server records the current UTC time.
- Returns `201 Created` with the saved record, or `422 Unprocessable Entity` if validation fails.

### `GET /api/patients/{patient_id}/symptoms?order=asc`
Retrieve all symptom logs for a patient sorted by `timestamp` (`asc` by default, or `desc`).

### `GET /api/patients`
List all registered patient IDs sorted alphabetically.

### `GET /api/patients/details`
List all registered patients including profile details (`full_name`, `age`, `gender`, `notes`, `created_at`).

### `GET /api/patients/{patient_id}`
Fetch profile details for a specific patient (`404` if not found).

### `POST /api/patients`
Register a new unique patient ID with optional profile details (`full_name`, `age`, `gender`, `notes`).

**Request body:**
```json
{
  "patient_id": "P-104",
  "full_name": "Jordan Lee",
  "age": 36,
  "gender": "Non-binary",
  "notes": "Baseline allergy tracking"
}
```
- Returns `201 Created` with the created patient record.
- Returns `422 Unprocessable Entity` if empty or invalid format, or `409 Conflict` if the patient ID already exists (case-insensitive).

### `GET /api/health`
Simple health check endpoint returning `{"status": "ok"}`.

## Key Decisions & Trade-offs

- **FastAPI + SQLite**: Chosen for strong request validation via Pydantic, clear automatic schema docs, and zero-setup local persistence. SQLite is ideal for single-node local evaluation; moving to PostgreSQL later would only require swapping the connection/query helpers in `app/db.py`.
- **UTC ISO-8601 Timestamp Normalization**: All incoming timestamps (with or without timezone offsets) are converted to fixed-width UTC ISO-8601 strings (`%Y-%m-%dT%H:%M:%S.%fZ`) before storage. This ensures SQLite `ORDER BY timestamp` produces exact chronological sorting even when entries arrive out of order or from different timezones.
- **Defense-in-Depth Validation**: Severity bounds (`1–10`) and non-empty strings are validated in the browser for quick feedback, enforced strictly in Pydantic (`SymptomCreate` also rejects booleans/floats for severity), and backed by a SQLite `CHECK (severity BETWEEN 1 AND 10)` constraint.
- **Dependency-Free Frontend & SVG Chart**: Built with vanilla HTML/CSS/JS and a lightweight inline SVG line chart instead of a frontend framework or external CDN chart library. This keeps setup single-command, avoids Node build steps, works completely offline, and prevents XSS by rendering user text exclusively via `textContent`.
- **App Factory (`create_app`)**: Accepting an optional `db_path` makes integration testing clean and deterministic without monkeypatching globals.

## AI Usage

- **Tools used**: Antigravity (Gemini) coding assistant.
- **What it touched**: Assisted with scaffolding the FastAPI endpoints, Pydantic validation rules, SQLite helper functions, vanilla JS frontend (including the SVG severity trend chart), `pytest` suite, `seed.py`, and initial README draft.
- **What I verified and adjusted**:
  - Reviewed validation edge cases to ensure whitespace-only inputs, non-integer/boolean severities (since `isinstance(True, int)` is `True` in Python), and malformed patient IDs are rejected with `422`.
  - Verified chronological sorting when timestamps arrive out of order or with timezone offsets by normalizing to fixed-width UTC ISO-8601 strings.
  - Verified frontend error handling (empty inputs, API validation messages, server unavailable/timeout states) and XSS safety (`textContent` rather than `innerHTML` for user-entered descriptions).
  - Ran `pytest -v` and manually verified the live server and UI end-to-end.
