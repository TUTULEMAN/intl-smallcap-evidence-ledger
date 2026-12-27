#!/usr/bin/env python3
"""Validate lifecycle states, exits and one-lookup pipeline links.

Every company row in data/companies.json and every row in data/ipo_pipeline.json
must carry one lifecycle_state from the fixed set: in-universe, pipeline or
exited. A ledger company starts in-universe or leaves as exited; a pipeline row
starts as pipeline. The checker fails on:

  * an unknown lifecycle state,
  * a company that is both in-universe and exited (conflicting state list or
    exit fields left on an in-universe row),
  * a pipeline row with no lifecycle state,
  * an exited company with no reason, date or source link,
  * a company with no state at all,
  * a one-way pipeline link (the ledger row names the pipeline row it came from
    and the pipeline row names the ledger row it became),
  * a listed pipeline row that does not carry lifecycle_state in-universe: a
    listed row keeps its pipeline history and stays in the Pipeline view.

By default the script plants each bad case, requires checker exit 1 and the
expected FAIL line, restores the files byte-for-byte and prints the matching
sha256.

Run: python3 scripts/check_universe.py [--check-only]
Exit 0 = every record passes and every mutation proof passes. Exit 1 = at least
one failure with its exact data path.
"""
import argparse
import copy
import hashlib
import json
import re
import subprocess
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
COMP_REL = "data/companies.json"
IPO_REL = "data/ipo_pipeline.json"
COMP_PATH = ROOT / COMP_REL
IPO_PATH = ROOT / IPO_REL
ALLOWED_STATES = ("in-universe", "pipeline", "exited")
COMPANY_STATES = ("in-universe", "exited")
EXIT_TEXT_FIELDS = ("exit_reason", "exit_date", "exit_source_title", "exit_source_url")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
PLACEHOLDER_RE = re.compile(r"\b(TBD|TODO|placeholder|lorem ipsum|example\.com|xxx)\b", re.I)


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


def state_problem(value):
    """Return (kind, message) for a lifecycle_state value; kind 'ok' if valid."""
    if isinstance(value, list):
        vals = [x.strip() for x in value if isinstance(x, str)]
        if "in-universe" in vals and "exited" in vals:
            return "both", 'lifecycle_state has both "in-universe" and "exited" (a record must be in exactly one state)'
        return "invalid", f"lifecycle_state {value!r} must be one string value, not a list"
    if not isinstance(value, str) or not value.strip():
        return "missing", "lifecycle_state missing"
    val = value.strip()
    if val not in ALLOWED_STATES:
        return "unknown", f"lifecycle_state {val!r} is not one of in-universe, pipeline, exited (unknown lifecycle state)"
    return "ok", val


def validate():
    """Return (passes, failures, companies, pipeline_rows)."""
    failures = []
    passes = []

    def fail(path, message):
        failures.append(f"FAIL: {path}: {message}")

    try:
        comp_doc = load_json(COMP_PATH)
    except Exception as e:  # noqa: BLE001
        return [], [f"FAIL: {COMP_REL}: cannot parse JSON: {e}"], [], []
    try:
        ipo_doc = load_json(IPO_PATH)
    except Exception as e:  # noqa: BLE001
        return [], [f"FAIL: {IPO_REL}: cannot parse JSON: {e}"], [], []

    companies = comp_doc.get("companies") if isinstance(comp_doc, dict) else None
    rows = ipo_doc.get("rows") if isinstance(ipo_doc, dict) else None
    if not isinstance(companies, list) or not companies:
        return [], [f"FAIL: {COMP_REL}: companies missing or empty"], [], []
    if not isinstance(rows, list) or not rows:
        return [], [f"FAIL: {IPO_REL}: rows missing or empty"], [], []

    company_by_id = {}
    for i, c in enumerate(companies):
        if isinstance(c, dict) and isinstance(c.get("id"), str) and c.get("id").strip():
            if c["id"] in company_by_id:
                fail(f"{COMP_REL}:companies[{i}]", f"duplicate company id {c['id']!r}")
            else:
                company_by_id[c["id"]] = c
    pipeline_by_id = {}
    for i, r in enumerate(rows):
        if isinstance(r, dict) and isinstance(r.get("id"), str) and r.get("id").strip():
            if r["id"] in pipeline_by_id:
                fail(f"{IPO_REL}:rows[{i}]", f"duplicate pipeline row id {r['id']!r}")
            else:
                pipeline_by_id[r["id"]] = r

    today = date.today()
    n_universe = n_exited = 0

    for i, c in enumerate(companies):
        path = f"{COMP_REL}:companies[{i}]"
        if not isinstance(c, dict):
            fail(path, "company is not an object")
            continue
        cid = c.get("id") if isinstance(c.get("id"), str) else ""
        state = None
        if "lifecycle_state" not in c or c.get("lifecycle_state") in (None, ""):
            fail(path, "lifecycle_state missing (every company needs one of in-universe, pipeline, exited)")
        else:
            kind, info = state_problem(c.get("lifecycle_state"))
            if kind in ("both", "invalid", "unknown"):
                fail(path, info)
            elif kind == "ok":
                state = info
                if state == "pipeline":
                    fail(path, 'lifecycle_state "pipeline" is not allowed for a ledger company (pipeline rows live in data/ipo_pipeline.json)')
                    state = None
                elif state == "in-universe":
                    n_universe += 1
                elif state == "exited":
                    n_exited += 1

        has_exit_fields = any(c.get(f) not in (None, "") for f in EXIT_TEXT_FIELDS)
        if state == "in-universe" and has_exit_fields:
            fail(path, 'lifecycle_state is "in-universe" but exit fields are present (a company cannot be both in-universe and exited)')
        if state == "exited":
            reason = c.get("exit_reason")
            if not isinstance(reason, str) or not reason.strip():
                fail(path, "exit_reason missing (an exited company needs the reason it left)")
            elif PLACEHOLDER_RE.search(reason):
                fail(path, f"exit_reason contains placeholder text {PLACEHOLDER_RE.search(reason).group(0)!r}")
            raw_date = c.get("exit_date")
            if not isinstance(raw_date, str) or not raw_date.strip():
                fail(path, "exit_date missing (an exited company needs the date it left)")
            else:
                d = parse_iso(raw_date)
                if d is None:
                    fail(path, f"exit_date {raw_date!r} does not parse as YYYY-MM-DD")
                elif d > today:
                    fail(path, f"exit_date {raw_date} is a future date (after {today.isoformat()})")
            url = c.get("exit_source_url")
            if not isinstance(url, str) or not url.strip():
                fail(path, "exit_source_url missing (an exited company needs its primary source link)")
            elif not url.startswith("https://"):
                fail(path, f"exit_source_url {url!r} is not an https primary source link")
            elif PLACEHOLDER_RE.search(url):
                fail(path, f"exit_source_url contains placeholder text {PLACEHOLDER_RE.search(url).group(0)!r}")
            title = c.get("exit_source_title")
            if not isinstance(title, str) or not title.strip():
                fail(path, "exit_source_title missing (the exit source link needs a document or page title)")
            elif PLACEHOLDER_RE.search(title):
                fail(path, f"exit_source_title contains placeholder text {PLACEHOLDER_RE.search(title).group(0)!r}")

        if "from_pipeline_id" in c and c.get("from_pipeline_id") not in (None, ""):
            pid = c.get("from_pipeline_id")
            if not isinstance(pid, str) or not pid.strip():
                fail(path, "from_pipeline_id must be a non-empty pipeline row id or null")
            else:
                prow = pipeline_by_id.get(pid)
                if prow is None:
                    fail(path, f"from_pipeline_id {pid!r} is not a pipeline row in {IPO_REL}")
                else:
                    if prow.get("became_company_id") != cid:
                        fail(path, f"from_pipeline_id {pid!r} does not match pipeline row became_company_id {prow.get('became_company_id')!r} (one lookup both ways)")
                    if state is not None and prow.get("lifecycle_state") != state:
                        fail(path, f"from_pipeline_id {pid!r} has lifecycle_state {prow.get('lifecycle_state')!r} but the ledger company has lifecycle_state {state!r} (one lookup both ways)")

    n_pipeline = 0
    for i, r in enumerate(rows):
        path = f"{IPO_REL}:rows[{i}]"
        if not isinstance(r, dict):
            fail(path, "row is not an object")
            continue
        rid = r.get("id") if isinstance(r.get("id"), str) else ""
        state = None
        if "lifecycle_state" not in r or r.get("lifecycle_state") in (None, ""):
            fail(path, "lifecycle_state missing (every pipeline row needs one of in-universe, pipeline, exited)")
        else:
            kind, info = state_problem(r.get("lifecycle_state"))
            if kind in ("both", "invalid", "unknown"):
                fail(path, info)
            elif kind == "ok":
                state = info
                if state == "pipeline":
                    n_pipeline += 1
        if "became_company_id" not in r:
            fail(path, "became_company_id missing (use null until the row becomes a ledger company)")
            continue
        target = r.get("became_company_id")
        if target in (None, ""):
            if state is not None and state != "pipeline":
                fail(path, f"lifecycle_state {state!r} but became_company_id is null (a listed or exited pipeline row must name the ledger company it became)")
            continue
        if not isinstance(target, str) or not target.strip():
            fail(path, "became_company_id must be a ledger company id or null")
            continue
        co = company_by_id.get(target)
        if co is None:
            fail(path, f"became_company_id {target!r} is not a ledger company in {COMP_REL}")
            continue
        if co.get("from_pipeline_id") != rid:
            fail(path, f"became_company_id {target!r} does not match company from_pipeline_id {co.get('from_pipeline_id')!r} (one lookup both ways)")
        if state == "pipeline":
            fail(path, f"became_company_id {target!r} marks a listed row but lifecycle_state is 'pipeline' (a listed pipeline row must carry lifecycle_state 'in-universe' and keep its pipeline history)")
        elif state is not None and co.get("lifecycle_state") != state:
            fail(path, f"lifecycle_state {state!r} differs from ledger company {target!r} lifecycle_state {co.get('lifecycle_state')!r} (one lookup both ways)")

    if not failures:
        passes.append(
            f"PASS lifecycle counts: {n_universe} in-universe companies, {n_exited} exited companies, "
            f"{len(companies)} ledger companies; {len(rows)} pipeline rows, {n_pipeline} with lifecycle_state pipeline"
        )
    return passes, failures, companies, rows


def run_check_only():
    return subprocess.run(
        [sys.executable, str(Path(__file__).resolve()), "--check-only"],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )


def mutation_proof(name, target_rel, mutate, expected_line_part, proofs):
    comp_original = COMP_PATH.read_bytes()
    ipo_original = IPO_PATH.read_bytes()
    originals = {COMP_REL: comp_original, IPO_REL: ipo_original}
    paths = {COMP_REL: COMP_PATH, IPO_REL: IPO_PATH}
    before = {rel: hashlib.sha256(raw).hexdigest() for rel, raw in originals.items()}
    targets = (COMP_REL, IPO_REL) if target_rel == "both" else (target_rel,)
    docs = {
        COMP_REL: json.loads(comp_original.decode("utf-8")),
        IPO_REL: json.loads(ipo_original.decode("utf-8")),
    }
    mutate(docs[COMP_REL], docs[IPO_REL])
    mutated = {}
    for rel in targets:
        raw = (json.dumps(docs[rel], ensure_ascii=False, indent=2) + "\n").encode("utf-8")
        if raw == originals[rel]:
            raise RuntimeError(f"mutation {name} did not change bytes in {rel}")
        mutated[rel] = raw
    proc = None
    try:
        for rel in targets:
            paths[rel].write_bytes(mutated[rel])
        proc = run_check_only()
    finally:
        COMP_PATH.write_bytes(comp_original)
        IPO_PATH.write_bytes(ipo_original)
    after = {rel: hashlib.sha256(paths[rel].read_bytes()).hexdigest() for rel in originals}
    for rel in (COMP_REL, IPO_REL):
        if before[rel] != after[rel]:
            raise RuntimeError(f"mutation {name} restore is not byte-equal for {rel}: {before[rel]} != {after[rel]}")
    output = (proc.stdout or "") + (proc.stderr or "")
    lines = [ln for ln in output.splitlines() if ln.startswith("FAIL: ")]
    expected_lines = [ln for ln in lines if expected_line_part in ln]
    if proc.returncode != 1:
        raise RuntimeError(f"mutation {name} expected checker exit 1, actual {proc.returncode}; output={output[:400]}")
    if not expected_lines:
        raise RuntimeError(f"mutation {name} expected failure containing {expected_line_part!r}, actual FAIL lines: {lines[:8]}")
    print(f"PROOF {name}: checker exit {proc.returncode}; red line: {expected_lines[0]}")
    for rel in targets:
        print(f"PROOF {name}: restored {rel} byte-equal sha256={after[rel]}")
    proofs.append(name)


def _exited_base(companies):
    c = companies[0]
    c["lifecycle_state"] = "exited"
    c["exit_reason"] = "Delisting"
    c["exit_date"] = "2026-12-20"
    c["exit_source_title"] = "Tokyo Stock Exchange delisting page"
    c["exit_source_url"] = "https://www.jpx.co.jp/english/listing/stocks/delisting/index.html"
    return c


def mutate_unknown_state(comp, ipo):
    comp["companies"][0]["lifecycle_state"] = "limbo"


def mutate_both_list(comp, ipo):
    comp["companies"][0]["lifecycle_state"] = ["in-universe", "exited"]


def mutate_both_exit_fields(comp, ipo):
    comp["companies"][0]["exit_reason"] = "Delisting"


def mutate_pipeline_no_state(comp, ipo):
    ipo["rows"][0].pop("lifecycle_state", None)


def mutate_exited_no_reason(comp, ipo):
    _exited_base(comp["companies"]).pop("exit_reason", None)


def mutate_exited_no_date(comp, ipo):
    _exited_base(comp["companies"]).pop("exit_date", None)


def mutate_exited_no_source(comp, ipo):
    _exited_base(comp["companies"]).pop("exit_source_url", None)


def mutate_company_no_state(comp, ipo):
    comp["companies"][0].pop("lifecycle_state", None)


def mutate_pipeline_one_way(comp, ipo):
    ipo["rows"][0]["lifecycle_state"] = "in-universe"
    ipo["rows"][0]["became_company_id"] = comp["companies"][0]["id"]


def mutate_company_one_way(comp, ipo):
    comp["companies"][0]["from_pipeline_id"] = ipo["rows"][0]["id"]


def mutate_listed_row_keeps_history(comp, ipo):
    row = ipo["rows"][0]
    company = comp["companies"][0]
    row["became_company_id"] = company["id"]
    row["lifecycle_state"] = "pipeline"
    company["from_pipeline_id"] = row["id"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check-only", action="store_true", help="run record checks without mutation proofs")
    args = ap.parse_args()

    passes, failures, _companies, _rows = validate()
    if failures:
        for line in failures:
            print(line)
        print(f"check_universe.py: FAIL ({len(failures)} problem(s) in {COMP_REL} and {IPO_REL})")
        return 1
    for line in passes:
        print(line)

    proofs = []
    if not args.check_only:
        try:
            mutation_proof("unknown lifecycle state", COMP_REL, mutate_unknown_state,
                           "lifecycle_state 'limbo' is not one of in-universe, pipeline, exited (unknown lifecycle state)", proofs)
            mutation_proof("company both in-universe and exited (state list)", COMP_REL, mutate_both_list,
                           'lifecycle_state has both "in-universe" and "exited"', proofs)
            mutation_proof("company both in-universe and exited (exit fields on in-universe row)", COMP_REL, mutate_both_exit_fields,
                           'lifecycle_state is "in-universe" but exit fields are present (a company cannot be both in-universe and exited)', proofs)
            mutation_proof("pipeline row with no lifecycle state", IPO_REL, mutate_pipeline_no_state,
                           f"{IPO_REL}:rows[0]: lifecycle_state missing (every pipeline row needs one of in-universe, pipeline, exited)", proofs)
            mutation_proof("exited company with no reason", COMP_REL, mutate_exited_no_reason,
                           "exit_reason missing (an exited company needs the reason it left)", proofs)
            mutation_proof("exited company with no date", COMP_REL, mutate_exited_no_date,
                           "exit_date missing (an exited company needs the date it left)", proofs)
            mutation_proof("exited company with no source", COMP_REL, mutate_exited_no_source,
                           "exit_source_url missing (an exited company needs its primary source link)", proofs)
            mutation_proof("company with no state at all", COMP_REL, mutate_company_no_state,
                           f"{COMP_REL}:companies[0]: lifecycle_state missing (every company needs one of in-universe, pipeline, exited)", proofs)
            mutation_proof("pipeline row names ledger row but ledger row does not name it", IPO_REL, mutate_pipeline_one_way,
                           "does not match company from_pipeline_id None (one lookup both ways)", proofs)
            mutation_proof("ledger company names pipeline row but pipeline row does not name it", COMP_REL, mutate_company_one_way,
                           "does not match pipeline row became_company_id None (one lookup both ways)", proofs)
            mutation_proof("listed pipeline row must carry in-universe", "both", mutate_listed_row_keeps_history,
                           "marks a listed row but lifecycle_state is 'pipeline' (a listed pipeline row must carry lifecycle_state 'in-universe' and keep its pipeline history)", proofs)
        except Exception as e:  # noqa: BLE001
            print(f"FAIL: {COMP_REL} / {IPO_REL}: mutation proof: {e}")
            print("check_universe.py: FAIL (mutation proof did not hold)")
            return 1

    proof_note = "" if args.check_only else f", {len(proofs)} mutation proofs with byte-equal restore"
    n_in = sum(1 for c in _companies if isinstance(c, dict) and c.get("lifecycle_state") == "in-universe")
    n_ex = sum(1 for c in _companies if isinstance(c, dict) and c.get("lifecycle_state") == "exited")
    n_pipe = sum(1 for r in _rows if isinstance(r, dict) and r.get("lifecycle_state") == "pipeline")
    print(
        f"check_universe.py: PASS ({len(_companies)} companies: {n_in} in-universe, {n_ex} exited; "
        f"{len(_rows)} pipeline rows: {n_pipe} pipeline; lifecycle states, exits, exit sources and one-lookup cross-links checked{proof_note})"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
