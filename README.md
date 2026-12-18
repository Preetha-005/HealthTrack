# HealthTrack — Patient Symptom Tracker

HealthTrack is a lightweight web application that lets patients log symptoms with a 1–10 severity rating over time and review their chronological history and severity trends in a clean interface designed for sharing with healthcare providers.

## Features

- **Patient Registry & Symptom Data Model**: Persists unique `patient_id` records (auto-generated sequentially as `P001`, `P002`, `P003`, ...) and profile details (`full_name`, `age`, `gender`, `notes`) in a `patients` table alongside `symptom_logs` (`patient_id`, `symptom_description`, `severity` 1–10, `timestamp`, and `created_at`) in SQLite with a composite `(patient_id, timestamp)` index.
- **Validated Submission & Patient APIs**: `POST /api/patients` atomically generates unique sequential IDs inside a `BEGIN IMMEDIATE` transaction (or validates explicit IDs and prevents duplicates with `409 Conflict`), and `POST /api/symptoms` validates non-empty descriptions, integer severity (`1–10`), and normalizes timestamps to UTC ISO-8601.
- **Sorted Patient History API**: `GET /api/patients/{patient_id}/symptoms` returns all logs for a patient sorted chronologically (`?order=asc` or `?order=desc`).
- **Patient-Facing Web UI**: Navy blue (`#03396C`) & white clinical interface with clickable patient code badges, an Active Patient dropdown, a read-only auto-ID **Add Patient** dialog, a searchable patient selector in the symptom form (restricted to registered patients), patient details bar, summary stats, sortable history table, empty states, and an interactive severity-over-time SVG line chart with hover tooltips.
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

To populate sample entries for patients `P001`, `P002`, and `P003` across several days:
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

### `GET /api/patients/next-id`
Preview the next sequentially generated patient ID (`{"next_patient_id": "P004"}`).

### `GET /api/patients/{patient_id}`
Fetch profile details for a specific patient (`404` if not found).

### `POST /api/patients`
Register a new patient with optional profile details (`full_name`, `age`, `gender` — `Male`, `Female`, or `Prefer not to say` — and `notes`). When `patient_id` is omitted, the backend atomically generates the next sequential ID (`P001`, `P002`, ...).

**Request body:**
```json
{
  "full_name": "Jordan Lee",
  "age": 36,
  "gender": "Prefer not to say",
  "notes": "Baseline allergy tracking"
}
```
- Returns `201 Created` with the created patient record.
- Returns `422 Unprocessable Entity` if validation fails, or `409 Conflict` if an explicit patient ID already exists (case-insensitive).

### `GET /api/health`
Simple health check endpoint returning `{"status": "ok"}`.

## Architecture & Data Flow

```text
Browser UI (static/index.html + static/app.js)
  ├─ Patient selection, Add Patient popover, searchable symptom combobox
  ├─ fetchJson() with 8s AbortController timeout & structured error parsing
  ▼
FastAPI API Layer (app/main.py)
  ├─ Security headers middleware (nosniff, DENY framing, Referrer-Policy)
  ├─ Pydantic Validation (app/schemas.py: SymptomCreate, PatientCreate)
  ▼
SQLite Persistence Layer (app/db.py)
  ├─ patients (patient_id PK, full_name, age, gender, notes, created_at)
  └─ symptom_logs (id, patient_id, symptom_description, severity CHECK 1..10, timestamp UTC, created_at)
```

## Security & Correctness

- **Parameterized SQL Queries**: All queries use `?` placeholders; sort direction is strictly allow-listed (`ASC`/`DESC`).
- **Atomic ID Generation**: `POST /api/patients` uses a SQLite `BEGIN IMMEDIATE` transaction so concurrent requests generate sequential `P001`, `P002`, ... IDs without race conditions.
- **Canonical Case Consistency**: Symptom submissions resolve case-insensitively to registered patient IDs without creating duplicate patient rows.
- **XSS & Browser Hardening**: User-entered text is rendered solely via `textContent` (never `innerHTML`), and responses include `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, and `Referrer-Policy`.
- **Stale-Request Protection**: Rapid patient switches in the UI discard out-of-order responses using a request sequence counter.

## Key Decisions & Trade-offs

- **FastAPI + SQLite**: Chosen for strong request validation via Pydantic, clear automatic schema docs, and zero-setup local persistence. SQLite is ideal for single-node local evaluation; moving to PostgreSQL later would only require swapping the connection/query helpers in `app/db.py`.
- **UTC ISO-8601 Timestamp Normalization**: All incoming timestamps (with or without timezone offsets) are converted to fixed-width UTC ISO-8601 strings (`%Y-%m-%dT%H:%M:%S.%fZ`) before storage. This ensures SQLite `ORDER BY timestamp` produces exact chronological sorting even when entries arrive out of order or from different timezones.
- **Defense-in-Depth Validation**: Severity bounds (`1–10`) and non-empty strings are validated in the browser for quick feedback, enforced strictly in Pydantic (`SymptomCreate` also rejects booleans/floats for severity), and backed by a SQLite `CHECK (severity BETWEEN 1 AND 10)` constraint.
- **Dependency-Free Frontend & SVG Chart**: Built with vanilla HTML/CSS/JS and a lightweight inline SVG line chart instead of a frontend framework or external CDN chart library. This keeps setup single-command, avoids Node build steps, works completely offline, and prevents XSS by rendering user text exclusively via `textContent`.
- **App Factory (`create_app`)**: Accepting an optional `db_path` makes integration testing clean and deterministic without monkeypatching globals.

## AI Usage

- **Tools used**: Antigravity (Gemini) coding assistant.
- **What it touched**: Assisted with scaffolding and iterating on the FastAPI endpoints, Pydantic validation rules, SQLite helper functions, vanilla JS frontend (searchable combobox, patient directory, frosted navy theme, SVG trend chart), `pytest` suite, `seed.py`, and `README.md`.
- **What I verified and adjusted**:
  - Reviewed validation edge cases to ensure whitespace-only inputs, non-integer/boolean severities (since `isinstance(True, int)` is `True` in Python), disallowed gender values, and malformed patient IDs are rejected with `422`.
  - Verified chronological sorting for timezone-offset, sub-second, and identical timestamps, plus `BEGIN IMMEDIATE` sequential ID generation under concurrent requests.
  - Verified frontend error handling (empty inputs, API validation messages, server unavailable/timeout states, stale request race guard) and XSS safety (`textContent` rather than `innerHTML`).
  - Ran `pytest -v` (all automated tests passing) and manually verified the live server and UI end-to-end.
