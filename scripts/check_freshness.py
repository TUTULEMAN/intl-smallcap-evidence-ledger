#!/usr/bin/env python3
"""Freshness gate for Smallcap Codex.

Default mode validates the committed freshness files without a clock:
  * the hand-computed fixture boundaries,
  * the one refresh window table in scripts/freshness_logic.py against
    data/freshness.json,
  * data/freshness.json against a recomputation from source data at its own
    stored today value: bands, statuses, window table, per-company and
    per-asset entries and every aged row,
  * the pinned no-stale scenario and the named nothing-stale sentence in
    data/site.json.

It then runs four mutation proofs, each red then restored byte-for-byte:
  1. a fixture row with a known date moved into the wrong band,
  2. a window table entry changed without regenerating data/freshness.json,
  3. a stale row deleted from the served data/freshness.json,
  4. the nothing-stale sentence removed from data/site.json.

`--today YYYY-MM-DD` runs the same computation for the run date (used by the
weekly workflow): it prints band/status counts and the named stale threshold,
exits 1 when the stale count is above the threshold, and never writes a data
file. The gate value is DEFAULT_THRESHOLD (40); the optional --threshold flag
exists for tests only and is never passed by the workflow.

Run: python3 scripts/check_freshness.py
     python3 scripts/check_freshness.py --check-only
     python3 scripts/check_freshness.py --today 2026-12-27
"""
import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS_DIR))
import freshness_logic as fl  # noqa: E402

FRESHNESS_REL = "data/freshness.json"
SITE_REL = "data/site.json"
FIXTURE_REL = "tests/fixtures/freshness_fixture.json"
LOGIC_REL = "scripts/freshness_logic.py"
DEFAULT_THRESHOLD = 40
FIXTURE_TODAY = "2026-12-27"

# Hand-computed expected values for the fixture at today=2026-12-27. The check
# computes age/band/status from the fixture row date with the shared age
# function and compares that computed result with these hand values; a count
# merely existing is not accepted.
HAND_FIXTURE = [
    {"id": "F1", "date": "2026-11-27", "kind": "quote or market cap", "age_days": 30, "band": "0-30", "window_days": 30, "status": "fresh"},
    {"id": "F2", "date": "2026-11-26", "kind": "quote or market cap", "age_days": 31, "band": "31-90", "window_days": 30, "status": "stale"},
    {"id": "F3", "date": "2026-09-28", "kind": "interim report", "age_days": 90, "band": "31-90", "window_days": 180, "status": "fresh"},
    {"id": "F4", "date": "2026-09-27", "kind": "interim report", "age_days": 91, "band": "91-180", "window_days": 180, "status": "fresh"},
    {"id": "F5", "date": "2025-12-27", "kind": "annual report", "age_days": 365, "band": "over 180", "window_days": 365, "status": "fresh"},
    {"id": "F6", "date": "2025-12-26", "kind": "annual report", "age_days": 366, "band": "over 180", "window_days": 365, "status": "stale"},
    {"id": "F7", "date": "2026-06-30", "kind": "production figure", "age_days": 180, "band": "91-180", "window_days": 180, "status": "fresh"},
    {"id": "F8", "date": "2026-06-29", "kind": "IPO row", "age_days": 181, "band": "over 180", "window_days": 180, "status": "stale"},
    {"id": "F9", "date": None, "kind": "physical check", "age_days": None, "band": "unknown", "window_days": 90, "status": "unknown"},
    {"id": "F10", "date": "2026-06-30", "kind": "IPO row", "age_days": 180, "band": "91-180", "window_days": 180, "status": "fresh"},
    {"id": "F11", "date": "2026-09-27", "kind": "physical check", "age_days": 91, "band": "91-180", "window_days": 90, "status": "stale"},
    {"id": "F12", "date": "2026-09-28", "kind": "physical check", "age_days": 90, "band": "31-90", "window_days": 90, "status": "fresh"},
]


def encode(doc):
    return (json.dumps(doc, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def fail(failures, rel, field, message):
    failures.append(f"FAIL: {rel} field {field}: {message}")


def load_json(rel, failures):
    try:
        return json.loads((ROOT / rel).read_text(encoding="utf-8"))
    except FileNotFoundError:
        fail(failures, rel, "file", "file missing")
    except Exception as exc:  # noqa: BLE001
        fail(failures, rel, "json", f"cannot parse: {exc}")
    return None


def validate_fixture(failures):
    fixture = load_json(FIXTURE_REL, failures)
    if not isinstance(fixture, dict):
        if fixture is not None:
            fail(failures, FIXTURE_REL, "file", "expected a JSON object")
        return False
    today_raw = fixture.get("today")
    if today_raw != FIXTURE_TODAY:
        fail(failures, FIXTURE_REL, "today", f"expected fixed fixture today {FIXTURE_TODAY!r}, actual {today_raw!r}")
        return False
    rows = fixture.get("rows")
    if not isinstance(rows, list):
        fail(failures, FIXTURE_REL, "rows", "expected a list of hand-computed rows")
        return False
    by_id = {}
    for row in rows:
        if isinstance(row, dict) and row.get("id"):
            by_id[str(row["id"])] = row
    ok = True
    for hand in HAND_FIXTURE:
        rid = hand["id"]
        row = by_id.get(rid)
        if not isinstance(row, dict):
            fail(failures, FIXTURE_REL, f"rows[id={rid}]", "missing hand-computed fixture row")
            ok = False
            continue
        for field in ("date", "kind", "age_days", "band", "window_days", "status"):
            if row.get(field) != hand[field]:
                fail(failures, FIXTURE_REL, f"rows[id={rid}].{field}",
                     f"stored hand value expected {hand[field]!r}, actual {row.get(field)!r}")
                ok = False
        kind = row.get("kind")
        window = fl.WINDOW_DAYS.get(kind)
        if window is None:
            fail(failures, FIXTURE_REL, f"rows[id={rid}].kind",
                 f"kind {kind!r} is not in scripts/freshness_logic.py WINDOW_TABLE")
            ok = False
            continue
        try:
            computed_age = fl.age_days(row.get("date"), FIXTURE_TODAY)
        except Exception as exc:  # noqa: BLE001
            fail(failures, FIXTURE_REL, f"rows[id={rid}].date", f"cannot compute fixture age: {exc}")
            ok = False
            continue
        computed = {
            "age_days": computed_age,
            "band": fl.band_for_age(computed_age),
            "window_days": window,
            "status": fl.status_for_age(computed_age, window),
        }
        for field in ("age_days", "band", "window_days", "status"):
            if computed[field] != hand[field]:
                fail(failures, FIXTURE_REL, f"rows[id={rid}].{field}",
                     f"hand-computed expected {hand[field]!r} for date {row.get('date')!r} kind {kind!r}, "
                     f"computed {computed[field]!r}")
                ok = False
    return ok


def compare_scenario(failures, rel, prefix, actual, expected):
    if not isinstance(actual, dict):
        fail(failures, rel, prefix or "scenario", "expected a freshness scenario object")
        return

    def p(name):
        return f"{prefix}.{name}" if prefix else name

    if "bands" in expected:
        act_bands = actual.get("bands")
        exp_bands = expected.get("bands")
        if not isinstance(act_bands, list):
            fail(failures, rel, p("bands"), "expected a list of five band objects")
        else:
            for idx, exp in enumerate(exp_bands):
                act = act_bands[idx] if idx < len(act_bands) and isinstance(act_bands[idx], dict) else {}
                for field in ("key", "label", "count"):
                    if act.get(field) != exp.get(field):
                        fail(failures, rel, p(f"bands[{idx}].{field}"),
                             f"expected {exp.get(field)!r}, actual {act.get(field)!r}")
            if len(act_bands) != len(exp_bands):
                fail(failures, rel, p("bands.length"),
                     f"expected {len(exp_bands)} bands, actual {len(act_bands)}")
    if "summary" in expected:
        act_sum = actual.get("summary") if isinstance(actual.get("summary"), dict) else {}
        exp_sum = expected.get("summary") or {}
        for field in ("today", "total_rows"):
            if act_sum.get(field) != exp_sum.get(field):
                fail(failures, rel, p(f"summary.{field}"),
                     f"expected {exp_sum.get(field)!r}, actual {act_sum.get(field)!r}")
        for key in fl.BAND_KEYS:
            expr = (exp_sum.get("bands") or {}).get(key)
            actv = (act_sum.get("bands") or {}).get(key)
            if actv != expr:
                fail(failures, rel, p(f"summary.bands.{key}"),
                     f"expected {expr!r}, actual {actv!r}")
        for key in fl.STATUS_KEYS:
            expr = (exp_sum.get("status") or {}).get(key)
            actv = (act_sum.get("status") or {}).get(key)
            if actv != expr:
                fail(failures, rel, p(f"summary.status.{key}"),
                     f"expected {expr!r}, actual {actv!r}")
        for category in ("companies", "assets"):
            exp_e = (exp_sum.get("entries") or {}).get(category) or {}
            act_e = (act_sum.get("entries") or {}).get(category) or {}
            for key in ("total", "fresh", "stale", "unknown"):
                if act_e.get(key) != exp_e.get(key):
                    fail(failures, rel, p(f"summary.entries.{category}.{key}"),
                         f"expected {exp_e.get(key)!r}, actual {act_e.get(key)!r}")
    if "rows" in expected:
        exp_rows = {r["id"]: r for r in expected.get("rows") or []}
        act_rows_list = actual.get("rows")
        if not isinstance(act_rows_list, list):
            fail(failures, rel, p("rows"), "expected a list of aged rows")
            act_rows_list = []
        act_rows = {}
        for row in act_rows_list:
            if isinstance(row, dict) and row.get("id"):
                act_rows[str(row["id"])] = row
        if len(act_rows_list) != len(exp_rows):
            fail(failures, rel, p("rows.length"),
                 f"expected {len(exp_rows)} rows, actual {len(act_rows_list)}")
        fields = ("row_type", "company_id", "company", "title", "date", "age_days", "band",
                  "kind", "window_days", "status", "source_url", "source_title")
        for rid in sorted(exp_rows):
            exp = exp_rows[rid]
            act = act_rows.get(rid)
            if not isinstance(act, dict):
                fail(failures, rel, p(f"rows[id={rid}]"),
                     f"expected row present with date={exp.get('date')!r} band={exp.get('band')!r} "
                     f"status={exp.get('status')!r}, actual missing")
                continue
            for field in fields:
                if act.get(field) != exp.get(field):
                    fail(failures, rel, p(f"rows[id={rid}].{field}"),
                         f"expected {exp.get(field)!r}, actual {act.get(field)!r}")
        for rid in sorted(set(act_rows) - set(exp_rows)):
            fail(failures, rel, p(f"rows[id={rid}]"),
                 "unexpected row not produced from committed source data")
    for key, label in (("companies", "company"), ("assets", "asset")):
        if key not in expected:
            continue
        exp_entries = {e["id"]: e for e in expected.get(key) or []}
        act_list = actual.get(key)
        if not isinstance(act_list, list):
            fail(failures, rel, p(key), f"expected one entry per {label}")
            act_list = []
        act_entries = {}
        for entry in act_list:
            if isinstance(entry, dict) and entry.get("id"):
                act_entries[str(entry["id"])] = entry
        if len(act_list) != len(exp_entries):
            fail(failures, rel, p(f"{key}.length"),
                 f"expected {len(exp_entries)} entries (one per {label}), actual {len(act_list)}")
        entry_fields = ("name", "newest_date", "oldest_date", "worst_age_days", "window_kind",
                        "window_days", "status", "worst_row_id", "row_count")
        if key == "assets":
            entry_fields = ("name", "company_id", "company") + entry_fields
        for eid in sorted(exp_entries):
            exp = exp_entries[eid]
            act = act_entries.get(eid)
            if not isinstance(act, dict):
                fail(failures, rel, p(f"{key}[id={eid}]"),
                     f"expected entry present with status={exp.get('status')!r}, actual missing")
                continue
            for field in entry_fields:
                if act.get(field) != exp.get(field):
                    fail(failures, rel, p(f"{key}[id={eid}].{field}"),
                         f"expected {exp.get(field)!r}, actual {act.get(field)!r}")
        for eid in sorted(set(act_entries) - set(exp_entries)):
            fail(failures, rel, p(f"{key}[id={eid}]"),
                 f"unexpected {label} entry not present in committed source data")


def validate_window_table(failures, doc):
    act_table = doc.get("window_table")
    if not isinstance(act_table, list):
        fail(failures, FRESHNESS_REL, "window_table", "expected the per-kind refresh window table")
        return
    act_by_kind = {}
    for entry in act_table:
        if isinstance(entry, dict) and entry.get("kind"):
            act_by_kind[str(entry["kind"])] = entry
    expected_kinds = [entry["kind"] for entry in fl.WINDOW_TABLE]
    for exp in fl.WINDOW_TABLE:
        kind = exp["kind"]
        act = act_by_kind.get(kind)
        if not isinstance(act, dict):
            fail(failures, FRESHNESS_REL, f"window_table[kind={kind}]",
                 "missing refresh window table entry")
            continue
        for field in ("days", "reason"):
            if act.get(field) != exp[field]:
                fail(failures, FRESHNESS_REL, f"window_table[kind={kind}].{field}",
                     f"expected {exp[field]!r} from scripts/freshness_logic.py WINDOW_TABLE, "
                     f"actual {act.get(field)!r} - regenerate data/freshness.json")
    for kind in sorted(set(act_by_kind) - set(expected_kinds)):
        fail(failures, FRESHNESS_REL, f"window_table[kind={kind}]",
             "unexpected kind not present in scripts/freshness_logic.py WINDOW_TABLE")


def validate_sentence(failures, site):
    sentence = site.get("freshness_nothing_stale") if isinstance(site, dict) else None
    if not isinstance(sentence, str) or not sentence.strip():
        fail(failures, SITE_REL, "freshness_nothing_stale",
             "missing or empty named nothing-stale sentence")
    elif not sentence.strip().endswith((".", "!", "?")):
        fail(failures, SITE_REL, "freshness_nothing_stale",
             "named nothing-stale sentence must end with a period")
    elif re.search(r"\d", sentence):
        fail(failures, SITE_REL, "freshness_nothing_stale",
             "named nothing-stale sentence must not contain a date or figure")


def validate_committed(docs, failures):
    doc = load_json(FRESHNESS_REL, failures)
    site = docs.get(SITE_REL) or {}
    if not isinstance(doc, dict):
        if doc is not None:
            fail(failures, FRESHNESS_REL, "file", "expected a JSON object")
        return False
    if doc.get("schema") != fl.SCHEMA:
        fail(failures, FRESHNESS_REL, "schema",
             f"expected {fl.SCHEMA!r}, actual {doc.get('schema')!r}")
    if doc.get("oldest_limit") != fl.OLDEST_LIMIT:
        fail(failures, FRESHNESS_REL, "oldest_limit",
             f"expected {fl.OLDEST_LIMIT!r}, actual {doc.get('oldest_limit')!r}")
    today_raw = doc.get("today")
    try:
        today = fl.parse_day(today_raw)
        if not isinstance(today_raw, str) or today.isoformat() != today_raw:
            raise ValueError("not YYYY-MM-DD")
    except Exception as exc:  # noqa: BLE001
        fail(failures, FRESHNESS_REL, "today", f"invalid today value {today_raw!r}: {exc}")
        return False
    if doc.get("as_of") != today_raw:
        fail(failures, FRESHNESS_REL, "as_of",
             f"expected as_of equal to today {today_raw!r}, actual {doc.get('as_of')!r}")
    if isinstance(site, dict) and site.get("as_of") != today_raw:
        fail(failures, FRESHNESS_REL, "today",
             f"expected freshness today equal to data/site.json field as_of {site.get('as_of')!r}, "
             f"actual {today_raw!r} - rebuild data/freshness.json")
    expected = fl.compute_scenario(docs, today)
    validate_window_table(failures, doc)
    compare_scenario(failures, FRESHNESS_REL, "", doc, expected)
    validate_sentence(failures, site)
    pinned = doc.get("pinned")
    if not isinstance(pinned, dict):
        fail(failures, FRESHNESS_REL, "pinned", "missing pinned no-stale scenario")
        return False
    pinned_today_raw = pinned.get("today")
    try:
        pinned_today_value = fl.parse_day(pinned_today_raw)
        if not isinstance(pinned_today_raw, str) or pinned_today_value.isoformat() != pinned_today_raw:
            raise ValueError("not YYYY-MM-DD")
    except Exception as exc:  # noqa: BLE001
        fail(failures, FRESHNESS_REL, "pinned.today", f"invalid pinned date {pinned_today_raw!r}: {exc}")
        return False
    expected_pinned = fl.compute_scenario(docs, pinned_today_value)
    compare_scenario(failures, FRESHNESS_REL, "pinned", pinned, expected_pinned)
    exp_pin_stale = expected_pinned["summary"]["status"]["stale"]
    if exp_pin_stale != 0:
        fail(failures, FRESHNESS_REL, "pinned.today",
             f"pinned date {pinned_today_raw!r} has {exp_pin_stale} stale row(s); expected a date with none")
    act_pin_stale = ((pinned.get("summary") or {}).get("status") or {}).get("stale")
    if act_pin_stale != 0:
        fail(failures, FRESHNESS_REL, "pinned.summary.status.stale",
             f"expected 0 stale rows at the pinned date, actual {act_pin_stale!r}")
    return True


def run_today(docs, today_raw, threshold):
    try:
        today = fl.parse_day(today_raw)
        if today.isoformat() != today_raw:
            raise ValueError("expected YYYY-MM-DD")
    except Exception as exc:  # noqa: BLE001
        print(f"FAIL: --today field today: invalid date {today_raw!r}: {exc}")
        print("check_freshness.py: FAIL (invalid --today value)")
        return 1
    if threshold < 0:
        print("FAIL: --threshold field threshold: expected a non-negative integer")
        print("check_freshness.py: FAIL (invalid --threshold value)")
        return 1
    scenario = fl.compute_scenario(docs, today)
    summary = scenario["summary"]
    stale = summary["status"]["stale"]
    print(
        f"freshness check: today={today_raw} total_rows={summary['total_rows']} "
        f"bands={json.dumps(summary['bands'], sort_keys=True)} "
        f"status={json.dumps(summary['status'], sort_keys=True)}"
    )
    exceeded = stale > threshold
    print(
        f"freshness threshold: stale={stale} threshold={threshold} today={today_raw} "
        f"result={'EXCEEDED' if exceeded else 'OK'}"
    )
    if exceeded:
        print(
            f"FAIL: stale count {stale} is above the named threshold {threshold} for today={today_raw}; "
            "no data file was written"
        )
        print(f"check_freshness.py: FAIL (stale count {stale} > threshold {threshold})")
        return 1
    print(
        f"check_freshness.py: PASS today={today_raw} stale={stale} at or below threshold {threshold}; "
        "read-only run, no data file was written"
    )
    return 0


def clear_logic_pycache():
    cache = SCRIPTS_DIR / "__pycache__"
    if cache.is_dir():
        for pyc in cache.glob("freshness_logic.*.pyc"):
            pyc.unlink()


def run_check_only():
    env = dict(os.environ)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    return subprocess.run(
        [sys.executable, "-B", str(Path(__file__).resolve()), "--check-only"],
        cwd=ROOT, capture_output=True, text=True, env=env,
    )


def mutation_proof(name, target_rel, mutate, proofs):
    path = ROOT / target_rel
    original = path.read_bytes()
    before = hashlib.sha256(original).hexdigest()
    mutated = mutate(original)
    if mutated == original:
        raise RuntimeError(f"mutation {name} did not change bytes in {target_rel}")
    proc = None
    try:
        if target_rel == LOGIC_REL:
            clear_logic_pycache()
        path.write_bytes(mutated)
        proc = run_check_only()
    finally:
        path.write_bytes(original)
        if target_rel == LOGIC_REL:
            clear_logic_pycache()
    after_raw = path.read_bytes()
    after = hashlib.sha256(after_raw).hexdigest()
    if after != before or after_raw != original:
        raise RuntimeError(f"mutation {name} restore is not byte-equal for {target_rel}: {before} != {after}")
    output = (proc.stdout or "") + (proc.stderr or "")
    lines = [ln for ln in output.splitlines() if ln.startswith("FAIL: ")]
    if proc.returncode != 1:
        raise RuntimeError(f"mutation {name} expected checker exit 1, actual {proc.returncode}; output={output[:600]}")
    expected_part = mutate.expected_part
    hits = [ln for ln in lines if expected_part in ln]
    if not hits:
        raise RuntimeError(
            f"mutation {name} expected failure containing {expected_part!r}, actual FAIL lines: {lines[:10]}"
        )
    print(f"PROOF {name}: checker exit {proc.returncode}; red line: {hits[0]}")
    print(f"PROOF {name}: restored {target_rel} byte-equal sha256={after}")
    proofs.append(name)


def mutate_fixture_date(raw):
    doc = json.loads(raw.decode("utf-8"))
    row = next((r for r in doc.get("rows", []) if isinstance(r, dict) and r.get("id") == "F1"), None)
    if row is None:
        raise RuntimeError("fixture has no row F1")
    row["date"] = "2026-11-26"
    return encode(doc)

mutate_fixture_date.expected_part = "tests/fixtures/freshness_fixture.json field rows[id=F1].band"


def mutate_window_table(raw):
    text = raw.decode("utf-8")
    old = '        "kind": "quote or market cap",\n        "days": 30,'
    new = '        "kind": "quote or market cap",\n        "days": 29,'
    if old not in text:
        raise RuntimeError("quote or market cap window entry not found in scripts/freshness_logic.py")
    return text.replace(old, new, 1).encode("utf-8")

mutate_window_table.expected_part = "data/freshness.json field window_table[kind=quote or market cap].days"


def mutate_delete_stale_row(raw):
    doc = json.loads(raw.decode("utf-8"))
    rows = doc.get("rows")
    if not isinstance(rows, list):
        raise RuntimeError("data/freshness.json rows is not a list")
    stale = [r for r in rows if isinstance(r, dict) and r.get("id") == "E01" and r.get("status") == "stale"]
    if not stale:
        stale = [r for r in rows if isinstance(r, dict) and r.get("status") == "stale"]
    if not stale:
        raise RuntimeError("data/freshness.json has no stale row to delete")
    rid = stale[0]["id"]
    if rid != "E01":
        raise RuntimeError(f"expected stale row E01 for mutation proof, found {rid}")
    doc["rows"] = [r for r in rows if not (isinstance(r, dict) and r.get("id") == "E01")]
    return encode(doc)

mutate_delete_stale_row.expected_part = "data/freshness.json field rows[id=E01]"


def mutate_remove_nothing_sentence(raw):
    doc = json.loads(raw.decode("utf-8"))
    if "freshness_nothing_stale" not in doc:
        raise RuntimeError("data/site.json has no freshness_nothing_stale field")
    doc.pop("freshness_nothing_stale")
    return encode(doc)

mutate_remove_nothing_sentence.expected_part = "data/site.json field freshness_nothing_stale"


def main():
    parser = argparse.ArgumentParser(description="Check freshness data and run the freshness gate.")
    parser.add_argument("--today", help="run the read-only computation for this YYYY-MM-DD run date")
    parser.add_argument("--threshold", type=int, default=DEFAULT_THRESHOLD,
                        help=f"test-only override for the stale count threshold; the workflow and gates use the script default {DEFAULT_THRESHOLD}")
    parser.add_argument("--check-only", action="store_true", help="validate without mutation proofs")
    args = parser.parse_args()
    docs = fl.load_sources(ROOT)
    if args.today:
        return run_today(docs, args.today, args.threshold)

    failures = []
    fixture_ok = validate_fixture(failures)
    committed_ok = validate_committed(docs, failures)
    if failures:
        for line in failures:
            print(line)
        print(f"check_freshness.py: FAIL ({len(failures)} problem(s) in freshness data)")
        return 1
    if fixture_ok:
        print(
            "PASS freshness fixture: 12 hand-computed rows verified at today=2026-12-27 for bands "
            "0-30 (30d), 31-90 (31d, 90d), 91-180 (91d, 180d), over 180 (181d, 365d, 366d) and unknown (no date); "
            "status fresh/stale/unknown and window boundaries 30/31, 90/91, 180/181, 365/366 asserted"
        )
    if committed_ok:
        doc = json.loads((ROOT / FRESHNESS_REL).read_text(encoding="utf-8"))
        s = doc["summary"]
        print(
            f"PASS freshness data: data/freshness.json today={doc['today']} rows={s['total_rows']} "
            f"bands={s['bands']} status={s['status']} companies={len(doc['companies'])} "
            f"assets={len(doc['assets'])} entries={s['entries']} window_table={len(doc['window_table'])} kinds; "
            f"pinned={doc['pinned']['today']} stale={doc['pinned']['summary']['status']['stale']} "
            "and data/site.json field freshness_nothing_stale present"
        )
    proofs = []
    if not args.check_only:
        try:
            mutation_proof("fixture date moved into the wrong band", FIXTURE_REL, mutate_fixture_date, proofs)
            mutation_proof("window table changed without regenerating freshness JSON", LOGIC_REL, mutate_window_table, proofs)
            mutation_proof("stale row deleted from served freshness file", FRESHNESS_REL, mutate_delete_stale_row, proofs)
            mutation_proof("nothing-stale sentence removed", SITE_REL, mutate_remove_nothing_sentence, proofs)
        except Exception as exc:  # noqa: BLE001
            print(f"FAIL: data/freshness.json field mutation_proof: {exc}")
            print("check_freshness.py: FAIL (mutation proof did not hold)")
            return 1
    proof_note = "" if args.check_only else f"; {len(proofs)} mutation proofs with byte-equal restore"
    print(f"check_freshness.py: PASS{proof_note}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
