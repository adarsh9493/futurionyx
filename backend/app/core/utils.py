"""Shared helpers: ids, timestamps, JSON, text normalisation, dates, errors."""
from __future__ import annotations

import json
import re
import uuid
from datetime import datetime, timezone
from typing import Any


class AppError(Exception):
    """Application error with an HTTP status code and a safe user-facing message."""

    def __init__(self, message: str, status_code: int = 400, code: str = "app_error"):
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.code = code


class NotFoundError(AppError):
    def __init__(self, message: str = "Resource not found"):
        super().__init__(message, status_code=404, code="not_found")


class ValidationError(AppError):
    def __init__(self, message: str):
        super().__init__(message, status_code=422, code="validation_error")


def new_id(prefix: str = "") -> str:
    raw = uuid.uuid4().hex
    return f"{prefix}_{raw[:20]}" if prefix else raw


def utcnow() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def json_loads(value: Any, default: Any = None) -> Any:
    if value is None or value == "":
        return default
    if isinstance(value, (dict, list)):
        return value
    try:
        return json.loads(value)
    except (TypeError, ValueError):
        return default


def json_dumps(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def normalize_newlines(text: str) -> str:
    return text.replace("\r\n", "\n").replace("\r", "\n")


def clean_text(text: str) -> str:
    """Collapse whitespace but keep the content intact."""
    return re.sub(r"[ \t]+", " ", normalize_newlines(text or "")).strip()


def strip_bullet(text: str) -> str:
    return re.sub(r"^\s*[•▪▸▹◦‣∙·\-–—*]\s*", "", text or "").strip()


def word_tokens(text: str) -> list[str]:
    return re.findall(r"[a-z0-9][a-z0-9+#./'-]*", (text or "").lower())


def slugify(value: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", (value or "").lower()).strip("-")
    return slug or "item"


# ---------------------------------------------------------------------------
# Date handling (resume / job date ranges)
# ---------------------------------------------------------------------------
_MONTHS = {
    "jan": 1, "january": 1, "feb": 2, "february": 2, "mar": 3, "march": 3,
    "apr": 4, "april": 4, "may": 5, "jun": 6, "june": 6, "jul": 7, "july": 7,
    "aug": 8, "august": 8, "sep": 9, "sept": 9, "september": 9, "oct": 10,
    "october": 10, "nov": 11, "november": 11, "dec": 12, "december": 12,
    "spring": 4, "summer": 7, "fall": 10, "autumn": 10, "winter": 1,
}

_MONTH_RE = r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|aug(?:ust)?|sep(?:t|tember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?|spring|summer|fall|autumn|winter)"
_DATE_TOKEN = rf"(?:{_MONTH_RE}\.?[\s,'-]*\d{{4}}|\d{{1,2}}/\d{{4}}|\d{{4}})"
_DATE_RANGE_RE = re.compile(
    rf"(?P<start>{_DATE_TOKEN})\s*(?:–|—|-|to|until)\s*(?P<end>present|current|now|ongoing|{_DATE_TOKEN})",
    re.IGNORECASE,
)
_SINGLE_DATE_RE = re.compile(rf"^\s*(?P<date>{_DATE_TOKEN})\s*$", re.IGNORECASE)

CURRENT_WORDS = {"present", "current", "now", "ongoing"}


def parse_date_token(token: str) -> tuple[int | None, int | None]:
    """Return (year, month) from a date token. Month is None when unknown."""
    token = (token or "").strip().lower().replace(".", "")
    if not token:
        return None, None
    m = re.match(r"^(\d{4})$", token)
    if m:
        return int(m.group(1)), None
    m = re.match(r"^(\d{1,2})/(\d{4})$", token)
    if m:
        return int(m.group(2)), int(m.group(1))
    m = re.match(r"^([a-z]+)[\s,'-]*(\d{4})$", token)
    if m and m.group(1) in _MONTHS:
        return int(m.group(2)), _MONTHS[m.group(1)]
    m = re.search(r"(\d{4})", token)
    return (int(m.group(1)), None) if m else (None, None)


def parse_date_range(text: str) -> dict[str, Any] | None:
    """Parse a date range out of a line.

    Returns dict(start_date, end_date, is_current, start_year, start_month,
    end_year, end_month, span) or None when no range is found.
    """
    if not text:
        return None
    m = _DATE_RANGE_RE.search(text)
    if not m:
        return None
    start_token = m.group("start").strip()
    end_token = m.group("end").strip()
    is_current = end_token.lower().strip(".") in CURRENT_WORDS
    sy, sm = parse_date_token(start_token)
    if is_current:
        now = datetime.now(timezone.utc)
        ey, em = now.year, now.month
    else:
        ey, em = parse_date_token(end_token)
    if sy is None and ey is None:
        return None
    return {
        "start_date": _pretty_token(start_token),
        "end_date": "Present" if is_current else _pretty_token(end_token),
        "is_current": is_current,
        "start_year": sy,
        "start_month": sm,
        "end_year": ey,
        "end_month": em,
        "span": m.group(0),
    }


def _pretty_token(token: str) -> str:
    token = re.sub(r"\s+", " ", (token or "").strip().strip(","))
    parts = re.match(r"^([A-Za-z]+)\.?[\s,'-]*(\d{4})$", token)
    if parts:
        month = parts.group(1).lower()
        canon = {
            "jan": "Jan", "january": "Jan", "feb": "Feb", "february": "Feb",
            "mar": "Mar", "march": "Mar", "apr": "Apr", "april": "Apr",
            "may": "May", "jun": "Jun", "june": "Jun", "jul": "Jul", "july": "Jul",
            "aug": "Aug", "august": "Aug", "sep": "Sep", "sept": "Sep", "september": "Sep",
            "oct": "Oct", "october": "Oct", "nov": "Nov", "november": "Nov",
            "dec": "Dec", "december": "Dec",
        }.get(month)
        if canon:
            return f"{canon} {parts.group(2)}"
    return token


def parse_single_date(text: str) -> tuple[int | None, int | None]:
    m = _SINGLE_DATE_RE.match(text or "")
    if not m:
        return None, None
    return parse_date_token(m.group("date"))


def months_between(start_year: int | None, start_month: int | None, end_year: int | None, end_month: int | None) -> int:
    if not start_year or not end_year:
        return 0
    sm = start_month or 1
    em = end_month or 12
    return max(0, (end_year - start_year) * 12 + (em - sm))


def total_experience_years(roles: list[dict[str, Any]]) -> float | None:
    """Union of role date ranges -> years of experience (rounded to 1 decimal)."""
    intervals: list[tuple[int, int]] = []
    for role in roles or []:
        sy, sm = role.get("start_year"), role.get("start_month")
        ey, em = role.get("end_year"), role.get("end_month")
        if not sy or not ey:
            continue
        start = sy * 12 + ((sm or 1) - 1)
        end = ey * 12 + ((em or 12) - 1)
        if end >= start:
            intervals.append((start, end))
    if not intervals:
        return None
    intervals.sort()
    merged = [list(intervals[0])]
    for s, e in intervals[1:]:
        if s <= merged[-1][1] + 1:
            merged[-1][1] = max(merged[-1][1], e)
        else:
            merged.append([s, e])
    months = sum(e - s + 1 for s, e in merged)
    return round(months / 12.0, 1)
