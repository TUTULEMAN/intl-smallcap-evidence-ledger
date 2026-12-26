#!/usr/bin/env python3
"""Live figure check for Smallcap Codex.

Starts the site locally, loads it in headless Chromium, clicks all 11 views and
collects every visible number with its view and label. Each rendered figure is
traced back to data/*.json through the rendering code in app.js: the script
serves an instrumented copy of app.js that records the source expression and
the data-backed values behind every number. The installed app.js is not changed.

The check fails when:
  * a visible number has no source in data/*.json,
  * a source value and the rendered value differ,
  * a hard-coded number in app.js or index.html appears on screen with no data.

It also checks these standing rules:
  * every stamped string field renders the exact full ordered set of numbers in
    the stored string (one matching member is not enough),
  * every filtered ledger state (decision only, country only, text and all
    combined states) is driven in the browser, clicked, and must open a note
    naming a provenance record that exists, holds the shown value and has a
    field path that names that filter state,
  * no rendered figure sentence ends in a cut decimal or a dangling operator,
  * every market cap or free float whose data note names a third-party quote page
    carries the third-party label on the page,
  * a capped scene count is never shown as exact (it must read "at least N"),
  * the owner line reads exactly "Max Le · Chicago, Illinois, USA",
  * every one of the 11 views contains no phone number and no email address,
    including tel: and mailto: links.

Ignored elements (names, section numbers, narrative constants) are listed in
this script with a one-line reason and printed as a count on success.

With --offline HTML it audits the self-contained offline bundle over file:// in
headless Chromium: it reads the bundled data and app code, requires bundled data
to match data/*.json, and fails on any failed or non-file request.

The browser runner lives in scripts/live_figures_runner.js and its view
extraction in scripts/live_figures_extract.js.

Run:  python3 scripts/check_live_figures.py
      python3 scripts/check_live_figures.py --offline dist/smallcap-codex-offline.html
Requires Node with Playwright (headless Chromium) and acorn. If the npm packages
are missing, the script installs them once into ~/.cache/smallcap-codex-live-node.
"""
import argparse
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = Path(__file__).resolve().parent
RUNNER_JS_PATH = SCRIPTS_DIR / "live_figures_runner.js"
EXTRACT_JS_PATH = SCRIPTS_DIR / "live_figures_extract.js"


def find_module(dirs, name):
    for d in dirs:
        p = Path(d) / name
        if p.is_dir() and (p / "package.json").exists():
            return p
        if p.with_suffix(".js").exists():
            return p.with_suffix(".js")
    return None


def module_dirs():
    out = []
    for part in os.environ.get("NODE_PATH", "").split(os.pathsep):
        if part:
            out.append(part)
    out += [str(ROOT / "node_modules"),
            str(Path.home() / ".cache" / "smallcap-codex-node" / "node_modules"),
            str(Path.home() / ".cache" / "smallcap-codex-live-node" / "node_modules")]
    return out


def ensure_modules():
    dirs = module_dirs()
    pw = find_module(dirs, "playwright")
    acorn = find_module(dirs, "acorn")
    if pw and acorn:
        return pw, acorn
    cache = Path.home() / ".cache" / "smallcap-codex-live-node"
    print(f"check_live_figures.py: installing playwright and acorn once into {cache}", flush=True)
    env = os.environ.copy()
    env["PLAYWRIGHT_SKIP_BROWSER_DOWNLOAD"] = "1"
    try:
        subprocess.run(
            ["npm", "install", "--prefix", str(cache), "--no-audit", "--no-fund", "playwright", "acorn"],
            capture_output=True, text=True, timeout=300, env=env,
        )
    except Exception as e:  # noqa: BLE001
        print(f"check_live_figures.py: FAIL install failed: {e}")
        return None, None
    dirs = [str(cache / "node_modules")] + module_dirs()
    return find_module(dirs, "playwright"), find_module(dirs, "acorn")


def find_chromium():
    env = os.environ.get("SMALLCAP_CHROMIUM")
    if env and Path(env).is_file():
        return env
    home_cache = Path(os.environ.get("PLAYWRIGHT_BROWSERS_PATH") or (Path.home() / ".cache" / "ms-playwright"))
    patterns = [
        "chromium-*/chrome-linux64/chrome",
        "chromium-*/chrome-linux/chrome",
        "chromium_headless_shell-*/chrome-headless-shell-linux64/chrome-headless-shell",
        "chromium_headless_shell-*/chrome-headless-shell-linux/chrome-headless-shell",
    ]
    found = []
    for pat in patterns:
        found.extend(home_cache.glob(pat))
    return str(sorted(found)[-1]) if found else ""


def build_env(pw, acorn):
    env = os.environ.copy()
    env["LIVE_PLAYWRIGHT"] = str(pw)
    env["LIVE_ACORN"] = str(acorn)
    chrome = find_chromium()
    if chrome:
        env["LIVE_CHROMIUM"] = chrome
    libs = [Path("/tmp/apt/sysroot/usr/lib/x86_64-linux-gnu"), Path("/tmp/apt/sysroot/lib/x86_64-linux-gnu")]
    libs = [str(p) for p in libs if p.is_dir()]
    if libs:
        old = env.get("LD_LIBRARY_PATH", "")
        env["LD_LIBRARY_PATH"] = os.pathsep.join(libs + ([old] if old else []))
    if Path("/tmp/fonts.conf").is_file():
        env["FONTCONFIG_FILE"] = "/tmp/fonts.conf"
    return env


def q(s, limit=180):
    s = str(s if s is not None else "").replace("\n", " ").replace("\r", " ").replace('"', "'")
    return s if len(s) <= limit else s[:limit - 3] + "..."


def main():
    ap = argparse.ArgumentParser(description="Audit rendered figures in Smallcap Codex.")
    ap.add_argument("--offline", metavar="HTML", help="audit a self-contained offline HTML file over file://")
    args = ap.parse_args()
    offline = None
    if args.offline:
        offline = Path(args.offline)
        if not offline.is_file():
            print(f"check_live_figures.py: FAIL (offline file not found: {args.offline})")
            return 1
        offline = offline.resolve()
    if not RUNNER_JS_PATH.is_file() or not EXTRACT_JS_PATH.is_file():
        print("check_live_figures.py: FAIL (missing runner files scripts/live_figures_runner.js or scripts/live_figures_extract.js)")
        return 1
    pw, acorn = ensure_modules()
    if not pw or not acorn:
        print("check_live_figures.py: FAIL (Node packages playwright and acorn are not available)")
        return 1
    env = build_env(pw, acorn)
    env["LIVE_EXTRACT"] = str(EXTRACT_JS_PATH)
    with tempfile.TemporaryDirectory(prefix="smallcap-codex-live-") as tmp:
        runner = Path(tmp) / "live_runner.js"
        runner.write_text(RUNNER_JS_PATH.read_text(encoding="utf-8"), encoding="utf-8")
        cmd = ["node", str(runner), str(ROOT)] + ([str(offline)] if offline else [])
        try:
            r = subprocess.run(cmd, capture_output=True, text=True, env=env, timeout=240)
        except FileNotFoundError:
            print("check_live_figures.py: FAIL (node not found on PATH)")
            return 1
        except subprocess.TimeoutExpired:
            print("check_live_figures.py: FAIL (headless Chromium check timed out after 240 seconds)")
            return 1
    if r.returncode != 0 or not r.stdout.strip():
        tail = (r.stderr or r.stdout or "").strip().splitlines()
        msg = tail[-1] if tail else "no output"
        if "error while loading shared libraries" in (r.stderr or "") or "libnss" in (r.stderr or ""):
            msg += " (Chromium libraries missing; install Playwright system dependencies)"
        print(f"check_live_figures.py: FAIL (runner exit {r.returncode}: {msg[:400]})")
        return 1
    try:
        data = json.loads(r.stdout)
    except json.JSONDecodeError as e:
        print(f"check_live_figures.py: FAIL (cannot parse runner output: {e})")
        return 1

    failures = list(data.get("failures", []))
    owner = data.get("ownerLine", {})
    phone_hits = data.get("phoneHits", [])
    email_hits = data.get("emailHits", [])
    page_errors = data.get("pageErrors", [])
    views_seen = data.get("viewsSeen", [])
    expected_views = data.get("expectedViews", [])
    total = data.get("totalTokens", 0)
    matched = data.get("matched", 0)
    ignored = data.get("ignoredCount", 0)

    if views_seen != expected_views:
        missing = [v for v in expected_views if v not in views_seen]
        failures.append({
            "view": "all views", "viewName": "All views", "label": "Views clicked",
            "expected": f"{len(expected_views)} views", "actual": f"{len(views_seen)} views" + (f", missing {missing}" if missing else ""),
            "why": "not every view rendered in headless Chromium",
        })
    for err in page_errors:
        failures.append({
            "view": "page", "viewName": "Page console", "label": "Browser error",
            "expected": "no console or page errors", "actual": err, "why": "browser reported an error while rendering",
        })
    if data.get("contactViews") != len(expected_views):
        failures.append({
            "view": "all views", "viewName": "All views", "label": "Contact rule views",
            "expected": f"contact rule scanned all {len(expected_views)} views",
            "actual": f"scanned {data.get('contactViews')} views",
            "why": "contact rule did not run on every view",
        })
    owner_ok = bool(owner.get("pass"))
    contact_ok = not phone_hits and not email_hits and data.get("contactViews") == len(expected_views)
    n_fail = len(failures) + (0 if owner_ok else 1) + (0 if contact_ok else 1)

    print(f"check_live_figures.py: {len(views_seen)} views loaded in headless Chromium; {total} visible numbers collected")
    if offline:
        print(f"check_live_figures.py: offline copy: {offline} (loaded over file://)")
    for f in failures:
        print(f"  FAIL view=\"{q(f.get('viewName') or f.get('view'))}\" label=\"{q(f.get('label'))}\" expected=\"{q(f.get('expected'))}\" actual=\"{q(f.get('actual'))}\" - {q(f.get('why'), 200)}")
    sent_fails = sum(1 for f in failures if f.get("kind") == "sentence")
    tp_fails = sum(1 for f in failures if f.get("kind") == "third-party")
    cap_fails = sum(1 for f in failures if f.get("kind") == "capped")
    bind_fails = sum(1 for f in failures if f.get("kind") == "binding")
    fl_fails = sum(1 for f in failures if f.get("kind") == "filtered ledger")
    fl_states = data.get("filteredStates", [])
    print(f"check_live_figures.py: string field bindings: {'FAIL' if bind_fails else 'PASS'} ({data.get('stringBindingsChecked', 0)} stamped string field elements checked as full ordered number lists and rendered words)")
    print(f"check_live_figures.py: filtered ledger count: {'FAIL' if fl_fails else 'PASS'} ({len(fl_states)} filter states clicked; each note must name an existing record holding the shown value)")
    print(f"check_live_figures.py: figure sentences: {'FAIL' if sent_fails else 'PASS'} ({data.get('sentencesChecked', 0)} sentences checked; no cut decimal or dangling operator)")
    print(f"check_live_figures.py: third-party labels: {'FAIL' if tp_fails else 'PASS'} ({data.get('thirdPartyChecked', 0)} quote-page figures checked in Thesis contracts)")
    print(f"check_live_figures.py: capped scene counts: {'FAIL' if cap_fails else 'PASS'} ({data.get('sceneCountChecked', 0)} checked assets; {data.get('cappedSceneCounts', 0)} capped count(s) must read 'at least N')")
    if owner_ok:
        print("check_live_figures.py: owner line: PASS (reads exactly \"Max Le · Chicago, Illinois, USA\")")
    else:
        print(f"check_live_figures.py: owner line: FAIL (expected \"Max Le · Chicago, Illinois, USA\", actual \"{q(owner.get('actual'))}\")")
    if contact_ok:
        print(f"check_live_figures.py: contact rule: PASS ({data.get('contactViews')} views checked; no phone number and no email address, including tel: and mailto: links)")
    else:
        bits = []
        if data.get("contactViews") != len(expected_views):
            bits.append(f"contact scan ran on {data.get('contactViews')} of {len(expected_views)} views")
        if phone_hits:
            bits.append("phone: " + ", ".join(sorted(set(phone_hits))))
        if email_hits:
            bits.append("email: " + ", ".join(sorted(set(email_hits))))
        print("check_live_figures.py: contact rule: FAIL (" + "; ".join(bits) + ")")
    if offline:
        failed_reqs = data.get("failedRequests", [])
        external_reqs = data.get("externalRequests", [])
        reqs = data.get("requests", [])
        net_fail = sum(1 for f in failures if f.get("kind") == "network")
        if net_fail == 0:
            print(f"check_live_figures.py: offline network: PASS (0 failed requests, 0 external requests; {len(reqs)} local file request(s))")
        else:
            print(f"check_live_figures.py: offline network: FAIL ({net_fail} network failures; {len(failed_reqs)} failed requests, {len(external_reqs)} external requests)")
    rules = data.get("ignoredRules", {})
    print(f"check_live_figures.py: ignored elements: {ignored} ({len(rules)} rules)")
    for key, count in sorted(rules.items(), key=lambda kv: (-kv[1], kv[0])):
        if " :: " in key:
            name, reason = key.split(" :: ", 1)
        else:
            name, reason = key, ""
        print(f"  ignored {count:>3}: {name} - {reason}")
    mode_txt = ", offline file://" if offline else ""
    if n_fail:
        print(f"check_live_figures.py: FAIL ({len(views_seen)} views, {matched} figures matched, {ignored} ignored elements, {n_fail} failures{mode_txt})")
        return 1
    print(f"check_live_figures.py: PASS ({len(views_seen)} views, {matched} figures matched, {ignored} ignored elements, 0 failures{mode_txt})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
