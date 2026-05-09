"""Confirmation summary template and confirmation detection."""

from __future__ import annotations

_CONFIRM_WORDS: frozenset[str] = frozenset(
    {"yes", "yeah", "yep", "sure", "ok", "okay", "confirm", "submit", "correct", "proceed", "go"}
)
_CANCEL_WORDS: frozenset[str] = frozenset(
    {"no", "nope", "cancel", "stop", "abort", "nevermind", "discard", "reject"}
)


def detect_confirmation(text: str) -> str:
    """Return ``'yes'``, ``'no'``, or ``'unclear'`` based on the user reply."""
    lower = text.strip().lower()
    words = set(lower.split())
    if words & _CONFIRM_WORDS:
        return "yes"
    if words & _CANCEL_WORDS:
        return "no"
    if lower.startswith("yes") or lower.startswith("yeah") or lower.startswith("sure"):
        return "yes"
    if lower.startswith("no"):
        return "no"
    return "unclear"


def build_confirmation_summary(fields: dict) -> str:
    """Render a human-readable confirmation summary from a ticket fields dict."""
    leave_type = str(fields.get("leave_type", "—")).capitalize()
    start_date = fields.get("start_date", "—")
    end_date = fields.get("end_date", "—")
    reason = fields.get("reason", "—")

    optional_lines: list[str] = []
    if fields.get("half_day"):
        period = fields.get("half_day_period") or "unspecified period"
        optional_lines.append(f"  Half-day      : Yes ({period})")
    if fields.get("manager_name"):
        optional_lines.append(f"  Manager       : {fields['manager_name']}")
    if fields.get("contact_during_leave"):
        optional_lines.append(f"  Contact       : {fields['contact_during_leave']}")

    optional_block = ("\n" + "\n".join(optional_lines)) if optional_lines else ""

    return (
        "Here is a summary of your leave request:\n\n"
        f"  Leave type : {leave_type}\n"
        f"  Start date : {start_date}\n"
        f"  End date   : {end_date}\n"
        f"  Reason     : {reason}"
        f"{optional_block}\n\n"
        "Shall I submit this? Reply **yes** to confirm or **no** to cancel."
    )
