#!/usr/bin/env python3
"""Shared freshness rules for Smallcap Codex.

This module is the one place for:
  * age_days(as_of_date, today): whole days from an own as-of date to the
    caller's --today value (no date.today() anywhere),
  * age bands 0-30, 31-90, 91-180, over 180 and unknown (no date),
  * the per-kind refresh window table WINDOW_TABLE and its reason text,
  * evidence kind classification,
  * fresh / stale / unknown status (past window = stale; no date = unknown,
    and unknown is never stale),
  * the complete per-scenario computation used by scripts/build_freshness.py,
    scripts/check_freshness.py and the scheduled workflow.

No function in this file reads the clock. Every caller passes today explicitly.
"""
import json
import re
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"

BAND_KEYS = ["0-30", "31-90", "91-180", "over 180", "unknown"]
BAND_LABELS = {
    "0-30": "0-30 days",
    "31-90": "31-90 days",
    "91-180": "91-180 days",
    "over 180": "over 180 days",
    "unknown": "unknown",
}
STATUS_KEYS = ["fresh", "stale", "unknown"]
SCHEMA = "smallcap-codex-freshness-v1"
OLDEST_LIMIT = 20
PINNED_TODAY = "2024-05-22"

# The one and only refresh window table. Each entry states why the window is
# that long. Every other file (data/freshness.json, the page limits line and
# the view) derives from or checks against this table.
WINDOW_TABLE = [
    {
        "kind": "annual report",
        "days": 365,
        "reason": "Annual reports and annual results are refreshed once a year.",
    },
    {
        "kind": "interim report",
        "days": 180,
        "reason": "Interim, quarterly and ad hoc filings are refreshed on a half-year cycle.",
    },
    {
        "kind": "quote or market cap",
        "days": 30,
        "reason": "Quotes and market caps move daily, so a free quote snapshot is refreshed every month.",
    },
    {
        "kind": "production figure",
        "days": 180,
        "reason": "Production and capacity figures arrive with half-year and annual results.",
    },
    {
        "kind": "physical check",
        "days": 90,
        "reason": "The free Sentinel-2 physical check covers a rolling 90-day scene window.",
    },
    {
        "kind": "IPO row",
        "days": 180,
        "reason": "IPO filings and approvals can stay pending for months, so six months is the watch window.",
    },
]
WINDOW_DAYS = {entry["kind"]: entry["days"] for entry in WINDOW_TABLE}

SOURCE_FILES = [
    "data/site.json",
    "data/companies.json",
    "data/evidence.json",
    "data/assets.geo.json",
    "data/physical_checks.json",
    "data/ipo_pipeline.json",
]

QUOTE_RE = re.compile(
    r"(?<![a-z0-9.])(?:listing status|listing check|market price|market cap|share price|"
    r"shareholding and free-float snapshot|lpd price|price inr)(?![a-z0-9])"
)
INTERIM_RE = re.compile(
    r"(?<![a-z0-9.])(?:interim|half[- ]year|semi-annual|first nine months|nine months|"
    r"9m|h1|q[1-4]|quarter|six months|por-1|public ownership report|trading update|"
    r"3 months|three months)(?![a-z0-9])"
)
PRODUCTION_RE = re.compile(
    r"(?<![a-z0-9.])(?:production|output|capacity|capacities|tonnes|tons|tpd|clinker)(?![a-z0-9])"
)
ANNUAL_RE = re.compile(
    r"(?<![a-z0-9.])(?:annual|fy\d{2,4}|full[- ]year|year ended|financial statements|"
    r"formul[aá]rio de refer[eê]ncia|governance report|sustainability report|"
    r"integrated report|10-k)(?![a-z0-9])"
)


def parse_day(value):
    """Parse YYYY-MM-DD (or the date part of an ISO timestamp); None when absent."""
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    if len(text) < 10:
        raise ValueError(f"date {value!r} is not YYYY-MM-DD")
    return date.fromisoformat(text[:10])


def age_days(as_of_date, today):
    """Whole days from an item's own as-of date to the caller's today value.

    The only age function in the repo. Returns None when the item has no date;
    never defaults an undated item to age 0. Negative future dates clamp to 0.
    """
    if isinstance(today, str):
        today = parse_day(today)
    if not isinstance(today, date):
        raise ValueError("today must be a date or YYYY-MM-DD string")
    own = parse_day(as_of_date)
    if own is None:
        return None
    return max(0, (today - own).days)


def band_for_age(age):
    """Age band: 0-30, 31-90, 91-180, over 180; None lands in unknown."""
    if age is None:
        return "unknown"
    if age <= 30:
        return "0-30"
    if age <= 90:
        return "31-90"
    if age <= 180:
        return "91-180"
    return "over 180"


def status_for_age(age, window_days):
    """Past the kind's own refresh window is stale; no date is unknown, never stale."""
    if age is None:
        return "unknown"
    return "stale" if age > window_days else "fresh"


def classify_evidence(row):
    """Return the one refresh-window kind for an evidence row."""
    event = str(row.get("event_type") or "").lower()
    source = str(row.get("source_type") or "").lower()
    category = str(row.get("category") or "").lower()
    title = str(row.get("title_original") or "").lower()
    hay = " | ".join([event, source, category, title])
    if category == "listing and ownership" or QUOTE_RE.search(event):
        return "quote or market cap"
    if INTERIM_RE.search(hay):
        return "interim report"
    if PRODUCTION_RE.search(hay):
        return "production figure"
    if ANNUAL_RE.search(hay):
        return "annual report"
    return "interim report"


def load_sources(root=None):
    """Load the six source data files keyed by their repo-relative path."""
    base = Path(root) if root else ROOT
    docs = {}
    for rel in SOURCE_FILES:
        docs[rel] = json.loads((base / rel).read_text(encoding="utf-8"))
    return docs


def _company_names(docs):
    return {c["id"]: c.get("name") or c["id"] for c in docs["data/companies.json"]["companies"]}


def _make_row(row_id, row_type, company_id, company, title, raw_date, kind, source_url, source_title, today):
    own_date = None
    if raw_date is not None and str(raw_date).strip():
        own_date = str(raw_date).strip()[:10]
    age = age_days(own_date, today)
    window = WINDOW_DAYS[kind]
    return {
        "id": row_id,
        "row_type": row_type,
        "company_id": company_id,
        "company": company,
        "title": title,
        "date": own_date,
        "age_days": age,
        "band": band_for_age(age),
        "kind": kind,
        "window_days": window,
        "status": status_for_age(age, window),
        "source_url": source_url or "",
        "source_title": source_title or company,
    }


def build_rows(docs, today):
    """One aged row for every evidence row, every physical check and every IPO row."""
    names = _company_names(docs)
    rows = []
    for r in docs["data/evidence.json"]["rows"]:
        cid = r.get("company_id") or ""
        name = names.get(cid, cid)
        rows.append(_make_row(
            r["id"], "evidence", cid, name, r.get("event_type") or "",
            r.get("date"), classify_evidence(r), r.get("source_url") or "",
            r.get("source_type") or name, today,
        ))
    checks = docs["data/physical_checks.json"].get("assets") or {}
    for a in docs["data/assets.geo.json"]["assets"]:
        rec = checks.get(a["id"]) or {}
        stac = rec.get("stac") if isinstance(rec.get("stac"), dict) else {}
        own_date = stac.get("window_end") if rec.get("status") == "checked" else None
        cid = a.get("company_id") or ""
        name = names.get(cid, cid)
        rows.append(_make_row(
            "PC:" + a["id"], "physical_check", cid, name, a.get("name") or a["id"],
            own_date, "physical check", a.get("source") or "", "Asset source", today,
        ))
    for r in docs["data/ipo_pipeline.json"].get("rows") or []:
        cid = r.get("became_company_id") or ""
        if cid not in names:
            cid = ""
        company = names.get(cid) if cid else (r.get("company") or "")
        rows.append(_make_row(
            r["id"], "ipo", cid, company, r.get("company") or r["id"],
            r.get("source_date"), "IPO row", r.get("source_url") or "",
            r.get("source_title") or "IPO source", today,
        ))
    return rows


def _status_totals(entries):
    out = {"fresh": 0, "stale": 0, "unknown": 0, "total": len(entries)}
    for e in entries:
        out[e["status"]] = out.get(e["status"], 0) + 1
    return out


def _company_entries(docs, rows):
    out = []
    for c in docs["data/companies.json"]["companies"]:
        cr = [r for r in rows if r["row_type"] == "evidence" and r["company_id"] == c["id"]]
        dates = [r["date"] for r in cr if r["date"]]
        dated = [r for r in cr if r["age_days"] is not None]
        if dated:
            worst = max(dated, key=lambda r: (r["age_days"], r["id"]))
        elif cr:
            worst = cr[0]
        else:
            worst = None
        statuses = {r["status"] for r in cr}
        if "stale" in statuses:
            status = "stale"
        elif "unknown" in statuses or not cr:
            status = "unknown"
        else:
            status = "fresh"
        out.append({
            "id": c["id"],
            "name": c.get("name") or c["id"],
            "newest_date": max(dates) if dates else None,
            "oldest_date": min(dates) if dates else None,
            "worst_age_days": worst["age_days"] if worst else None,
            "window_kind": worst["kind"] if worst else None,
            "window_days": worst["window_days"] if worst else None,
            "status": status,
            "worst_row_id": worst["id"] if worst else None,
            "row_count": len(cr),
        })
    return out


def _asset_entries(docs, rows):
    by_id = {r["id"]: r for r in rows if r["row_type"] == "physical_check"}
    out = []
    for a in docs["data/assets.geo.json"]["assets"]:
        r = by_id["PC:" + a["id"]]
        out.append({
            "id": a["id"],
            "name": a.get("name") or a["id"],
            "company_id": a.get("company_id") or "",
            "company": r["company"],
            "newest_date": r["date"],
            "oldest_date": r["date"],
            "worst_age_days": r["age_days"],
            "window_kind": r["kind"],
            "window_days": r["window_days"],
            "status": r["status"],
            "worst_row_id": r["id"],
            "row_count": 1,
        })
    return out


def compute_scenario(docs, today):
    """Compute one complete freshness scenario for an explicit today value."""
    if isinstance(today, str):
        today = parse_day(today)
    if not isinstance(today, date):
        raise ValueError("today must be a date or YYYY-MM-DD string")
    today_str = today.isoformat()
    rows = build_rows(docs, today)
    companies = _company_entries(docs, rows)
    assets = _asset_entries(docs, rows)
    bands_counts = {key: sum(1 for r in rows if r["band"] == key) for key in BAND_KEYS}
    status_counts = {key: sum(1 for r in rows if r["status"] == key) for key in STATUS_KEYS}
    summary = {
        "today": today_str,
        "total_rows": len(rows),
        "bands": bands_counts,
        "status": status_counts,
        "entries": {
            "companies": _status_totals(companies),
            "assets": _status_totals(assets),
        },
    }
    bands = [
        {"key": key, "label": BAND_LABELS[key], "count": bands_counts[key]}
        for key in BAND_KEYS
    ]
    return {
        "today": today_str,
        "bands": bands,
        "summary": summary,
        "companies": companies,
        "assets": assets,
        "rows": rows,
    }


def build_document(docs, today, pinned_today=None):
    """Build data/freshness.json content for the caller's today and pinned date."""
    scenario = compute_scenario(docs, today)
    doc = {
        "schema": SCHEMA,
        "today": scenario["today"],
        "as_of": scenario["today"],
        "oldest_limit": OLDEST_LIMIT,
        "window_table": [dict(entry) for entry in WINDOW_TABLE],
        "bands": scenario["bands"],
        "summary": scenario["summary"],
        "companies": scenario["companies"],
        "assets": scenario["assets"],
        "rows": scenario["rows"],
    }
    pinned_value = pinned_today if pinned_today is not None else PINNED_TODAY
    pinned = compute_scenario(docs, pinned_value)
    doc["pinned"] = {
        "today": pinned["today"],
        "bands": pinned["bands"],
        "summary": pinned["summary"],
        "companies": pinned["companies"],
        "assets": pinned["assets"],
        "rows": pinned["rows"],
    }
    return doc


def encode_json(doc):
    return json.dumps(doc, ensure_ascii=False, indent=2) + "\n"
