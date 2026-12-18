from __future__ import annotations

from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Query, Request, Response, status
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.db import (
    DuplicatePatientError,
    create_patient,
    get_next_patient_id,
    get_patient,
    get_symptom_logs_for_patient,
    init_db,
    insert_symptom_log,
    list_patient_ids,
    list_patients_with_details,
    resolve_db_path,
)
from app.schemas import (
    NextPatientIdResponse,
    PatientCreate,
    PatientDetailsListResponse,
    PatientRecord,
    PatientSymptomResponse,
    SymptomCreate,
    SymptomLog,
    validate_patient_id_value,
)

STATIC_DIR = Path(__file__).resolve().parent.parent / "static"


def _parse_patient_id_or_422(patient_id: str) -> str:
    """Validate a path patient_id or raise HTTP 422."""
    try:
        return validate_patient_id_value(patient_id)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc


def create_app(db_path: str | Path | None = None) -> FastAPI:
    """Create the HealthTrack API application.

    Args:
        db_path: Optional path to the SQLite database.

    Returns:
        The configured FastAPI application.
    """
    resolved_db = resolve_db_path(db_path)

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        """Set up the database when the application starts.

        Args:
            _: The FastAPI application being started.

        Returns:
            An async context manager for the application lifespan.
        """
        init_db(resolved_db)
        yield

    application = FastAPI(
        title="HealthTrack Symptom Tracker",
        version="1.0.0",
        description="API for logging patient symptoms and reviewing severity trends over time.",
        lifespan=lifespan,
    )

    @application.middleware("http")
    async def add_security_headers(request: Request, call_next) -> Response:
        """Attach baseline security headers to HTTP responses."""
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        return response

    @application.get("/api/health", tags=["system"])
    def health_check() -> dict[str, str]:
        """Return the API health status.

        Returns:
            A dictionary showing that the API is healthy.
        """
        return {"status": "ok"}

    @application.post(
        "/api/symptoms",
        response_model=SymptomLog,
        status_code=status.HTTP_201_CREATED,
        tags=["symptoms"],
    )
    def create_symptom_log(payload: SymptomCreate) -> dict:
        """Save a symptom log for a patient.

        Args:
            payload: Validated symptom details.

        Returns:
            The saved symptom log record.
        """
        occurred_at = payload.timestamp or datetime.now(timezone.utc)
        return insert_symptom_log(
            patient_id=payload.patient_id,
            symptom_description=payload.symptom_description,
            severity=payload.severity,
            timestamp=occurred_at,
            db_path=resolved_db,
        )

    @application.get("/api/patients", tags=["patients"])
    def get_patients() -> dict[str, list[str]]:
        """List registered patient IDs.

        Returns:
            A dictionary containing the patient IDs.
        """
        return {"patients": list_patient_ids(db_path=resolved_db)}

    @application.get(
        "/api/patients/details",
        response_model=PatientDetailsListResponse,
        tags=["patients"],
    )
    def get_patients_with_details() -> dict[str, list[dict]]:
        """List registered patients and their details.

        Returns:
            A dictionary containing patient records.
        """
        return {"patients": list_patients_with_details(db_path=resolved_db)}

    @application.get(
        "/api/patients/next-id",
        response_model=NextPatientIdResponse,
        tags=["patients"],
    )
    def preview_next_patient_id() -> dict[str, str]:
        """Preview the next patient ID.

        Returns:
            A dictionary containing the next patient ID.
        """
        return {"next_patient_id": get_next_patient_id(db_path=resolved_db)}

    @application.get(
        "/api/patients/{patient_id}",
        response_model=PatientRecord,
        tags=["patients"],
    )
    def get_single_patient(patient_id: str) -> dict:
        """Fetch one patient's details.

        Args:
            patient_id: ID of the patient to find.

        Returns:
            The patient's record.
        """
        cleaned_patient_id = _parse_patient_id_or_422(patient_id)

        record = get_patient(cleaned_patient_id, db_path=resolved_db)
        if record is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Patient '{cleaned_patient_id}' not found.",
            )
        return record

    @application.post(
        "/api/patients",
        response_model=PatientRecord,
        status_code=status.HTTP_201_CREATED,
        tags=["patients"],
    )
    def register_patient(payload: PatientCreate) -> dict:
        """Register a new patient.

        Args:
            payload: Validated patient details.

        Returns:
            The created patient record.
        """
        try:
            return create_patient(
                patient_id=payload.patient_id,
                full_name=payload.full_name,
                age=payload.age,
                gender=payload.gender,
                notes=payload.notes,
                db_path=resolved_db,
            )
        except DuplicatePatientError as exc:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=str(exc),
            ) from exc

    @application.get(
        "/api/patients/{patient_id}/symptoms",
        response_model=PatientSymptomResponse,
        tags=["symptoms"],
    )
    def get_patient_symptoms(
        patient_id: str,
        order: Literal["asc", "desc"] = Query(
            default="asc",
            description="Sort order by symptom timestamp: 'asc' (oldest first) or 'desc' (newest first).",
        ),
    ) -> dict:
        """Fetch a patient's symptom logs in the requested order.

        Args:
            patient_id: ID of the patient to find.
            order: Sort direction, oldest first or newest first.

        Returns:
            The patient ID, log count, sort order, and symptom logs.
        """
        cleaned_patient_id = _parse_patient_id_or_422(patient_id)

        logs = get_symptom_logs_for_patient(
            patient_id=cleaned_patient_id,
            order=order,
            db_path=resolved_db,
        )
        return {
            "patient_id": cleaned_patient_id,
            "count": len(logs),
            "order": order,
            "logs": logs,
        }

    if STATIC_DIR.exists():
        application.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

        @application.get("/", include_in_schema=False)
        def serve_index() -> FileResponse:
            """Serve the web application's main page.

            Returns:
                The static index page response.
            """
            return FileResponse(
                STATIC_DIR / "index.html",
                headers={"Cache-Control": "no-store"},
            )

    return application


app = create_app()
