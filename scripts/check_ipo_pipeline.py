#!/usr/bin/env python3
"""Validate data/ipo_pipeline.json and prove the checker catches bad rows.

Each pipeline row must name the company, a country that already exists in
data/companies.json, the exchange it will list on, the size or raise as the
filing states it, a filing date, a primary source link with the date that
source published it, and a staleness value (open or lapsed). Dates must parse
and must not be in the future. The size_value field must parse as a positive
number or a low-high range, and each number must appear in size_text.

Approval rows must state the approval date, the rule the source gives for its
expiry, the expiry date that rule produces (null only when the source states no
expiry period) and a row copy that shows the approval date and expiry. For the
six-month rule the checker recomputes approval_expiry as six calendar months
after approval_date. Every row carries scheduled_listing_date: the date the
source gives for the scheduled listing, or null when the source states none.
A row with a scheduled listing date after the as-of date is waiting for a known
day and must be open, not lapsed. A row whose watch as-of date is on or after
its own expiry must be lapsed unless it is waiting for a future scheduled
listing date; the checker fails when such a row still shows as open, when a
future scheduled listing date is marked lapsed, or when a scheduled listing
date on or before the as-of date still shows as open. A row with no source, no
date, a bad country, a future date, an unparseable value or a wrong staleness
fails with its exact data path.

By default the script also plants each bad-row defect, requires checker exit 1
and the expected FAIL line, restores the file byte-for-byte and prints the
matching sha256.

Run: python3 scripts/check_ipo_pipeline.py [--check-only]
Exit 0 = every row passes and every mutation proof passes. Exit 1 = at least
one failure with its exact data path.
"""
import argparse
import calendar
import hashlib
import json
import re
import subprocess
import sys
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_REL = "data/ipo_pipeline.json"
DATA_PATH = ROOT / DATA_REL
COMPANIES_PATH = ROOT / "data" / "companies.json"
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
SIZE_RE = re.compile(r"^\d+(?:\.\d+)?(?:-\d+(?:\.\d+)?)?$")
PLACEHOLDER_RE = re.compile(r"\b(TBD|TODO|placeholder|lorem ipsum|example\.com|xxx)\b", re.I)
REQUIRED_TEXT = (
    "id", "company", "country", "exchange", "status", "size_text", "size_unit",
    "source_title", "source_type", "source_url",
)
APPROVAL_RULES = ("six_months_from_board_resolution", "no_expiry_stated")


def load_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def file_sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def parse_iso(value):
    if not isinstance(value, str) or not DATE_RE.fullmatch(value.strip()):
        return None
    try:
        return date.fromisoformat(value.strip())
    except ValueError:
        return None


def add_months(d, months):
    """Return the calendar date that many months after d, clamping the day."""
    year = d.year + (d.month - 1 + months) // 12
    month = (d.month - 1 + months) % 12 + 1
    day = min(d.day, calendar.monthrange(year, month)[1])
    return date(year, month, day)


def parse_size_value(value):
    """Return (decimal_parts, error) for a positive number or low-high range."""
    if not isinstance(value, str) or not value.strip():
        return None, "size_value missing"
    raw = value.strip()
    if not SIZE_RE.fullmatch(raw):
        return None, f"size_value {raw!r} does not parse as a positive number or low-high range"
    try:
        parts = [Decimal(part) for part in raw.split("-")]
    except InvalidOperation:
        return None, f"size_value {raw!r} does not parse as a number"
    if any(part <= 0 for part in parts):
        return None, f"size_value {raw!r} must be greater than zero"
    if len(parts) == 2 and parts[0] > parts[1]:
        return None, f"size_value range {raw!r} has low above high"
    return parts, None


def validate_rows():
    """Return (passes, failures, rows, country_count)."""
    failures = []
    passes = []

    def fail(path, message):
        failures.append(f"FAIL: {path}: {message}")

    try:
        doc = load_json(DATA_PATH)
    except Exception as e:  # noqa: BLE001
        return [], [f"FAIL: {DATA_REL}: cannot parse JSON: {e}"], [], 0
    try:
        companies = load_json(COMPANIES_PATH)["companies"]
        existing_countries = sorted({str(c.get("country") or "").strip() for c in companies if str(c.get("country") or "").strip()})
    except Exception as e:  # noqa: BLE001
        return [], [f"FAIL: data/companies.json: cannot read existing country list: {e}"], [], 0

    if not isinstance(doc, dict):
        return [], [f"FAIL: {DATA_REL}: root must be a JSON object"], [], 0
    if not isinstance(doc.get("note"), str) or not doc["note"].strip():
        fail(DATA_REL, "note missing (expected a plain-word note describing the watch)")
    if not isinstance(doc.get("as_of"), str) or not parse_iso(doc.get("as_of")):
        fail(DATA_REL, f"as_of {doc.get('as_of')!r} is not a valid YYYY-MM-DD date")
    rows = doc.get("rows")
    if not isinstance(rows, list) or not rows:
        fail(DATA_REL, "rows missing or empty (expected a non-empty array)")
        return passes, failures, [], 0

    today = date.today()
    as_of_date = parse_iso(doc.get("as_of")) or today
    cutoff = min(today, as_of_date)
    if as_of_date > today:
        fail(DATA_REL, f"as_of {as_of_date.isoformat()} is a future date (after today {today.isoformat()})")

    seen_ids = set()
    seen_sources = {}
    pipeline_countries = []
    for i, row in enumerate(rows):
        path = f"{DATA_REL}:rows[{i}]"
        if not isinstance(row, dict):
            fail(path, "row is not an object")
            continue
        for key in REQUIRED_TEXT:
            val = row.get(key)
            if not isinstance(val, str) or not val.strip():
                if key == "source_url":
                    fail(path, "source_url missing (a row with no primary source is not added)")
                elif key == "source_title":
                    fail(path, "source_title missing (every source must name the document it cites)")
                else:
                    fail(path, f"{key} missing")
        for key in ("id", "company", "country", "exchange", "status", "size_text", "size_unit", "source_title", "source_type", "source_url"):
            val = row.get(key)
            if isinstance(val, str):
                m = PLACEHOLDER_RE.search(val)
                if m:
                    fail(path, f"{key} contains placeholder text {m.group(0)!r}")
        rid = row.get("id") if isinstance(row.get("id"), str) else ""
        if rid.strip():
            if rid in seen_ids:
                fail(path, f"duplicate row id {rid!r}")
            seen_ids.add(rid)

        country = row.get("country")
        if isinstance(country, str) and country.strip():
            if country not in existing_countries:
                fail(path, f"country {country!r} is not in the existing country list (data/companies.json)")
            elif country not in pipeline_countries:
                pipeline_countries.append(country)

        for field in ("filing_date", "source_date"):
            raw = row.get(field)
            if not isinstance(raw, str) or not raw.strip():
                if field == "filing_date":
                    fail(path, "filing_date missing (a row with no date is not added)")
                else:
                    fail(path, "source_date missing (a row with no source date is not added)")
                continue
            d = parse_iso(raw)
            if d is None:
                fail(path, f"{field} {raw!r} does not parse as YYYY-MM-DD")
                continue
            if d > cutoff:
                fail(path, f"{field} {raw} is a future date (after {cutoff.isoformat()})")

        source_url = row.get("source_url")
        if isinstance(source_url, str) and source_url.strip():
            if not source_url.startswith("https://"):
                fail(path, f"source_url {source_url!r} is not an https primary source link")
            elif source_url in seen_sources:
                fail(path, f"source_url duplicates row {seen_sources[source_url]}")
            else:
                seen_sources[source_url] = rid or f"rows[{i}]"

        scheduled_listing = None
        if "scheduled_listing_date" not in row:
            fail(path, "scheduled_listing_date missing (use null only when the source states no scheduled listing date)")
        else:
            raw_sched = row.get("scheduled_listing_date")
            if raw_sched is not None:
                if not isinstance(raw_sched, str) or not raw_sched.strip():
                    fail(path, f"scheduled_listing_date {raw_sched!r} must be YYYY-MM-DD or null when the source states no scheduled listing date")
                else:
                    sched = parse_iso(raw_sched)
                    if sched is None:
                        fail(path, f"scheduled_listing_date {raw_sched!r} does not parse as YYYY-MM-DD")
                    else:
                        scheduled_listing = sched
                        fd = parse_iso(row.get("filing_date")) if isinstance(row.get("filing_date"), str) else None
                        if fd is not None and sched <= fd:
                            fail(path, f"scheduled_listing_date {raw_sched} must be after filing_date {fd.isoformat()}")

        status_val = row.get("status") if isinstance(row.get("status"), str) else ""
        status_low = status_val.strip().lower()
        is_approval = status_low.startswith("approved")
        is_filing = status_low.startswith("filed")
        approval_date = None
        approval_expiry = None
        if is_approval:
            raw_ad = row.get("approval_date")
            if not isinstance(raw_ad, str) or not raw_ad.strip():
                fail(path, "approval_date missing (an approval row needs the approval date named by the source)")
            else:
                ad = parse_iso(raw_ad)
                if ad is None:
                    fail(path, f"approval_date {raw_ad!r} does not parse as YYYY-MM-DD")
                else:
                    approval_date = ad
                    if ad > cutoff:
                        fail(path, f"approval_date {raw_ad} is a future date (after {cutoff.isoformat()})")
                    src_d = parse_iso(row.get("source_date")) if isinstance(row.get("source_date"), str) else None
                    if src_d is not None and ad > src_d:
                        fail(path, f"approval_date {raw_ad} is after source_date {row.get('source_date')}")
            rule = row.get("approval_rule")
            if rule not in APPROVAL_RULES:
                fail(path, f"approval_rule {rule!r} must be six_months_from_board_resolution or no_expiry_stated (the rule the source gives)")
            if "approval_expiry" not in row:
                fail(path, "approval_expiry missing (use null only when the source states no expiry period)")
            else:
                raw_exp = row.get("approval_expiry")
                if raw_exp is None:
                    if rule == "six_months_from_board_resolution":
                        fail(path, "approval_expiry missing (the six-month rule needs the expiry date it produces)")
                else:
                    exp = parse_iso(raw_exp)
                    if exp is None:
                        fail(path, f"approval_expiry {raw_exp!r} does not parse as YYYY-MM-DD")
                    else:
                        approval_expiry = exp
                        if approval_date is not None and scheduled_listing is not None and scheduled_listing <= approval_date:
                            fail(path, f"scheduled_listing_date {scheduled_listing.isoformat()} must be after approval_date {approval_date.isoformat()}")
                        if approval_date is not None and exp <= approval_date:
                            fail(path, f"approval_expiry {raw_exp} must be after approval_date {approval_date.isoformat()}")
                        if rule == "six_months_from_board_resolution" and approval_date is not None:
                            expected_exp = add_months(approval_date, 6)
                            if exp != expected_exp:
                                fail(path, f"approval_expiry {raw_exp} must equal {expected_exp.isoformat()} (six months from approval_date {approval_date.isoformat()})")
                        if rule == "no_expiry_stated":
                            fail(path, f"approval_expiry {raw_exp!r} is set but approval_rule says the source states no expiry period")
            note = row.get("approval_note")
            if not isinstance(note, str) or not note.strip():
                fail(path, "approval_note missing (the row copy must show the approval date and expiry, or say the source states none)")
            else:
                m = PLACEHOLDER_RE.search(note)
                if m:
                    fail(path, f"approval_note contains placeholder text {m.group(0)!r}")
                if approval_date is not None and approval_date.isoformat() not in note:
                    fail(path, f"approval_note does not show approval_date {approval_date.isoformat()}")
                if approval_expiry is not None and approval_expiry.isoformat() not in note:
                    fail(path, f"approval_note does not show approval_expiry {approval_expiry.isoformat()}")
                if rule == "no_expiry_stated" and "no expiry period" not in note.lower():
                    fail(path, "approval_note must say the source states no expiry period")
                if scheduled_listing is not None and scheduled_listing.isoformat() not in note:
                    fail(path, f"approval_note does not show scheduled_listing_date {scheduled_listing.isoformat()}")
                if scheduled_listing is None and rule == "no_expiry_stated" and "no scheduled listing date" not in note.lower():
                    fail(path, "approval_note must say the source states no scheduled listing date when scheduled_listing_date is null")
        elif is_filing:
            for key in ("approval_date", "approval_expiry", "approval_note", "approval_rule"):
                val = row.get(key)
                if val not in (None, ""):
                    fail(path, f"{key} must be empty for a filed row (the source states a filing, not an approval)")
        else:
            fail(path, f"status {status_val!r} must start with Filed or Approved (so approval fields and staleness can be checked)")

        staleness = row.get("staleness")
        if not isinstance(staleness, str) or not staleness.strip():
            fail(path, "staleness missing (expected open or lapsed)")
            staleness = None
        elif staleness not in ("open", "lapsed"):
            fail(path, f"staleness {staleness!r} must be open or lapsed")
            staleness = None
        waiting = scheduled_listing is not None and scheduled_listing > as_of_date
        if waiting and staleness == "lapsed":
            fail(path, f"staleness is lapsed but scheduled_listing_date {scheduled_listing.isoformat()} is after as_of {as_of_date.isoformat()} (a row waiting for a known listing day is open)")
        if scheduled_listing is not None and scheduled_listing <= as_of_date and staleness == "open":
            fail(path, f"scheduled_listing_date {scheduled_listing.isoformat()} is on or before as_of {as_of_date.isoformat()} and the row still shows as open")
        if staleness == "open" and approval_expiry is not None and as_of_date >= approval_expiry and not waiting:
            fail(path, f"staleness is open but the row is dated on or after its own expiry and still shows as open (as_of {as_of_date.isoformat()} >= approval_expiry {approval_expiry.isoformat()})")
        if staleness == "lapsed" and approval_expiry is not None and as_of_date < approval_expiry:
            fail(path, f"staleness is lapsed but as_of {as_of_date.isoformat()} is before approval_expiry {approval_expiry.isoformat()}")
        if staleness == "lapsed" and approval_expiry is None:
            fail(path, f"staleness is lapsed but the row has no approval_expiry on or before as_of {as_of_date.isoformat()}")

        parts, size_err = parse_size_value(row.get("size_value"))
        if size_err:
            fail(path, size_err)
        else:
            size_text = str(row.get("size_text") or "")
            if not re.search(r"\d", size_text):
                fail(path, "size_text contains no figure stated as filed")
            else:
                flat = re.sub(r"[\s,]", "", size_text)
                for part in parts:
                    raw_part = str(row.get("size_value")).strip().split("-")[0 if part == parts[0] else 1]
                    if raw_part not in flat:
                        fail(path, f"size_value {raw_part!r} is not shown in size_text")
            size_unit = row.get("size_unit")
            if isinstance(size_unit, str) and size_unit.strip() and size_unit.strip().lower() not in str(row.get("size_text") or "").lower():
                # Units such as "INR million" may appear as "₹5,300.00 million"; require the unit word "million" at least.
                unit_words = [w for w in re.findall(r"[A-Za-z]+", size_unit) if len(w) >= 3]
                if unit_words and not any(w.lower() in str(row.get("size_text") or "").lower() for w in unit_words):
                    fail(path, f"size_unit {size_unit!r} is not named in size_text")
        if i == 0 and failures:
            pass
        approval_txt = (
            f" | approval {row.get('approval_date')} expiry {row.get('approval_expiry') or 'not stated'} scheduled listing {row.get('scheduled_listing_date') or 'not stated'} ({row.get('staleness')})"
            if is_approval else f" | staleness {row.get('staleness')}"
        )
        passes.append(f"PASS {rid or ('rows[' + str(i) + ']')}: {row.get('company')} | {country} | {row.get('exchange')} | {row.get('size_value')} {row.get('size_unit')} | filing {row.get('filing_date')} | source {row.get('source_date')}{approval_txt}")

    rule_note = doc.get("approval_rule_note")
    rule_title = doc.get("approval_rule_source_title")
    rule_url = doc.get("approval_rule_source_url")
    if not isinstance(rule_note, str) or "six months" not in rule_note.lower() or "lapses" not in rule_note.lower():
        fail(DATA_REL, "approval_rule_note missing the expiry rule (expected the sighted note above the table: the approval lapses if the offering and listing are not completed within six months)")
    if not isinstance(rule_title, str) or not rule_title.strip():
        fail(DATA_REL, "approval_rule_source_title missing (the expiry rule note needs a named source)")
    if not isinstance(rule_url, str) or not rule_url.startswith("https://"):
        fail(DATA_REL, "approval_rule_source_url missing (the expiry rule note needs an https primary source link)")
    elif rule_url not in seen_sources:
        fail(DATA_REL, f"approval_rule_source_url {rule_url!r} is not cited by any row (the rule note must link a primary source already cited)")

    if not failures:
        passes.insert(0, f"PASS countries: {len(pipeline_countries)} pipeline countries are in the existing list of {len(existing_countries)} countries")
    return passes, failures, rows, len(pipeline_countries)


def run_check_only():
    return subprocess.run(
        [sys.executable, str(Path(__file__).resolve()), "--check-only"],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )


def mutation_proof(name, mutate, expected_line_part, proofs):
    original = DATA_PATH.read_bytes()
    before = hashlib.sha256(original).hexdigest()
    data = json.loads(original.decode("utf-8"))
    mutate(data)
    mutated = (json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    if mutated == original:
        raise RuntimeError(f"mutation {name} did not change bytes")
    proc = None
    try:
        DATA_PATH.write_bytes(mutated)
        proc = run_check_only()
    finally:
        DATA_PATH.write_bytes(original)
    after = hashlib.sha256(DATA_PATH.read_bytes()).hexdigest()
    if before != after:
        raise RuntimeError(f"mutation {name} restore is not byte-equal: {before} != {after}")
    output = (proc.stdout or "") + (proc.stderr or "")
    lines = [ln for ln in output.splitlines() if ln.startswith("FAIL: ")]
    expected_lines = [ln for ln in lines if expected_line_part in ln]
    if proc.returncode != 1:
        raise RuntimeError(f"mutation {name} expected checker exit 1, actual {proc.returncode}; output={output[:400]}")
    if not expected_lines:
        raise RuntimeError(f"mutation {name} expected failure containing {expected_line_part!r}, actual FAIL lines: {lines[:8]}")
    print(f"PROOF {name}: checker exit {proc.returncode}; red line: {expected_lines[0]}")
    print(f"PROOF {name}: restored {DATA_REL} byte-equal sha256={after}")
    proofs.append(name)


def mutate_no_source(data):
    data["rows"][0].pop("source_url", None)


def mutate_no_filing_date(data):
    data["rows"][0]["filing_date"] = ""


def mutate_no_source_date(data):
    data["rows"][0]["source_date"] = ""


def mutate_future_date(data):
    data["rows"][0]["filing_date"] = "2027-01-01"


def mutate_bad_country(data):
    data["rows"][0]["country"] = "Atlantis"


def mutate_bad_value(data):
    data["rows"][0]["size_value"] = "about five hundred"


def mutate_open_after_expiry(data):
    as_of = parse_iso(data.get("as_of"))
    for row in data.get("rows", []):
        exp = parse_iso(row.get("approval_expiry")) if isinstance(row, dict) else None
        if exp is not None and as_of is not None and exp <= as_of:
            row["staleness"] = "open"
            return
    raise RuntimeError("no row has an approval_expiry on or before as_of to mutate")


def mutate_scheduled_listing_past(data):
    as_of = data.get("as_of")
    for row in data.get("rows", []):
        if isinstance(row, dict) and isinstance(row.get("scheduled_listing_date"), str) and row["scheduled_listing_date"] > str(as_of):
            old = row["scheduled_listing_date"]
            row["scheduled_listing_date"] = as_of
            if isinstance(row.get("approval_note"), str):
                row["approval_note"] = row["approval_note"].replace(old, str(as_of))
            return
    raise RuntimeError("no row has a future scheduled_listing_date to mutate")


def mutate_lapsed_with_future_listing(data):
    for row in data.get("rows", []):
        if isinstance(row, dict) and row.get("staleness") == "lapsed":
            row["scheduled_listing_date"] = "2027-01-15"
            if isinstance(row.get("approval_note"), str) and "2027-01-15" not in row["approval_note"]:
                row["approval_note"] = row["approval_note"].rstrip() + " Scheduled listing date 2027-01-15."
            return
    raise RuntimeError("no lapsed row to mutate")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check-only", action="store_true", help="run row checks without mutation proofs")
    args = ap.parse_args()

    passes, failures, rows, country_count = validate_rows()
    proofs = []
    if failures:
        for line in failures:
            print(line)
        print(f"check_ipo_pipeline.py: FAIL ({len(failures)} problem(s) in {DATA_REL})")
        return 1
    for line in passes:
        print(line)

    if not args.check_only:
        try:
            mutation_proof("no source", mutate_no_source, "source_url missing", proofs)
            mutation_proof("no filing date", mutate_no_filing_date, "filing_date missing", proofs)
            mutation_proof("no source date", mutate_no_source_date, "source_date missing", proofs)
            mutation_proof("future date", mutate_future_date, "future date", proofs)
            mutation_proof("country not in existing list", mutate_bad_country, "not in the existing country list", proofs)
            mutation_proof("unparseable size value", mutate_bad_value, "does not parse", proofs)
            mutation_proof("expiry on or before as_of still open", mutate_open_after_expiry, "dated on or after its own expiry and still shows as open", proofs)
            mutation_proof("scheduled listing date on or before as_of still open", mutate_scheduled_listing_past, "scheduled_listing_date 2026-12-27 is on or before as_of 2026-12-27 and the row still shows as open", proofs)
            mutation_proof("lapsed row with future scheduled listing date", mutate_lapsed_with_future_listing, "staleness is lapsed but scheduled_listing_date 2027-01-15 is after as_of 2026-12-27", proofs)
        except Exception as e:  # noqa: BLE001
            print(f"FAIL: {DATA_REL}: mutation proof: {e}")
            print("check_ipo_pipeline.py: FAIL (mutation proof did not hold)")
            return 1

    proof_note = "" if args.check_only else f", {len(proofs)} mutation proofs with byte-equal restore"
    print(
        f"check_ipo_pipeline.py: PASS ({len(rows)} rows, {len({r.get('company') for r in rows if isinstance(r, dict)})} companies, "
        f"{country_count} countries; sources, source dates, filing dates, countries, size values, approval dates, expiry rules, scheduled listing dates and staleness checked{proof_note})"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
