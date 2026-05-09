from __future__ import annotations

from internal_policy_assistant.tools import demo_repositories as repo
from internal_policy_assistant.tools.notification_tools import confirm_send_reminder
from internal_policy_assistant.tools.request_tools import submit_wfh_request


def test_demo_repository_reset_restores_employee_quota():
    before = repo.EMPLOYEES["EMP-001"]["wfh_quota_used"]
    submit_wfh_request("EMP-001", "2026-06-20", "Focus work")
    assert repo.EMPLOYEES["EMP-001"]["wfh_quota_used"] == before + 1


def test_demo_repository_reset_restores_notification_length():
    before = len(repo.NOTIFICATIONS)
    confirm_send_reminder("EMP-001", "Bring laptop charger")
    assert len(repo.NOTIFICATIONS) == before + 1
