#!/usr/bin/env python3
"""Playwright pass over the reachable stranger states in Smallcap Codex.

States checked across all 11 views:
  * view opened without a hash (default What changed)
  * view opened by hash deep link
  * unknown hash, cold and changed from each of the 11 views
  * reload mid-view on all 11 views (ledger reloaded with a filter active)
  * ledger decision + country + search that match nothing
  * company with no physical check (Thesis contracts)
  * asset with no physical check (Physical Reality)
  * online page loaded, then browser network off, all 11 views
  * offline bundle over file:// with browser network off, all 11 views

Each state must show its short true sentence, a non-empty view, and no console
or page error. Failures print the state, view, expected and actual values.
Run: python3 scripts/check_ui_states.py
"""
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS))
import check_live_figures as clf  # noqa: E402


def main():
    runner = SCRIPTS / "ui_states_runner.js"
    offline = ROOT / "dist" / "smallcap-codex-offline.html"
    if not runner.is_file():
        print(f"check_ui_states.py: FAIL (missing runner {runner})")
        return 1
    if not offline.is_file():
        print(f"check_ui_states.py: FAIL (offline bundle not found: {offline}; run make_offline_bundle.py first)")
        return 1
    pw, acorn = clf.ensure_modules()
    if not pw or not acorn:
        print("check_ui_states.py: FAIL (Node packages playwright and acorn are not available)")
        return 1
    env = clf.build_env(pw, acorn)
    try:
        r = subprocess.run(
            ["node", str(runner), str(ROOT), str(offline)],
            capture_output=True, text=True, env=env, timeout=300,
        )
    except FileNotFoundError:
        print("check_ui_states.py: FAIL (node not found on PATH)")
        return 1
    except subprocess.TimeoutExpired:
        print("check_ui_states.py: FAIL (Playwright state pass timed out after 300 seconds)")
        return 1
    if r.returncode != 0 or not (r.stdout or "").strip():
        tail = ((r.stderr or "") + "\n" + (r.stdout or "")).strip().splitlines()
        msg = tail[-1] if tail else "no output"
        print(f"check_ui_states.py: FAIL (runner exit {r.returncode}: {msg[:500]})")
        return 1
    try:
        data = json.loads(r.stdout)
    except json.JSONDecodeError as e:
        print(f"check_ui_states.py: FAIL (cannot parse runner output: {e})")
        return 1
    failures = data.get("failures", [])
    counts = data.get("stateCounts", {})
    for state in counts:
        print(f'check_ui_states.py: state "{state}": PASS ({counts[state]} check(s))')
    for f in failures:
        def q(x):
            return str(x).replace("\n", " ").replace('"', "'")
        print(
            f'  FAIL state="{q(f.get("state"))}" view="{q(f.get("view"))}" '
            f'expected="{q(f.get("expected"))}" actual="{q(f.get("actual"))}" - {q(f.get("why"))}'
        )
    if failures:
        print(f"check_ui_states.py: FAIL ({data.get('passed', 0)} checks passed, {len(failures)} failures, {len(data.get('consoleErrors', []))} console errors)")
        return 1
    ob = data.get("offlineBundle", {})
    print(
        f"check_ui_states.py: PASS ({data.get('passed', 0)} checks across {data.get('views', 11)} views; "
        f"0 console errors; offline bundle loaded over file:// with network off, "
        f"{ob.get('requests', 0)} file request(s), {len(ob.get('externalRequests', []))} external request(s))"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
