"""Mock leave ticket creation tool.

The public API is ``create_leave_ticket(request) -> LeaveTicketResponse``.
Replace the body of that function with a real HTTP call when a backend is available;
all graph logic calls only this interface and will continue to work unchanged.
"""

from __future__ import annotations

import threading
from datetime import UTC, datetime
from typing import Protocol

from internal_policy_assistant.schemas.leave_ticket import LeaveTicketRequest, LeaveTicketResponse

_counter_lock = threading.Lock()
_ticket_counter = 0


class TicketCreator(Protocol):
    """Protocol for ticket creation — enables mock injection in tests."""

    def __call__(self, request: LeaveTicketRequest) -> LeaveTicketResponse: ...


def create_leave_ticket(request: LeaveTicketRequest) -> LeaveTicketResponse:
    """Create a leave ticket and return a structured response (mock implementation).

    Generates ticket IDs in the format ``LV-YYYYMMDD-NNNN``.
    Thread-safe counter ensures unique IDs within a process lifetime.
    """
    global _ticket_counter
    with _counter_lock:
        _ticket_counter += 1
        seq = _ticket_counter

    now = datetime.now(UTC)
    ticket_id = f"LV-{now.strftime('%Y%m%d')}-{seq:04d}"

    half_note = ""
    if request.half_day:
        period = request.half_day_period or "unspecified period"
        half_note = f" (half-day: {period})"

    summary = (
        f"{request.leave_type.capitalize()} leave for {request.employee_id} "
        f"from {request.start_date} to {request.end_date}{half_note}. "
        f"Reason: {request.reason}."
    )

    return LeaveTicketResponse(
        ticket_id=ticket_id,
        status="created",
        created_at=now.isoformat(),
        summary=summary,
    )
