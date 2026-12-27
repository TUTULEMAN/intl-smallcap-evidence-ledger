#!/usr/bin/env python3
"""Validate data/ipo_pipeline.json and prove the checker catches bad rows.

Each pipeline row must name the company, a country that already exists in
data/companies.json, the exchange it will list on, the size or raise as the
filing states it, a filing date, and a primary source link with the date that
source published it. Dates must parse and must not be in the future. The
size_value field must parse as a positive number or a low-high range, and each
number must appear in size_text. A row with no source, no date, a bad country,
a future date or an unparseable value fails with its exact data path.

By default the script also plants each bad-row defect, requires checker exit 1
and the expected FAIL line, restores the file byte-for-byte and prints the
matching sha256.

Run: python3 scripts/check_ipo_pipeline.py [--check-only]
Exit 0 = every row passes and every mutation proof passes. Exit 1 = at least
one failure with its exact data path.
"""
import argparse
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
        passes.append(f"PASS {rid or ('rows[' + str(i) + ']')}: {row.get('company')} | {country} | {row.get('exchange')} | {row.get('size_value')} {row.get('size_unit')} | filing {row.get('filing_date')} | source {row.get('source_date')}")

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
        except Exception as e:  # noqa: BLE001
            print(f"FAIL: {DATA_REL}: mutation proof: {e}")
            print("check_ipo_pipeline.py: FAIL (mutation proof did not hold)")
            return 1

    proof_note = "" if args.check_only else f", {len(proofs)} mutation proofs with byte-equal restore"
    print(
        f"check_ipo_pipeline.py: PASS ({len(rows)} rows, {len({r.get('company') for r in rows if isinstance(r, dict)})} companies, "
        f"{country_count} countries; sources, source dates, filing dates, countries and size values checked{proof_note})"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
