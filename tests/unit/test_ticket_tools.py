"""Tests for tools/ticket_tools.py."""

from internal_policy_assistant.tools.ticket_tools import (
    create_ticket,
    get_ticket_status,
    search_tickets_tool,
    submit_ticket,
)


class TestCreateTicket:
    def test_prepare_ticket(self):
        r = create_ticket("EMP-001", "IT", "VPN broken")
        assert r["success"] is True
        assert r["requires_confirmation"] is True
        assert r["data"]["type"] == "IT"

    def test_unknown_employee_still_works(self):
        r = create_ticket("EMP-999", "HR", "Question")
        assert r["success"] is True  # uses employee_id as name fallback


class TestSubmitTicket:
    def test_submit(self):
        r = submit_ticket("EMP-001", "IT", "Monitor issue", "My monitor is flickering")
        assert r["success"] is True
        assert r["data"]["ticket_id"].startswith("TK-")
        assert r["data"]["status"] == "open"


class TestSearchTickets:
    def test_search_by_employee(self):
        r = search_tickets_tool(employee_id="EMP-001")
        assert r["success"] is True
        assert len(r["data"]) >= 1

    def test_search_no_results(self):
        r = search_tickets_tool(employee_id="EMP-999")
        assert "No tickets found" in r["message"]

    def test_search_by_status(self):
        r = search_tickets_tool(status="open")
        assert r["success"] is True


class TestGetTicketStatus:
    def test_known_ticket(self):
        r = get_ticket_status("TK-20260401-0001")
        assert r["success"] is True
        assert r["data"]["status"] == "approved"

    def test_unknown_ticket(self):
        r = get_ticket_status("TK-NOPE")
        assert r["success"] is False
        assert "not found" in r["message"]
