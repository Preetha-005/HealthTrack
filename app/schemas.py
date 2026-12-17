from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Optional

from pydantic import BaseModel, Field, field_validator

PATIENT_ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")


def validate_patient_id_value(value: str) -> str:
    """Validate a patient ID and return it without surrounding spaces.

    Args:
        value: The patient ID to validate.

    Returns:
        The cleaned patient ID.
    """
    cleaned = value.strip()
    if not cleaned:
        raise ValueError("Patient ID cannot be empty.")
    if not PATIENT_ID_PATTERN.match(cleaned):
        raise ValueError(
            "Patient ID must be 1-64 characters using letters, numbers, dots, hyphens, or underscores."
        )
    return cleaned


class SymptomCreate(BaseModel):
    """Validated data for creating a symptom log."""

    patient_id: str = Field(..., description="Unique identifier for the patient.")
    symptom_description: str = Field(
        ...,
        max_length=500,
        description="Patient-reported description of the symptom.",
    )
    severity: int = Field(
        ...,
        ge=1,
        le=10,
        description="Symptom severity on a 1 (mild) to 10 (severe) scale.",
    )
    timestamp: Optional[datetime] = Field(
        default=None,
        description="ISO-8601 timestamp for when the symptom occurred; defaults to current UTC time.",
    )

    @field_validator("patient_id")
    @classmethod
    def check_patient_id(cls, value: str) -> str:
        """Validate and clean a symptom's patient ID.

        Args:
            value: The patient ID to check.

        Returns:
            The cleaned patient ID.
        """
        return validate_patient_id_value(value)

    @field_validator("symptom_description")
    @classmethod
    def check_description(cls, value: str) -> str:
        """Check that the symptom description is not empty.

        Args:
            value: The description to check.

        Returns:
            The description without surrounding spaces.
        """
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Symptom description cannot be empty.")
        return cleaned

    @field_validator("severity", mode="before")
    @classmethod
    def check_severity_is_integer(cls, value: object) -> int:
        """Require severity to be a whole number.

        Args:
            value: The severity value to check.

        Returns:
            The checked severity.
        """
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError("Severity must be a whole number between 1 and 10.")
        return value

    @field_validator("timestamp", mode="before")
    @classmethod
    def parse_timestamp(cls, value: object) -> Optional[datetime]:
        """Parse a timestamp and convert it to UTC.

        Args:
            value: None, an empty value, a datetime, or an ISO-8601 string.

        Returns:
            The timestamp in UTC, or None when no timestamp was provided.
        """
        if value is None or value == "":
            return None
        if isinstance(value, datetime):
            dt = value
        elif isinstance(value, str):
            raw = value.strip()
            if not raw:
                return None
            try:
                dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
            except ValueError as exc:
                raise ValueError(
                    "Timestamp must be a valid ISO-8601 date/time string."
                ) from exc
        else:
            raise ValueError("Timestamp must be a valid ISO-8601 date/time string.")

        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)


ALLOWED_GENDERS = {"", "Male", "Female", "Prefer not to say"}


class PatientCreate(BaseModel):
    """Validated details for registering a patient."""

    patient_id: Optional[str] = Field(
        default=None,
        description="Optional explicit patient ID; automatically generated (P001, P002, ...) when omitted.",
    )
    full_name: str = Field(default="", max_length=120, description="Patient's full name.")
    age: Optional[int] = Field(default=None, ge=0, le=130, description="Patient age in years.")
    gender: str = Field(
        default="",
        max_length=40,
        description="Patient gender: Male, Female, or Prefer not to say.",
    )
    notes: str = Field(default="", max_length=500, description="Brief clinical notes.")

    @field_validator("patient_id")
    @classmethod
    def check_patient_id(cls, value: Optional[str]) -> Optional[str]:
        """Validate and clean an optional patient ID.

        Args:
            value: The patient ID, or None if it was omitted.

        Returns:
            The cleaned patient ID, or None.
        """
        if value is None:
            return None
        return validate_patient_id_value(value)

    @field_validator("full_name", "notes")
    @classmethod
    def strip_text_fields(cls, value: str) -> str:
        """Remove surrounding spaces from text fields.

        Args:
            value: The text to clean.

        Returns:
            The text without surrounding spaces.
        """
        return value.strip()

    @field_validator("gender")
    @classmethod
    def check_gender(cls, value: str) -> str:
        """Check that gender is an allowed value.

        Args:
            value: The gender value to check.

        Returns:
            The cleaned gender value.
        """
        cleaned = value.strip()
        if cleaned not in ALLOWED_GENDERS:
            raise ValueError("Gender must be Male, Female, or Prefer not to say.")
        return cleaned

    @field_validator("age", mode="before")
    @classmethod
    def check_age_is_integer(cls, value: object) -> Optional[int]:
        """Require age to be a whole number when provided.

        Args:
            value: The age value, or None or an empty string.

        Returns:
            The age as an integer, or None when no age was provided.
        """
        if value is None or value == "":
            return None
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError("Age must be a whole number between 0 and 130.")
        return value


class NextPatientIdResponse(BaseModel):
    """Response containing the next available patient ID."""

    next_patient_id: str


class PatientRecord(BaseModel):
    """Stored patient details returned by the API."""

    patient_id: str
    full_name: str = ""
    age: Optional[int] = None
    gender: str = ""
    notes: str = ""
    created_at: str


class PatientDetailsListResponse(BaseModel):
    """Response containing patient records."""

    patients: list[PatientRecord]


class SymptomLog(BaseModel):
    """Stored symptom log returned by the API."""

    id: int
    patient_id: str
    symptom_description: str
    severity: int
    timestamp: str
    created_at: str


class PatientSymptomResponse(BaseModel):
    """Response containing a patient's symptom logs and sort details."""

    patient_id: str
    count: int
    order: str
    logs: list[SymptomLog]
