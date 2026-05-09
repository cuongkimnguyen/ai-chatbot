"""Unit tests for the mock leave ticket creation tool."""

from __future__ import annotations

import pytest

from internal_policy_assistant.schemas.leave_ticket import LeaveTicketRequest
from internal_policy_assistant.tools.ticketing import create_leave_ticket


def _make_request(**overrides) -> LeaveTicketRequest:
    defaults = dict(
        employee_id="EMP-001",
        leave_type="annual",
        start_date="2026-04-14",
        end_date="2026-04-16",
        reason="vacation",
    )
    defaults.update(overrides)
    return LeaveTicketRequest(**defaults)


def test_create_returns_ticket_id():
    response = create_leave_ticket(_make_request())
    assert response.ticket_id.startswith("LV-")
    assert response.status == "created"
    assert "EMP-001" in response.summary


def test_ticket_ids_are_unique():
    r1 = create_leave_ticket(_make_request())
    r2 = create_leave_ticket(_make_request())
    assert r1.ticket_id != r2.ticket_id


def test_created_at_is_iso_format():
    from datetime import datetime

    response = create_leave_ticket(_make_request())
    dt = datetime.fromisoformat(response.created_at)
    assert dt.tzinfo is not None


def test_half_day_note_in_summary():
    response = create_leave_ticket(_make_request(half_day=True, half_day_period="morning"))
    assert "half-day" in response.summary.lower()
    assert "morning" in response.summary


def test_invalid_end_date_raises():
    with pytest.raises(ValueError):
        _make_request(start_date="2026-04-16", end_date="2026-04-14")  # end < start


def test_invalid_leave_type_raises():
    with pytest.raises(ValueError):
        _make_request(leave_type="sabbatical")


def test_half_day_period_without_half_day_raises():
    with pytest.raises(ValueError):
        _make_request(half_day=False, half_day_period="morning")
