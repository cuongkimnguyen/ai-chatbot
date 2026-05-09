"""Pydantic schemas for leave ticket creation.

LeaveTicketFields — partial, all-optional model used during slot filling.
LeaveTicketRequest — fully validated model ready for submission.
LeaveTicketResponse — response from the ticket creation service.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, model_validator

VALID_LEAVE_TYPES: frozenset[str] = frozenset({"annual", "sick", "unpaid", "personal"})

# Fields that must be present before a ticket can be submitted.
REQUIRED_FIELDS: list[str] = ["employee_id", "leave_type", "start_date", "end_date", "reason"]

# Human-readable labels used in questions and summaries.
FIELD_LABELS: dict[str, str] = {
    "employee_id": "employee ID",
    "leave_type": "leave type (annual / sick / unpaid / personal)",
    "start_date": "start date",
    "end_date": "end date",
    "reason": "reason for leave",
}


class LeaveTicketFields(BaseModel):
    """Partial model — all fields optional, used while collecting slot data."""

    employee_id: str | None = None
    leave_type: str | None = None
    start_date: str | None = None  # YYYY-MM-DD
    end_date: str | None = None  # YYYY-MM-DD
    reason: str | None = None
    half_day: bool = False
    half_day_period: str | None = None  # "morning" | "afternoon"
    contact_during_leave: str | None = None
    manager_name: str | None = None

    def missing_required(self) -> list[str]:
        return [f for f in REQUIRED_FIELDS if getattr(self, f) is None]

    def is_complete(self) -> bool:
        return not self.missing_required()


class LeaveTicketRequest(BaseModel):
    """Fully validated leave ticket — all required fields present and consistent."""

    employee_id: str
    leave_type: Literal["annual", "sick", "unpaid", "personal"]
    start_date: str  # YYYY-MM-DD
    end_date: str  # YYYY-MM-DD
    reason: str
    half_day: bool = False
    half_day_period: str | None = None
    contact_during_leave: str | None = None
    manager_name: str | None = None

    @model_validator(mode="after")
    def _validate_dates_and_half_day(self) -> LeaveTicketRequest:
        from datetime import date

        try:
            start = date.fromisoformat(self.start_date)
            end = date.fromisoformat(self.end_date)
        except ValueError as exc:
            raise ValueError(f"Invalid date format: {exc}") from exc

        if end < start:
            raise ValueError("end_date must be >= start_date")

        if self.half_day_period and not self.half_day:
            raise ValueError("half_day_period is only valid when half_day is True")

        return self


class LeaveTicketResponse(BaseModel):
    """Response returned by the ticket creation service."""

    ticket_id: str
    status: str
    created_at: str
    summary: str
