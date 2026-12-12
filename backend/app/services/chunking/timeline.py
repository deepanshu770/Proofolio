"""Deterministic experience period parsing and career timeline formatting."""

import re
from collections.abc import Callable
from datetime import UTC, datetime

from app.schemas.portfolio import ExperienceItem

_MONTH_NAME_TO_NUMBER = {
    "jan": 1,
    "january": 1,
    "feb": 2,
    "february": 2,
    "mar": 3,
    "march": 3,
    "apr": 4,
    "april": 4,
    "may": 5,
    "jun": 6,
    "june": 6,
    "jul": 7,
    "july": 7,
    "aug": 8,
    "august": 8,
    "sep": 9,
    "sept": 9,
    "september": 9,
    "oct": 10,
    "october": 10,
    "nov": 11,
    "november": 11,
    "dec": 12,
    "december": 12,
}
_DATE_TOKEN_PATTERN = re.compile(
    r"\b(?:(jan|january|feb|february|mar|march|apr|april|may|jun|june|"
    r"jul|july|aug|august|sep|sept|september|oct|october|nov|november|dec|december)\s+)?"
    r"(19\d{2}|20\d{2})\b",
    re.IGNORECASE,
)
_PRESENT_KEYWORD_PATTERN = re.compile(
    r"\b(?:present|current|now|till\s+date|ongoing)\b",
    re.IGNORECASE,
)


def _parse_date_match_to_month_index(match: re.Match[str], default_month: int) -> int:
    """Convert a `(month?, year)` regex match into a linear month index (`year * 12 + month - 1`)."""
    month_token = (match.group(1) or "").lower()
    month_number = _MONTH_NAME_TO_NUMBER.get(month_token, default_month)
    year_number = int(match.group(2))
    return year_number * 12 + (month_number - 1)


def parse_period_months(
    period: str,
    *,
    now_provider: Callable[[], datetime] | None = None,
) -> int | None:
    """Compute inclusive month duration for an experience `period` string when unambiguous."""
    if not period:
        return None

    date_matches = list(_DATE_TOKEN_PATTERN.finditer(period))
    if not date_matches:
        return None

    # Default year-only boundaries to Jan (start) and Dec (end) so '2020 - 2022' spans 36 months.
    start_month_index = _parse_date_match_to_month_index(date_matches[0], default_month=1)

    if len(date_matches) >= 2:
        end_month_index = _parse_date_match_to_month_index(date_matches[1], default_month=12)
    elif _PRESENT_KEYWORD_PATTERN.search(period):
        current_utc = now_provider() if now_provider is not None else datetime.now(UTC)
        end_month_index = current_utc.year * 12 + (current_utc.month - 1)
    else:
        return None

    if end_month_index < start_month_index:
        return None

    # Add 1 because employment date ranges are inclusive of both boundary months.
    return (end_month_index - start_month_index) + 1


def format_experience_timeline(
    experience_items: list[ExperienceItem],
    *,
    now_provider: Callable[[], datetime] | None = None,
) -> str:
    """Render a deterministic work-experience timeline and duration summary for RAG."""
    if not experience_items:
        return ""

    lines = ["Work Experience Timeline:"]
    total_months = 0
    parsed_all_durations = True

    for entry in experience_items:
        months = parse_period_months(entry.period, now_provider=now_provider)
        if months is not None:
            total_months += months
            lines.append(f"- {entry.role} at {entry.company} ({entry.period}, ~{months} months)")
        else:
            parsed_all_durations = False
            lines.append(f"- {entry.role} at {entry.company} ({entry.period})")

    if parsed_all_durations and total_months > 0:
        total_years = total_months / 12.0
        role_noun = "role" if len(experience_items) == 1 else "roles"
        lines.append(
            f"Total Listed Work Experience Duration ({len(experience_items)} {role_noun}): "
            f"~{total_months} months (~{total_years:.1f} years)"
        )
    return "\n".join(lines)
