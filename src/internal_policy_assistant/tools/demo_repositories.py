"""Deterministic in-memory mock data for DEMO_MODE.

All repositories here are pure dictionaries — no I/O, no randomness beyond
sequential counters.  Replace individual repositories with real API calls
when production connectors become available.
"""

from __future__ import annotations

import threading
import copy
from datetime import datetime, timezone
from typing import Any

# ---------------------------------------------------------------------------
# Employee repository
# ---------------------------------------------------------------------------

EMPLOYEES: dict[str, dict[str, Any]] = {
    "EMP-001": {
        "employee_id": "EMP-001",
        "name": "Alice Nguyen",
        "department": "Engineering",
        "manager": "Bob Tran",
        "annual_leave_total": 15,
        "annual_leave_used": 5,
        "sick_leave_total": 10,
        "sick_leave_used": 2,
        "wfh_quota_total": 8,
        "wfh_quota_used": 3,
    },
    "EMP-002": {
        "employee_id": "EMP-002",
        "name": "Bob Tran",
        "department": "Engineering",
        "manager": "Carol Le",
        "annual_leave_total": 18,
        "annual_leave_used": 10,
        "sick_leave_total": 10,
        "sick_leave_used": 0,
        "wfh_quota_total": 8,
        "wfh_quota_used": 6,
    },
    "EMP-003": {
        "employee_id": "EMP-003",
        "name": "Carol Le",
        "department": "HR",
        "manager": "David Pham",
        "annual_leave_total": 20,
        "annual_leave_used": 3,
        "sick_leave_total": 10,
        "sick_leave_used": 1,
        "wfh_quota_total": 10,
        "wfh_quota_used": 2,
    },
}


def get_employee(employee_id: str) -> dict[str, Any] | None:
    return EMPLOYEES.get(employee_id)


# ---------------------------------------------------------------------------
# Ticket repository
# ---------------------------------------------------------------------------

_ticket_lock = threading.Lock()
_ticket_counter = 0

TICKETS: dict[str, dict[str, Any]] = {
    "TK-20260401-0001": {
        "ticket_id": "TK-20260401-0001",
        "type": "leave",
        "employee_id": "EMP-001",
        "subject": "Annual leave Apr 10-12",
        "status": "approved",
        "created_at": "2026-04-01T09:00:00Z",
    },
    "TK-20260410-0002": {
        "ticket_id": "TK-20260410-0002",
        "type": "IT",
        "employee_id": "EMP-001",
        "subject": "VPN access issue",
        "status": "open",
        "created_at": "2026-04-10T14:30:00Z",
    },
    "TK-20260415-0003": {
        "ticket_id": "TK-20260415-0003",
        "type": "WFH",
        "employee_id": "EMP-002",
        "subject": "WFH request Apr 18",
        "status": "pending_approval",
        "created_at": "2026-04-15T08:00:00Z",
    },
}


def next_ticket_id() -> str:
    global _ticket_counter
    with _ticket_lock:
        _ticket_counter += 1
        seq = _ticket_counter
    now = datetime.now(timezone.utc)
    return f"TK-{now.strftime('%Y%m%d')}-{seq:04d}"


def add_ticket(ticket: dict[str, Any]) -> None:
    TICKETS[ticket["ticket_id"]] = ticket


def search_tickets(
    employee_id: str | None = None,
    status: str | None = None,
    ticket_type: str | None = None,
) -> list[dict[str, Any]]:
    results = list(TICKETS.values())
    if employee_id:
        results = [t for t in results if t.get("employee_id") == employee_id]
    if status:
        results = [t for t in results if t.get("status") == status]
    if ticket_type:
        results = [t for t in results if t.get("type") == ticket_type]
    return results


def get_ticket(ticket_id: str) -> dict[str, Any] | None:
    return TICKETS.get(ticket_id)


# ---------------------------------------------------------------------------
# Approval repository
# ---------------------------------------------------------------------------

APPROVALS: dict[str, dict[str, Any]] = {
    "APR-001": {
        "approval_id": "APR-001",
        "ticket_id": "TK-20260415-0003",
        "type": "WFH",
        "requester": "EMP-002",
        "approver": "EMP-003",
        "status": "pending",
        "summary": "WFH request for Apr 18 by Bob Tran",
    },
    "APR-002": {
        "approval_id": "APR-002",
        "ticket_id": "TK-20260401-0001",
        "type": "leave",
        "requester": "EMP-001",
        "approver": "EMP-002",
        "status": "approved",
        "summary": "Annual leave Apr 10-12 by Alice Nguyen",
    },
}


def get_pending_approvals(approver_id: str) -> list[dict[str, Any]]:
    return [
        a
        for a in APPROVALS.values()
        if a.get("approver") == approver_id and a.get("status") == "pending"
    ]


def set_approval_status(approval_id: str, status: str) -> dict[str, Any] | None:
    if approval_id not in APPROVALS:
        return None
    APPROVALS[approval_id]["status"] = status
    return APPROVALS[approval_id]


# ---------------------------------------------------------------------------
# Notification repository
# ---------------------------------------------------------------------------

NOTIFICATIONS: list[dict[str, Any]] = [
    {
        "id": "NTF-001",
        "employee_id": "EMP-001",
        "type": "missing_document",
        "message": "Medical certificate required for sick leave on Mar 15.",
        "read": False,
    },
    {
        "id": "NTF-002",
        "employee_id": "EMP-001",
        "type": "policy_update",
        "message": "WFH policy updated — new quota rules effective 2026-01-01.",
        "read": False,
    },
    {
        "id": "NTF-003",
        "employee_id": "EMP-002",
        "type": "approval_pending",
        "message": "Your WFH request (TK-20260415-0003) is pending manager approval.",
        "read": False,
    },
    {
        "id": "NTF-004",
        "employee_id": "EMP-003",
        "type": "approval_pending",
        "message": "You have 1 pending approval to review.",
        "read": False,
    },
]


def get_notifications(employee_id: str, unread_only: bool = True) -> list[dict[str, Any]]:
    results = [n for n in NOTIFICATIONS if n.get("employee_id") == employee_id]
    if unread_only:
        results = [n for n in results if not n.get("read")]
    return results


# ---------------------------------------------------------------------------
# Policy registry (for admin console)
# ---------------------------------------------------------------------------

POLICY_REGISTRY: list[dict[str, str]] = [
    {
        "policy_id": "LEAVE-001",
        "title": "Annual Leave and Absence Management Policy",
        "version": "2026.1",
        "effective_date": "2026-01-01",
        "owner": "HR Operations",
        "status": "active",
    },
    {
        "policy_id": "LEAVE-001",
        "title": "Annual Leave and Absence Management Policy",
        "version": "2025.3",
        "effective_date": "2025-01-01",
        "owner": "HR Operations",
        "status": "archived",
    },
    {
        "policy_id": "WFH-001",
        "title": "Hybrid Work and Work From Home Policy",
        "version": "2026.1",
        "effective_date": "2026-01-01",
        "owner": "HR Operations",
        "status": "active",
    },
    {
        "policy_id": "WFH-001",
        "title": "Hybrid Work and Work From Home Policy",
        "version": "2025.2",
        "effective_date": "2025-01-01",
        "owner": "HR Operations",
        "status": "archived",
    },
    {
        "policy_id": "SEC-001",
        "title": "Information Security and Acceptable Use Policy",
        "version": "2026.1",
        "effective_date": "2026-01-01",
        "owner": "Security Governance",
        "status": "active",
    },
]


def list_policies(status: str | None = None) -> list[dict[str, str]]:
    if status:
        return [p for p in POLICY_REGISTRY if p.get("status") == status]
    return list(POLICY_REGISTRY)

# ---------------------------------------------------------------------------
# State reset helpers for tests
# ---------------------------------------------------------------------------

_INITIAL_EMPLOYEES = copy.deepcopy(EMPLOYEES)
_INITIAL_TICKETS = copy.deepcopy(TICKETS)
_INITIAL_APPROVALS = copy.deepcopy(APPROVALS)
_INITIAL_NOTIFICATIONS = copy.deepcopy(NOTIFICATIONS)
_INITIAL_POLICY_REGISTRY = copy.deepcopy(POLICY_REGISTRY)


def reset_demo_state() -> None:
    """Restore deterministic repository state for each test run."""
    global EMPLOYEES, TICKETS, APPROVALS, NOTIFICATIONS, POLICY_REGISTRY, _ticket_counter
    EMPLOYEES = copy.deepcopy(_INITIAL_EMPLOYEES)
    TICKETS = copy.deepcopy(_INITIAL_TICKETS)
    APPROVALS = copy.deepcopy(_INITIAL_APPROVALS)
    NOTIFICATIONS = copy.deepcopy(_INITIAL_NOTIFICATIONS)
    POLICY_REGISTRY = copy.deepcopy(_INITIAL_POLICY_REGISTRY)
    _ticket_counter = 0
