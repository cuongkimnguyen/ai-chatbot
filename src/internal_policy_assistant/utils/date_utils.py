"""Date normalization utilities.

Converts natural language date expressions to ISO YYYY-MM-DD strings.
All normalization is centralized here so graph nodes stay free of date parsing logic.
"""

from __future__ import annotations

import re
from datetime import date, timedelta

_WEEKDAY_MAP: dict[str, int] = {
    "monday": 0,
    "tuesday": 1,
    "wednesday": 2,
    "thursday": 3,
    "friday": 4,
    "saturday": 5,
    "sunday": 6,
}

_MONTH_MAP: dict[str, int] = {
    "january": 1,
    "february": 2,
    "march": 3,
    "april": 4,
    "may": 5,
    "june": 6,
    "july": 7,
    "august": 8,
    "september": 9,
    "october": 10,
    "november": 11,
    "december": 12,
    "jan": 1,
    "feb": 2,
    "mar": 3,
    "apr": 4,
    "jun": 6,
    "jul": 7,
    "aug": 8,
    "sep": 9,
    "oct": 10,
    "nov": 11,
    "dec": 12,
}


def normalize_date(raw: str, today: date | None = None) -> str | None:
    """Normalize a date expression to ``YYYY-MM-DD``.

    Returns ``None`` when normalization cannot be determined.
    """
    if today is None:
        today = date.today()

    text = raw.strip().lower()

    if text in {"today", "now"}:
        return today.isoformat()

    if text in {"tomorrow"}:
        return (today + timedelta(days=1)).isoformat()

    if text in {"yesterday"}:
        return (today - timedelta(days=1)).isoformat()

    # "next <weekday>" or "this <weekday>"
    m = re.match(r"^(?:next|this)\s+(\w+)$", text)
    if m:
        day_name = m.group(1)
        if day_name in _WEEKDAY_MAP:
            target = _WEEKDAY_MAP[day_name]
            delta = (target - today.weekday()) % 7 or 7
            return (today + timedelta(days=delta)).isoformat()

    # ISO format — try directly
    try:
        return date.fromisoformat(text).isoformat()
    except ValueError:
        pass

    # MM/DD/YYYY
    m = re.match(r"^(\d{1,2})/(\d{1,2})/(\d{4})$", text)
    if m:
        try:
            return date(int(m.group(3)), int(m.group(1)), int(m.group(2))).isoformat()
        except ValueError:
            pass

    # "April 15" or "15 April" (assume current year)
    m = re.match(r"^([a-z]+)\s+(\d{1,2})$", text)
    if m and m.group(1) in _MONTH_MAP:
        try:
            return date(today.year, _MONTH_MAP[m.group(1)], int(m.group(2))).isoformat()
        except ValueError:
            pass

    m = re.match(r"^(\d{1,2})\s+([a-z]+)$", text)
    if m and m.group(2) in _MONTH_MAP:
        try:
            return date(today.year, _MONTH_MAP[m.group(2)], int(m.group(1))).isoformat()
        except ValueError:
            pass

    return None
