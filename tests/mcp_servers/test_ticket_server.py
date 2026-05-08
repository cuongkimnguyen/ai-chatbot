"""Unit tests for ticket MCP server tool functions."""
import pytest
from internal_policy_assistant.tools.demo_repositories import reset_demo_state
from mcp_servers.ticket.server import (
    create_ticket_fn,
    submit_ticket_fn,
    search_tickets_fn,
    get_ticket_status_fn,
    create_leave_ticket_fn,
)


@pytest.fixture(autouse=True)
def _reset_state():
    reset_demo_state()
    yield
    reset_demo_state()


class TestCreateTicket:
    def test_returns_confirmation_required(self):
        result = create_ticket_fn("EMP-001", "IT", "VPN not working", "Cannot connect.")
        assert "CONFIRMATION REQUIRED" in result
        assert "IT" in result

    def test_includes_subject_in_output(self):
        result = create_ticket_fn("EMP-001", "HR", "Update address", "")
        assert "Update address" in result


class TestSubmitTicket:
    def test_returns_ticket_id_or_success(self):
        result = submit_ticket_fn("EMP-001", "IT", "VPN not working", "Cannot connect.")
        assert "TK-" in result or "submitted" in result.lower() or "success" in result.lower()


class TestSearchTickets:
    def test_returns_results_for_employee(self):
        result = search_tickets_fn(employee_id="EMP-001")
        assert isinstance(result, str) and len(result) > 0

    def test_filters_by_status(self):
        result = search_tickets_fn(status="open")
        assert isinstance(result, str)


class TestGetTicketStatus:
    def test_returns_string_for_known_ticket(self):
        result = get_ticket_status_fn("TK-20260401-0001")
        assert isinstance(result, str) and len(result) > 0


class TestCreateLeaveTicket:
    def test_returns_ticket_id_on_success(self):
        result = create_leave_ticket_fn(
            employee_id="EMP-001", leave_type="annual",
            start_date="2026-06-01", end_date="2026-06-05", reason="vacation",
        )
        assert "LT-" in result or "created" in result.lower() or "success" in result.lower()

    def test_returns_error_on_invalid_dates(self):
        result = create_leave_ticket_fn(
            employee_id="EMP-001", leave_type="annual",
            start_date="not-a-date", end_date="2026-06-05", reason="vacation",
        )
        assert "error" in result.lower() or "Error" in result
