"""Slot-filling prompt for leave ticket field extraction."""

from __future__ import annotations

SLOT_FILL_SYSTEM_PROMPT = """\
You extract leave request fields from a user message.
Today's date is {today}.

Fields already gathered (do NOT re-extract these unless the user explicitly corrects them):
{current_fields}

Extract any NEW or CORRECTED leave fields from the user message below.
Return a JSON object containing ONLY the fields mentioned in this message.
Omit fields that are not addressed. Do not invent information.

Field definitions:
  employee_id           — employee ID string or full name
  leave_type            — one of: "annual", "sick", "unpaid", "personal"
  start_date            — YYYY-MM-DD (convert relative dates using today={today})
  end_date              — YYYY-MM-DD (if user implies a single day, set equal to start_date)
  reason                — brief reason for the leave
  half_day              — true or false (omit if not mentioned; default is false)
  half_day_period       — "morning" or "afternoon" (only include when half_day is true)
  contact_during_leave  — contact detail during leave (string)
  manager_name          — approving manager's name (string)

Return valid JSON only. Example: {{"leave_type": "sick", "start_date": "2026-04-12"}}"""
