#!/usr/bin/env python3
"""Refresh Smallcap Codex data and checks.

One command that cannot silently publish stale numbers.

Order in the default mode:
  1. Fetch fresh free Sentinel-2 availability checks (scripts/fetch_physical_checks.py).
  2. Rebuild the served derived data in dependency order:
     - data/site.json as_of from the fresh physical check;
     - data/provenance.json, data/provenance_build.json and the saved DOM fixtures
       (build_provenance.py);
     - data/freshness.json for the site as_of (build_freshness.py --today);
     - data/companies/<id>.json, data/index.json, sitemap.xml and robots.txt
       (build_exports.py).
     data/derived_diff_allowlist.json is a reviewed input, not a generated file:
     build_provenance.py runs check_derived_diff.py before writing and fails closed
     on an unlisted derived move; check_derived_diff.py --validate-allowlist runs in
     the blocking set. If freshness changes after the initial provenance build,
     provenance and exports rebuild so their hashes cover the fresh freshness file.
  3. Build the single-file offline copy (make_offline_bundle.py), then run the
     16 blocking fast gates as one step through python3 scripts/run_fast_gates.py:
     validate_data.py, check_doc_numbers.py, check_universe.py,
     check_ipo_pipeline.py, check_physical_layer.py, check_product_surface.py,
     check_freshness.py, check_site.py, check_provenance.py --static, every
     check_slice*_values.py and check_links.py --blocking (self-test and allowlist
     validation only, no network). Then run check_refresh_gate_coverage.py, which
     compares its independent REQUIRED_FAST_GATES list with
     run_fast_gates.gate_commands() in both directions and fails on runner drift
     or when any required gate or check_physical_ui.py is missing from
     refresh.py's command list, and the extra checks outside the fast gate set:
     check_live_figures.py, check_provenance.py, check_provenance.py
     --derived-only, check_derived_diff.py --validate-allowlist,
     check_physical_constants.py, check_live_figures.py --offline,
     node --check app.js, check_capped_rule.py, smoke_dom.js, check_ui_states.py,
     check_freshness_ui.py (local URL), check_product_ui.py,
     check_search_fields.py, check_physical_ui.py, check_audit_pass6.py --mode
     static, check_audit_pass6.py, check_audit_pass8.py --mode static and
     check_audit_pass8.py --mode browser. Then run the slow network lane
     check_links.py --slow. The slow lane reports every URL and is non-gating: it
     may be red while the checks above are green and a merge can proceed. Every
     other check in this list gates refresh itself: refresh exits 1 if one fails.
  4. Compare every figure in docs/WALKTHROUGH.md with the fresh data.

If a doc figure no longer matches, the script prints the doc line, the old value
and the new value, does not rewrite the doc, and exits 1.

When a check fails, the headline is that check's own FAIL line, never an
"N checks passed" tally. When run_fast_gates.py fails, refresh prints each
named failing gate and its own FAIL: lines, skips PROOF ... red line: FAIL:
lines from passing mutation proofs, caps the list at eight lines per gate and
states how many lines were left out.

With --update-doc, it rewrites only the figure substrings that changed in
docs/WALKTHROUGH.md (all other text stays byte-identical) and then runs the checks.

The six DART and KRX URLs that block automated clients are listed once per exact
URL in data/link_allowlist.json with reason, hand-checked date and every citing
record, together with URL counts for the tolerated and bot-blocked groups. A
listed tolerated URL passes whether it fails with an expected code or answers
200; an entry may list accepted_codes only from SAFE_ACCEPTED_CODES
("200", "403", "418"), an observed code in that set is tolerated and still
counts toward the bot_blocked URL multiset, and any other accepted or observed
code fails; expected_count drift is information only. The blocking lane (self-test and
allowlist validation) gates a merge. The slow network lane reports each URL,
records one sequential retry per failing URL with fetch time, HTTP code and
retry code, and classifies batch 000 to retry 200 as network drift, never as a
data failure. The slow lane does not gate a merge; an unlisted failure or a
wrong tolerated code fails only the slow lane report.

Run:  python3 scripts/refresh.py [--update-doc]
"""
import argparse
import hashlib
import json
import os
import re
import socket
import subprocess
import sys
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import check_doc_numbers as docnums  # noqa: E402
import check_links as linkcheck  # noqa: E402

DOC = ROOT / "docs" / "WALKTHROUGH.md"
CHECK_LINK_RE = re.compile(r"check_links\.py: (\d+) OK, (\d+) known bot-blocked, (\d+) FAILED, (\d+) DOC MISMATCH, total (\d+)")


class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def run_cmd(cmd, env=None, timeout=900):
    p = subprocess.run(cmd, cwd=str(ROOT), capture_output=True, text=True, env=env, timeout=timeout)
    return p.returncode, (p.stdout or "") + (p.stderr or "")


FAIL_LINE_LIMIT = 8
PROOF_RED_LINE_RE = re.compile(r"^PROOF .* red line: FAIL:")
GATE_START_RE = re.compile(r"^=== GATE (.+) ===$")
GATE_EXIT_RE = re.compile(r"^=== EXIT (-?\d+) (.+) ===$")
PASSED_TALLY_RE = re.compile(r"\b\d+\s+checks?\s+passed\b", re.I)


def is_proof_red_line(line):
    return bool(PROOF_RED_LINE_RE.match(line.strip()))


def is_passed_tally(line):
    return bool(PASSED_TALLY_RE.search(line))


def failure_headline(out, fallback="failed"):
    """Pick a failure headline, never a proof red line or an N checks passed tally."""
    lines = [ln.strip() for ln in out.splitlines() if ln.strip()]
    for s in reversed(lines):
        if is_proof_red_line(s) or is_passed_tally(s):
            continue
        if re.search(r"(^|\s)FAIL(\s|:|$)|FAIL \[|DOC MISMATCH|Traceback", s):
            return s
    for s in lines:
        if not is_proof_red_line(s) and not is_passed_tally(s):
            return s
    return fallback


def summary_line(out, fallback="ok"):
    for line in out.splitlines():
        if line.startswith("check_audit_pass6.py: PASS") or line.startswith("check_audit_pass6.py: FAIL"):
            return line.strip()
        if line.startswith("check_audit_pass8.py: PASS") or line.startswith("check_audit_pass8.py: FAIL"):
            return line.strip()
    for line in out.splitlines():
        s = line.strip()
        if re.match(r"^check_links\.py: (?:PASS|FAIL) self-test", s):
            return s
        if re.match(r"^check_live_figures\.py: (?:PASS|FAIL) \(", s):
            return s
        if re.match(r"^check_capped_rule\.py: (?:PASS|FAIL) \(", s):
            return s
        if re.match(r"^check_provenance\.py: (?:PASS|FAIL) (?:\(|static \(|derived-only \()", s):
            return s
        if re.match(r"^check_ui_states\.py: (?:PASS|FAIL) \(", s):
            return s
        if re.match(r"^check_derived_diff\.py: (?:PASS|FAIL) ", s):
            return s
        if re.match(r"^run_fast_gates\.py: (?:PASS|FAIL) \(", s):
            return s
        if re.match(r"^check_refresh_gate_coverage\.py: (?:PASS|FAIL) ", s):
            return s
        if re.match(r"^check_physical_ui\.py: (?:PASS|FAIL) \(", s):
            return s
        if re.match(r"^(validate_data|check_site|check_doc_numbers|check_links|make_offline_bundle|check_physical_constants|check_audit_pass6)\.py:", s):
            return s
        if s.startswith("smoke_dom:"):
            return s
    lines = [l.strip() for l in out.splitlines() if l.strip()]
    return lines[-1] if lines else fallback


def parse_failed_gates(out):
    """Parse run_fast_gates.py output into (gate_name, exit_code, fail_lines)."""
    sections = []
    cur_name = None
    cur_lines = []
    cur_code = None
    for raw in out.splitlines():
        s = raw.strip()
        m = GATE_START_RE.match(s)
        if m:
            if cur_name is not None:
                sections.append((cur_name, cur_code, cur_lines))
            cur_name = m.group(1)
            cur_lines = []
            cur_code = None
            continue
        m = GATE_EXIT_RE.match(s)
        if m and cur_name is not None:
            cur_code = int(m.group(1))
            sections.append((cur_name, cur_code, cur_lines))
            cur_name = None
            cur_lines = []
            continue
        if cur_name is not None:
            cur_lines.append(raw)
    if cur_name is not None:
        sections.append((cur_name, cur_code, cur_lines))
    failed = []
    for name, code, lines in sections:
        if code in (None, 0):
            continue
        fails = []
        for raw in lines:
            s = raw.strip()
            if not s or is_proof_red_line(s):
                continue
            if "FAIL:" in s:
                fails.append(s)
        if not fails:
            fails = [
                raw.strip() for raw in lines
                if raw.strip() and not is_proof_red_line(raw.strip()) and "FAIL" in raw.strip()
            ]
        failed.append((name, code, fails))
    return failed


def print_failure_details(name, out):
    """Print the failing gate's own FAIL lines, skipping proof red lines and capping the list."""
    if name == "run_fast_gates.py":
        failed_gates = parse_failed_gates(out)
        if failed_gates:
            for gate_name, gate_code, lines in failed_gates:
                print(f"    failing gate: {gate_name} (exit {gate_code})")
                shown = lines[:FAIL_LINE_LIMIT]
                for line in shown:
                    print("      " + line)
                if not lines:
                    print("      (gate printed no FAIL line)")
                omitted = len(lines) - len(shown)
                if omitted:
                    print(f"      ... {omitted} more FAIL line(s) left out for {gate_name}")
            return
    bad = []
    for raw in out.splitlines():
        s = raw.strip()
        if not s or is_proof_red_line(s):
            continue
        if "FAIL" in s or "DOC MISMATCH" in s or "Traceback" in s or s.startswith("Error"):
            bad.append(s)
    if bad:
        shown = bad[:FAIL_LINE_LIMIT]
        for line in shown:
            print("    " + line)
        omitted = len(bad) - len(shown)
        if omitted:
            print(f"    ... {omitted} more failing line(s) left out")
        return
    tail = [l.strip() for l in out.splitlines() if l.strip() and not is_proof_red_line(l)][-3:]
    for line in tail:
        print("    " + line)


def require_jsdom(node_path):
    env = os.environ.copy()
    env["NODE_PATH"] = node_path
    try:
        r = subprocess.run(["node", "-e", "require('jsdom')"], env=env, capture_output=True, text=True, timeout=30)
        return r.returncode == 0
    except Exception:  # noqa: BLE001
        return False


def find_jsdom():
    env_path = os.environ.get("NODE_PATH", "")
    candidates = [p for p in env_path.split(os.pathsep) if p]
    cache = Path.home() / ".cache" / "smallcap-codex-node"
    candidates += [str(ROOT / "node_modules"), str(cache / "node_modules")]
    for c in candidates:
        if Path(c).is_dir() and require_jsdom(c):
            return c, False
    print(f"smoke_dom needs jsdom; installing jsdom once into {cache}", flush=True)
    try:
        subprocess.run(
            ["npm", "install", "--prefix", str(cache), "--no-audit", "--no-fund", "jsdom"],
            capture_output=True, text=True, timeout=300,
        )
    except Exception as e:  # noqa: BLE001
        print(f"jsdom install failed: {e}")
    c = str(cache / "node_modules")
    if Path(c).is_dir() and require_jsdom(c):
        return c, True
    return None, False


def fetch_checks():
    print("refresh.py: 1/4 fetch physical checks", flush=True)
    code, out = run_cmd([sys.executable, "scripts/fetch_physical_checks.py"], timeout=300)
    print(out.rstrip())
    if code != 0:
        print(f"refresh.py: FAIL fetch_physical_checks.py exit {code}")
        return False
    return True


def write_text_atomic(path, text, newline=None):
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8", newline=newline)
    os.replace(tmp, path)


def rebuild_derived():
    print("refresh.py: 2/4 rebuild derived data", flush=True)
    checks = json.loads((ROOT / "data" / "physical_checks.json").read_text(encoding="utf-8"))
    as_of = checks["as_of"]
    new_date = as_of[:10]
    site_path = ROOT / "data" / "site.json"
    site = json.loads(site_path.read_text(encoding="utf-8"))
    old = site.get("as_of")
    if old != new_date:
        site["as_of"] = new_date
        write_text_atomic(site_path, json.dumps(site, indent=2, ensure_ascii=False) + "\n", newline="\n")
        print(f"data/site.json: as_of {old} -> {new_date} (derived from physical_checks as_of)")
    else:
        print(f"data/site.json: as_of unchanged ({new_date})")
    return as_of


def build_provenance():
    print("refresh.py: 2b/4 build provenance stamps", flush=True)
    code, out = run_cmd([sys.executable, "scripts/build_provenance.py"], timeout=300)
    print(out.rstrip())
    if code != 0:
        print(f"refresh.py: FAIL build_provenance.py exit {code}")
        return False
    return True


def file_sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None


def build_freshness():
    print("refresh.py: 2c/4 rebuild freshness", flush=True)
    site = json.loads((ROOT / "data" / "site.json").read_text(encoding="utf-8"))
    today = str(site.get("as_of") or "")[:10]
    path = ROOT / "data" / "freshness.json"
    before = file_sha256(path)
    code, out = run_cmd([sys.executable, "scripts/build_freshness.py", "--today", today], timeout=180)
    print(out.rstrip())
    if code != 0:
        print(f"refresh.py: FAIL build_freshness.py exit {code}")
        return False, False
    changed = file_sha256(path) != before
    print(f"data/freshness.json: {'changed' if changed else 'unchanged'} (today={today})")
    return True, changed


def build_exports():
    print("refresh.py: 2d/4 rebuild product surface exports", flush=True)
    code, out = run_cmd([sys.executable, "scripts/build_exports.py"], timeout=180)
    print(out.rstrip())
    if code != 0:
        print(f"refresh.py: FAIL build_exports.py exit {code}")
        return False
    return True


def link_check_status(code, out):
    """Return (ok, tolerated_count, message) for the non-gating slow lane.

    Only exact URLs in data/link_allowlist.json with an allowed code are
    tolerated. Tolerated URLs that answer 200 are fine, and expected_count
    drift is information only. Any unlisted failed URL or wrong tolerated code
    makes ok false, but the slow lane still cannot block a merge.
    """
    allow, allow_errors = linkcheck.load_allowlist()
    if allow_errors:
        return False, 0, f"link allowlist invalid: {allow_errors[0]}"
    m = CHECK_LINK_RE.search(out)
    fails = re.findall(r"^\s+FAIL: .+? -> (\S+) \[(\d+)\]", out, re.M)
    if not m:
        return False, 0, "cannot parse check_links.py output"
    if "ALLOWLIST FAIL" in out:
        first = next((line.strip() for line in out.splitlines() if "ALLOWLIST FAIL" in line), "allowlist failure")
        return False, 0, f"link allowlist check failed: {first[:240]}"
    failed, mism = int(m.group(3)), int(m.group(4))
    if mism:
        return False, 0, f"{mism} document mismatches"
    if failed != len(fails):
        return False, 0, f"check_links.py summary says {failed} failed but {len(fails)} FAIL lines were parsed"
    tol = allow.get("tolerated_failures") or {}
    listed = {
        e["url"]: [str(c) for c in (e.get("expected_codes") or [])]
        for e in (tol.get("links") or []) if isinstance(e, dict) and e.get("url")
    }
    unexpected = []
    for u, fail_code in fails:
        if u not in listed:
            unexpected.append(f"{u} [{fail_code}]")
        elif fail_code not in listed[u]:
            unexpected.append(f"{u} [{fail_code}] (expected codes {listed[u]})")
    if unexpected:
        return False, len(fails), "unlisted failed URL(s): " + ", ".join(unexpected)
    drifts = len(re.findall(r"^\s+DRIFT: ", out, re.M))
    if code == 0:
        bits = []
        if fails:
            bits.append(f"{len(fails)} tolerated failure(s)")
        if drifts:
            bits.append(f"{drifts} network drift URL(s)")
        return True, len(fails), "; ".join(bits)
    return False, len(fails), f"check_links.py slow lane exit {code} with no classified unexpected failure"


def run_smoke(node_path):
    port = free_port()
    handler = partial(Quiet, directory=str(ROOT))
    srv = ThreadingHTTPServer(("127.0.0.1", port), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    env = os.environ.copy()
    env["NODE_PATH"] = node_path
    try:
        return run_cmd(["node", "scripts/smoke_dom.js", f"http://127.0.0.1:{port}/"], env=env, timeout=180)
    finally:
        srv.shutdown()
        srv.server_close()


def run_local_url_check(cmd, timeout=300):
    """Run a browser check that takes --url against this tree over local HTTP."""
    port = free_port()
    handler = partial(Quiet, directory=str(ROOT))
    srv = ThreadingHTTPServer(("127.0.0.1", port), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        return run_cmd(cmd + ["--url", f"http://127.0.0.1:{port}/"], timeout=timeout)
    finally:
        srv.shutdown()
        srv.server_close()


CHECK_TIMEOUTS = {
    "make_offline_bundle.py": 120,
    "node --check app.js": 60,
    "check_capped_rule.py": 120,
    "smoke_dom.js (local)": 180,
    "run_fast_gates.py": 1800,
    "check_product_ui.py": 360,
    "check_search_fields.py": 240,
    "check_audit_pass6.py --mode static": 1200,
    "check_audit_pass6.py": 1500,
    "check_audit_pass8.py --mode static": 1200,
    "check_audit_pass8.py --mode browser": 2400,
    "check_links.py --slow": 900,
}


def check_commands(node_path=None, local_url="http://127.0.0.1:0/", offline_bundle="dist/smallcap-codex-offline.html"):
    """Return the ordered (name, command) list that refresh.py runs as checks.

    The default placeholder local_url gives the command shape used by
    check_refresh_gate_coverage.py; run_all_checks uses the real local URL.
    """
    py = sys.executable
    smoke = ["node", "scripts/smoke_dom.js"]
    if node_path is not None:
        smoke.append(local_url)
    return [
        ("make_offline_bundle.py", [py, "scripts/make_offline_bundle.py"]),
        ("run_fast_gates.py", [py, "scripts/run_fast_gates.py"]),
        ("check_refresh_gate_coverage.py", [py, "scripts/check_refresh_gate_coverage.py"]),
        ("check_live_figures.py", [py, "scripts/check_live_figures.py"]),
        ("check_provenance.py", [py, "scripts/check_provenance.py"]),
        ("check_provenance.py --derived-only", [py, "scripts/check_provenance.py", "--derived-only"]),
        ("check_derived_diff.py --validate-allowlist", [py, "scripts/check_derived_diff.py", "--validate-allowlist"]),
        ("check_physical_constants.py", [py, "scripts/check_physical_constants.py"]),
        ("check_live_figures.py --offline", [py, "scripts/check_live_figures.py", "--offline", offline_bundle]),
        ("node --check app.js", ["node", "--check", str(ROOT / "app.js")]),
        ("check_capped_rule.py", [py, "scripts/check_capped_rule.py"]),
        ("smoke_dom.js (local)", smoke),
        ("check_ui_states.py", [py, "scripts/check_ui_states.py"]),
        ("check_freshness_ui.py", [py, "scripts/check_freshness_ui.py", "--url", local_url]),
        ("check_product_ui.py", [py, "scripts/check_product_ui.py"]),
        ("check_search_fields.py", [py, "scripts/check_search_fields.py"]),
        ("check_physical_ui.py", [py, "scripts/check_physical_ui.py"]),
        ("check_audit_pass6.py --mode static", [py, "scripts/check_audit_pass6.py", "--mode", "static"]),
        ("check_audit_pass6.py", [py, "scripts/check_audit_pass6.py"]),
        ("check_audit_pass8.py --mode static", [py, "scripts/check_audit_pass8.py", "--mode", "static"]),
        ("check_audit_pass8.py --mode browser", [py, "scripts/check_audit_pass8.py", "--mode", "browser"]),
        ("check_links.py --slow", [py, "scripts/check_links.py", "--slow"]),
    ]


def run_all_checks(node_path):
    print("refresh.py: 3/4 run checks", flush=True)
    results = []

    def add(name, code, out, ok=None, note=""):
        if ok is None:
            ok = code == 0
        results.append({"name": name, "code": code, "out": out, "ok": ok, "note": note})
        extra = f" (tolerated: {note})" if (ok and note) else ""
        headline = summary_line(out) if ok else failure_headline(out)
        print(f"  {name}: exit {code}{'' if ok else ' FAIL'}{extra} | {headline}")
        if not ok:
            print_failure_details(name, out)

    bundle_ok = False
    for name, cmd in check_commands(node_path):
        if name == "make_offline_bundle.py":
            code, out = run_cmd(cmd, timeout=CHECK_TIMEOUTS[name])
            add(name, code, out)
            bundle_ok = code == 0
            continue
        if name == "check_live_figures.py --offline" and not bundle_ok:
            results.append({
                "name": name, "code": 1,
                "out": "make_offline_bundle.py failed; offline check not run",
                "ok": False, "note": "",
            })
            print(f"  {name}: exit 1 FAIL | make_offline_bundle.py failed; offline check not run")
            continue
        if name == "smoke_dom.js (local)":
            if node_path:
                code, out = run_smoke(node_path)
                add(name, code, out)
            else:
                results.append({
                    "name": name, "code": 1, "out": "jsdom not available; set NODE_PATH",
                    "ok": False, "note": "",
                })
                print(f"  {name}: exit 1 FAIL | jsdom not available; set NODE_PATH")
            continue
        if name == "check_freshness_ui.py":
            code, out = run_local_url_check([cmd[0], cmd[1]], timeout=300)
            add(name, code, out)
            continue
        if name == "check_links.py --slow":
            # Slow network lane: always run, report every URL, never gate a merge.
            code, out = run_cmd(cmd, timeout=CHECK_TIMEOUTS[name])
            slow_ok, _slow_tol, slow_note = link_check_status(code, out)
            slow_state = "green" if (slow_ok and code == 0) else "RED"
            slow_msg = f"slow lane, non-gating; {slow_state}"
            if slow_note:
                slow_msg += f"; {slow_note}"
            add(name, code, out, ok=True, note=slow_msg)
            for line in out.splitlines():
                text = line.strip()
                if (text.startswith("FAIL:") or text.startswith("DRIFT:") or text.startswith("RETRY:")
                        or "unexpected failures" in text):
                    print("    " + text)
            continue
        env = None
        if name == "check_capped_rule.py":
            env = os.environ.copy()
            if node_path:
                env["NODE_PATH"] = node_path
        code, out = run_cmd(cmd, timeout=CHECK_TIMEOUTS.get(name, 300), env=env)
        add(name, code, out)
    return results


def compare_doc():
    checks, data_fails = docnums.build_facts()
    raw = DOC.read_text(encoding="utf-8")
    lines = [l.rstrip("\r\n") for l in raw.splitlines(keepends=True)]
    mismatches, missing, matched = docnums.evaluate(lines, checks)
    return checks, data_fails, mismatches, missing, matched, raw


def print_doc_problems(mismatches, missing, data_fails):
    for msg in list(data_fails) + list(missing):
        print("  " + msg)
    for m in mismatches:
        print(f"  docs/WALKTHROUGH.md line {m['line_no']}: {docnums.mismatch_label(m)}")
        print(f"    line: {m['line']}")
        print(f"    old value: {m['old']}")
        print(f"    new value: {m['new']}")


def apply_doc_updates(mismatches):
    """Rewrite only the changed figure substrings. All other bytes stay identical."""
    raw = DOC.read_text(encoding="utf-8")
    raw_lines = raw.splitlines(keepends=True)
    by_line = {}
    for m in mismatches:
        by_line.setdefault(m["line_no"] - 1, []).append(m)
    changed = 0
    for idx, edits in by_line.items():
        line = raw_lines[idx]
        ending = ""
        content = line
        if content.endswith("\r\n"):
            content, ending = content[:-2], "\r\n"
        elif content.endswith("\n") or content.endswith("\r"):
            content, ending = content[:-1], content[-1]
        for e in sorted(edits, key=lambda x: x["start"], reverse=True):
            content = content[:e["start"]] + e["new"] + content[e["end"]:]
            changed += 1
        raw_lines[idx] = content + ending
    write_text_atomic(DOC, "".join(raw_lines), newline="")
    for m in sorted(mismatches, key=lambda x: (x["line_no"], x["start"])):
        print(f"  UPDATE docs/WALKTHROUGH.md line {m['line_no']}: {docnums.mismatch_label(m)}: {m['old']} -> {m['new']}")
    print(f"docs/WALKTHROUGH.md: rewrote {changed} figure(s) on {len(by_line)} line(s); all other text untouched")
    return changed


def pass_line(as_of, results):
    notes = [r["note"] for r in results if r["ok"] and r["note"]]
    extra = f"; {notes[0]}" if notes else ""
    return f"refresh.py: PASS (doc figures match fresh data, as_of {as_of}{extra})"


def run_refresh(args):
    if not fetch_checks():
        return 1
    as_of = rebuild_derived()
    if not build_provenance():
        return 1
    freshness_ok, freshness_changed = build_freshness()
    if not freshness_ok:
        return 1
    if not build_exports():
        return 1
    if freshness_changed:
        print("refresh.py: freshness changed; rebuild provenance and exports with the fresh freshness file", flush=True)
        if not build_provenance():
            return 1
        if not build_exports():
            return 1

    if args.update_doc:
        # Rewrite only changed figures first, then run the whole check set once.
        checks, data_fails, mismatches, missing, matched, _raw = compare_doc()
        if data_fails or missing:
            print("refresh.py: 4/4 compare docs/WALKTHROUGH.md with fresh data")
            print_doc_problems(mismatches, missing, data_fails)
            print("refresh.py: FAIL (doc wording or data guard changed; cannot update automatically)")
            return 1
        if mismatches:
            print("refresh.py: update docs/WALKTHROUGH.md figures")
            apply_doc_updates(mismatches)
        else:
            print("refresh.py: docs/WALKTHROUGH.md figures already match fresh data")

        node_path, _installed = find_jsdom()
        results = run_all_checks(node_path)
        print("refresh.py: 4/4 confirm docs/WALKTHROUGH.md with fresh data", flush=True)
        checks, data_fails, mismatches, missing, matched, _raw = compare_doc()
        if data_fails or missing or mismatches:
            print("refresh.py: FAIL (doc figures still do not match after update)")
            print_doc_problems(mismatches, missing, data_fails)
            return 1
        if not all(r["ok"] for r in results):
            print("refresh.py: FAIL (one or more checks failed; doc figures match)")
            return 1
        print(pass_line(as_of, results))
        return 0

    # Default mode: run every check, then compare the doc figures.
    node_path, _installed = find_jsdom()
    results = run_all_checks(node_path)
    print("refresh.py: 4/4 compare docs/WALKTHROUGH.md with fresh data")
    checks, data_fails, mismatches, missing, matched, _raw = compare_doc()
    if mismatches or missing or data_fails:
        print_doc_problems(mismatches, missing, data_fails)
        print("refresh.py: FAIL (doc figures are out of date; doc was not rewritten; run with --update-doc)")
        return 1
    if not all(r["ok"] for r in results):
        print("refresh.py: FAIL (one or more checks failed; doc figures match)")
        return 1
    print(pass_line(as_of, results))
    return 0


def snapshot_committed_files():
    files = (
        sorted((ROOT / "data").glob("*.json"))
        + sorted((ROOT / "data" / "companies").glob("*.json"))
        + [ROOT / "sitemap.xml", ROOT / "robots.txt", DOC,
           ROOT / "tests" / "fixtures" / "dom_snapshot.json",
           ROOT / "tests" / "fixtures" / "dom_snapshot_expected.json"]
    )
    return {p: (p.read_bytes() if p.is_file() else None) for p in files}


def restore_committed_files(snap):
    restored = []
    for p, data in snap.items():
        if data is None:
            if p.exists():
                p.unlink()
                restored.append(str(p.relative_to(ROOT)))
            continue
        if not p.is_file() or p.read_bytes() != data:
            tmp = p.with_name(p.name + ".rollback.tmp")
            tmp.write_bytes(data)
            os.replace(tmp, p)
            restored.append(str(p.relative_to(ROOT)))
    return restored


def main():
    ap = argparse.ArgumentParser(description="Refresh Smallcap Codex data and checks.")
    ap.add_argument("--update-doc", action="store_true", help="rewrite only changed figures in docs/WALKTHROUGH.md, then run checks")
    args = ap.parse_args()
    os.chdir(ROOT)
    snap = snapshot_committed_files()
    try:
        code = run_refresh(args)
    except BaseException as e:  # noqa: BLE001
        restored = restore_committed_files(snap)
        if restored:
            print(f"refresh.py: restored committed files after failed run: {', '.join(restored)}")
        if isinstance(e, subprocess.TimeoutExpired):
            print(f"refresh.py: FAIL (command timed out: {e.cmd})")
            return 1
        if isinstance(e, Exception):
            print(f"refresh.py: FAIL ({e})")
            return 1
        raise
    if code != 0:
        restored = restore_committed_files(snap)
        if restored:
            print(f"refresh.py: restored committed files after failed run: {', '.join(restored)}")
    return code


if __name__ == "__main__":
    try:
        sys.exit(main())
    except subprocess.TimeoutExpired as e:
        print(f"refresh.py: FAIL (command timed out: {e.cmd})")
        sys.exit(1)
