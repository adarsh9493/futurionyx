"""Live job source adapters.

External research is best-effort and always transparent: every result carries
its source name, original URL, retrieval timestamp, and an honest freshness
note. Failures raise JobSourceError so the UI can explain what happened and
offer manual job-description paste as the fallback. Futurionyx never
fabricates listings.
"""
from __future__ import annotations

import html as html_lib
import re
from datetime import datetime, timedelta, timezone
from typing import Any

import httpx

from ...config import get_settings
from ...core.utils import utcnow

ARBEITNOW_URL = "https://www.arbeitnow.com/api/job-board-api"
REMOTIVE_URL = "https://remotive.com/api/remote-jobs"

SOURCE_LABELS = {"arbeitnow": "Arbeitnow", "remotive": "Remotive"}


class JobSourceError(Exception):
    def __init__(self, message: str, source: str = ""):
        super().__init__(message)
        self.message = message
        self.source = source


def _client(timeout: float) -> httpx.Client:
    return httpx.Client(timeout=timeout)


def strip_html(raw: str) -> str:
    text = raw or ""
    text = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", text)
    text = re.sub(r"(?i)<br\s*/?>|</p>|</li>|</h\d>|</div>", "\n", text)
    text = re.sub(r"(?i)<li[^>]*>", "• ", text)
    text = re.sub(r"<[^>]+>", " ", text)
    text = html_lib.unescape(text)
    text = text.replace("\xa0", " ").replace("\r", "\n")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n\s*\n+", "\n\n", text)
    return "\n".join(line.strip() for line in text.split("\n")).strip()


def _parse_epoch(value: Any) -> str | None:
    try:
        ts = int(value)
        return datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    except (TypeError, ValueError, OSError):
        return None


def _date_only(value: Any) -> str | None:
    if not value:
        return None
    m = re.match(r"(\d{4}-\d{2}-\d{2})", str(value))
    return m.group(1) if m else None


def _query_tokens(query: str) -> list[str]:
    return [t for t in re.findall(r"[a-z0-9+#]+", (query or "").lower()) if len(t) > 1]


def _matches(haystack: str, tokens: list[str]) -> int:
    low = haystack.lower()
    return sum(1 for t in tokens if t in low)


def _http_get_json(url: str, source: str, params: dict[str, Any] | None = None) -> Any:
    timeout = get_settings().job_source_timeout_seconds
    try:
        with _client(timeout) as client:
            response = client.get(url, params=params or None, headers={"User-Agent": "Futurionyx/0.1 (local career intelligence app)", "Accept": "application/json"})
    except httpx.TimeoutException as exc:
        raise JobSourceError(f"{SOURCE_LABELS.get(source, source)} did not respond within {int(timeout)} seconds. Try again later or paste the job description manually.", source) from exc
    except httpx.HTTPError as exc:
        raise JobSourceError(f"Could not reach {SOURCE_LABELS.get(source, source)}. Check your internet connection, or paste the job description manually.", source) from exc
    if response.status_code >= 400:
        raise JobSourceError(f"{SOURCE_LABELS.get(source, source)} returned an error (HTTP {response.status_code}). Try again later or paste the job description manually.", source)
    try:
        return response.json()
    except ValueError as exc:
        raise JobSourceError(f"{SOURCE_LABELS.get(source, source)} returned an unexpected response. Paste the job description manually instead.", source) from exc


def _base_result(source: str, *, employer: str, title: str, location: str, employment_type: str, description: str, url: str, posted_at: str | None, valid_through: str | None, tags: list[str] | None = None) -> dict[str, Any]:
    retrieved = utcnow()
    label = SOURCE_LABELS.get(source, source.title())
    result = {
        "employer": (employer or "Unknown employer").strip(),
        "title": (title or "Untitled role").strip(),
        "location": (location or "").strip(),
        "employment_type": (employment_type or "").strip(),
        "description": description.strip(),
        "source_type": "research",
        "source_name": label,
        "source_url": url or "",
        "retrieved_at": retrieved,
        "posted_at": posted_at,
        "valid_through": valid_through,
        "tags": tags or [],
        "status": "active_at_retrieval",
        "status_note": f"Returned by {label} when retrieved on {retrieved[:10]}. This is not a guarantee that the role is still open — verify on the original site before applying.",
    }
    result["freshness"] = assess_job_freshness(result)
    return result


def search_arbeitnow(query: str, location: str | None = None, limit: int = 8) -> dict[str, Any]:
    data = _http_get_json(ARBEITNOW_URL, "arbeitnow")
    items = data.get("data") if isinstance(data, dict) else None
    if not isinstance(items, list):
        raise JobSourceError("Arbeitnow returned an unexpected response. Paste the job description manually instead.", "arbeitnow")
    tokens = _query_tokens(query)
    loc_low = (location or "").strip().lower()
    ranked: list[tuple[int, dict[str, Any]]] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        title = str(item.get("title") or "")
        company = str(item.get("company_name") or "")
        loc = str(item.get("location") or "")
        tags = [str(t) for t in (item.get("tags") or []) if t]
        desc_html = str(item.get("description") or "")
        desc_text = strip_html(desc_html)
        haystack = " ".join([title, company, " ".join(tags), desc_text[:4000]])
        score = _matches(haystack, tokens) + (3 if any(t in title.lower() for t in tokens) else 0)
        if score <= 0:
            continue
        if loc_low and loc_low not in loc.lower() and not item.get("remote"):
            continue
        job_types = item.get("job_types") or []
        emp_type = ", ".join(str(j).replace("_", " ").title() for j in job_types if j) if isinstance(job_types, list) else str(job_types or "")
        result = _base_result(
            "arbeitnow", employer=company, title=title, location=loc or ("Remote" if item.get("remote") else ""),
            employment_type=emp_type, description=desc_text, url=str(item.get("url") or ""),
            posted_at=_parse_epoch(item.get("created_at")), valid_through=None, tags=tags,
        )
        if item.get("remote") and "remote" not in result["location"].lower():
            result["location"] = (result["location"] + " · Remote").strip(" ·")
        ranked.append((score, result))
    ranked.sort(key=lambda pair: -pair[0])
    results = [r for _, r in ranked[:limit]]
    return {"source": "arbeitnow", "source_label": "Arbeitnow", "retrieved_at": utcnow(), "results": results, "total_considered": len(items), "notes": ["Arbeitnow is a free public job board API. Listings are returned as provided by the source; availability is not independently verified."]}


def search_remotive(query: str, location: str | None = None, limit: int = 8) -> dict[str, Any]:
    data = _http_get_json(REMOTIVE_URL, "remotive", params={"search": query, "limit": max(limit * 3, 20)})
    items = data.get("jobs") if isinstance(data, dict) else None
    if not isinstance(items, list):
        raise JobSourceError("Remotive returned an unexpected response. Paste the job description manually instead.", "remotive")
    tokens = _query_tokens(query)
    loc_low = (location or "").strip().lower()
    ranked: list[tuple[int, dict[str, Any]]] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        title = str(item.get("title") or "")
        company = str(item.get("company_name") or "")
        loc = str(item.get("candidate_required_location") or "")
        tags = [str(t) for t in (item.get("tags") or []) if t]
        desc_text = strip_html(str(item.get("description") or ""))
        haystack = " ".join([title, company, str(item.get("category") or ""), " ".join(tags), desc_text[:4000]])
        score = _matches(haystack, tokens) + (3 if any(t in title.lower() for t in tokens) else 0)
        if score <= 0:
            continue
        if loc_low and loc_low not in loc.lower() and "worldwide" not in loc.lower() and "anywhere" not in loc.lower():
            continue
        result = _base_result(
            "remotive", employer=company, title=title, location=loc or "Remote",
            employment_type=str(item.get("job_type") or "").replace("_", " ").title(),
            description=desc_text, url=str(item.get("url") or ""),
            posted_at=_date_only(item.get("publication_date")), valid_through=None, tags=tags,
        )
        ranked.append((score, result))
    ranked.sort(key=lambda pair: -pair[0])
    results = [r for _, r in ranked[:limit]]
    return {"source": "remotive", "source_label": "Remotive", "retrieved_at": utcnow(), "results": results, "total_considered": len(items), "notes": ["Remotive is a free public remote-job board API. Listings are remote roles as provided by the source; availability is not independently verified."]}


def search_jobs(source: str, query: str, location: str | None = None, limit: int = 8) -> dict[str, Any]:
    if source == "arbeitnow":
        return search_arbeitnow(query, location, limit)
    if source == "remotive":
        return search_remotive(query, location, limit)
    raise JobSourceError(f"Unknown job source '{source}'.", source)


# --------------------------------------------------------------------------- #
# Freshness / expiry assessment
# --------------------------------------------------------------------------- #
def _parse_iso(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        m = re.match(r"(\d{4})-(\d{2})-(\d{2})", str(value))
        if m:
            try:
                return datetime(int(m.group(1)), int(m.group(2)), int(m.group(3)), tzinfo=timezone.utc)
            except ValueError:
                return None
    return None


def assess_job_freshness(job: dict[str, Any], now: datetime | None = None) -> dict[str, Any]:
    now = now or datetime.now(timezone.utc)
    retrieved = _parse_iso(job.get("retrieved_at")) or now
    days = max(0, (now - retrieved).days)
    valid_through = _parse_iso(job.get("valid_through"))
    source_type = job.get("source_type") or "manual"
    status = job.get("status") or ("unverified" if source_type == "manual" else "active_at_retrieval")
    stale = False
    note = job.get("status_note") or ""
    if valid_through and valid_through.date() < now.date():
        status = "expired"
        stale = True
        note = f"The listing's stated closing date ({valid_through.date().isoformat()}) has passed. It may no longer be open."
    elif status == "expired":
        stale = True
        note = note or "Marked as expired or closed."
    elif source_type == "manual":
        status = "unverified"
        stale = days > 30
        if not note:
            note = (
                "Pasted manually — Futurionyx has not verified that this role is still open."
                if days == 0 else
                f"Pasted manually {days} day(s) ago — availability not verified."
            )
        if days > 30:
            note = f"Pasted {days} days ago. Details may be outdated — verify with the employer."
    elif source_type == "research":
        if status != "inaccessible":
            status = "active_at_retrieval"
        stale = days > 14
        if days > 14:
            note = f"Retrieved from {job.get('source_name') or 'a job board'} {days} days ago. The listing may have changed or closed — re-verify on the original site."
        elif not note:
            note = f"Returned by {job.get('source_name') or 'a job board'} at retrieval. Verify on the original site before applying."
    labels = {
        "active_at_retrieval": "Listed at retrieval",
        "unverified": "Unverified (pasted)",
        "expired": "Expired / closed",
        "inaccessible": "Inaccessible",
    }
    return {
        "status": status,
        "label": labels.get(status, status.replace("_", " ").title()),
        "stale": stale,
        "likely_outdated": bool(stale and days > 30),
        "days_since_retrieval": days,
        "retrieved_at": job.get("retrieved_at"),
        "valid_through": job.get("valid_through"),
        "note": note,
    }
