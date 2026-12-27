#!/usr/bin/env python3
"""Browser proof for the Freshness view against the public Pages URL.

Default target is https://tutuleman.github.io/intl-smallcap-evidence-ledger/ (not a local
server). At 1440x900 and 390x844 this proof checks:
  * band and status counts match live data/freshness.json and come first;
  * every stale row and every unknown row is shown, with company, date, age,
    window and source link;
  * the 20 oldest rows match live data and each links to its company page;
  * one stale row (E01, Nittetsu Mining) shows its source link, opens its company
    page on click, and browser Back returns to #freshness;
  * the pinned no-stale date from live data shows the named nothing-stale
    sentence from live data/site.json and zero stale rows;
  * console errors and horizontal overflow at 390 wide (and the same checks at
    1440x900).

Failures are reported under three endings: missing, blank and stuck.
Run: python3 scripts/check_freshness_ui.py [--url URL]
Exit 0 = every check passes, 0 console errors, no overflow at 390 wide.
"""
import argparse
import json
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS))
import check_live_figures as clf  # noqa: E402

PUBLIC_URL = "https://tutuleman.github.io/intl-smallcap-evidence-ledger/"
EXPECTED = (
    "Expected on the public Pages URL at 1440x900 and 390x844: #freshness shows band and status counts first, "
    "every stale row and every unknown row with company, date, age, window and source link, and the 20 oldest rows "
    "each linked to a company page; one stale row's source link is shown, clicking its company opens that company "
    "page and Back returns to #freshness; the pinned no-stale date shows the named nothing-stale sentence and zero "
    "stale rows; 0 console errors and no horizontal overflow at 390 wide."
)


def clean(value):
    return " ".join(str(value if value is not None else "").split())


def fetch_json(base, rel):
    url = base.rstrip("/") + "/" + rel + "?live=" + str(time.time_ns())
    req = urllib.request.Request(url, headers={
        "Cache-Control": "no-cache",
        "Pragma": "no-cache",
        "User-Agent": "smallcap-codex-freshness-proof",
    })
    with urllib.request.urlopen(req, timeout=30) as resp:
        if resp.status != 200:
            raise RuntimeError(f"GET {url} returned {resp.status}")
        return json.loads(resp.read().decode("utf-8"))


def expected_rows(freshness):
    rows = freshness.get("rows") or []
    stale = [r["id"] for r in rows if r.get("status") == "stale"]
    unknown = [r["id"] for r in rows if r.get("status") == "unknown"]
    dated = sorted(
        [r for r in rows if r.get("date")],
        key=lambda r: (r["date"], r["id"]),
    )
    oldest = [r["id"] for r in dated[: freshness.get("oldest_limit", 0)]]
    return stale, unknown, oldest


def main():
    parser = argparse.ArgumentParser(description="Prove the Freshness view in a real browser against the public URL.")
    parser.add_argument("--url", default=PUBLIC_URL, help=f"site base URL (default public Pages {PUBLIC_URL})")
    args = parser.parse_args()
    base = args.url if args.url.endswith("/") else args.url + "/"
    print("check_freshness_ui.py: " + EXPECTED)
    print(f"check_freshness_ui.py: target {base}")
    runner = SCRIPTS / "freshness_ui_runner.js"
    if not runner.is_file():
        print(f"check_freshness_ui.py: FAIL [ending 1: missing] runner {runner} not found")
        return 1
    try:
        live_freshness = fetch_json(base, "data/freshness.json")
        live_site = fetch_json(base, "data/site.json")
    except Exception as exc:  # noqa: BLE001
        print(f"check_freshness_ui.py: FAIL [ending 1: missing] cannot fetch live data from {base}: {exc}")
        return 1
    pw, acorn = clf.ensure_modules()
    if not pw or not acorn:
        print("check_freshness_ui.py: FAIL [ending 1: missing] Node packages playwright and acorn are not available")
        return 1
    env = clf.build_env(pw, acorn)
    try:
        proc = subprocess.run(
            ["node", str(runner), base],
            cwd=str(ROOT), capture_output=True, text=True, env=env, timeout=240,
        )
    except FileNotFoundError:
        print("check_freshness_ui.py: FAIL [ending 1: missing] node not found on PATH")
        return 1
    except subprocess.TimeoutExpired:
        print("check_freshness_ui.py: FAIL [ending 3: stuck] headless Chromium freshness proof timed out after 240 seconds")
        return 1
    if proc.returncode != 0 or not (proc.stdout or "").strip():
        tail = ((proc.stderr or "") + "\n" + (proc.stdout or "")).strip().splitlines()
        msg = tail[-1] if tail else "no output"
        ending = "missing" if "not found" in msg.lower() or "returned 404" in msg.lower() else "stuck"
        label = {"missing": "ending 1: missing", "stuck": "ending 3: stuck"}[ending]
        print(f"check_freshness_ui.py: FAIL [{label}] runner exit {proc.returncode}: {msg[:500]}")
        return 1
    try:
        data = json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        print(f"check_freshness_ui.py: FAIL [ending 1: missing] cannot parse runner output: {exc}")
        return 1

    endings = {"missing": [], "blank": [], "stuck": []}
    passes = []

    def missing(msg):
        endings["missing"].append(msg)

    def blank(msg):
        endings["blank"].append(msg)

    def stuck(msg):
        stuck_list = endings["stuck"]
        stuck_list.append(msg)

    def expect(label, actual, expected, ending="missing"):
        if actual != expected:
            endings[ending].append(f"{label}: expected {expected!r}, actual {actual!r}")
            return False
        return True

    stale_ids, unknown_ids, oldest_ids = expected_rows(live_freshness)
    summary = live_freshness.get("summary", {})
    live_status = {k: str(v) for k, v in (summary.get("status") or {}).items()}
    live_bands = {k: str(v) for k, v in (summary.get("bands") or {}).items()}
    pinned = live_freshness.get("pinned") or {}
    pin_summary = pinned.get("summary", {})
    pin_status = {k: str(v) for k, v in (pin_summary.get("status") or {}).items()}
    pin_bands = {k: str(v) for k, v in (pin_summary.get("bands") or {}).items()}
    pin_dated = [r for r in (pinned.get("rows") or []) if r.get("date")]
    pin_oldest_count = min(live_freshness.get("oldest_limit", 0), len(pin_dated))
    target_row = next(
        (r for r in (live_freshness.get("rows") or []) if r.get("id") == "E01" and r.get("status") == "stale" and r.get("company_id")),
        None,
    )
    if target_row is None:
        target_row = next(
            (r for r in (live_freshness.get("rows") or []) if r.get("status") == "stale" and r.get("company_id")),
            None,
        )
    if target_row is None:
        missing("live data/freshness.json has no stale row with a company page")
    sentence = clean(live_site.get("freshness_nothing_stale"))
    if not sentence:
        missing("live data/site.json has no freshness_nothing_stale sentence")

    vp_data = data.get("viewports") if isinstance(data.get("viewports"), dict) else {}
    if set(vp_data.keys()) != {"1440x900", "390x844"}:
        missing(f"runner viewports expected 1440x900 and 390x844, actual {sorted(vp_data.keys())}")
    console_errors = data.get("consoleErrors") or []
    overflow_report = {}
    target_report = {}
    pinned_report = {}
    for name, width, height in (("1440x900", 1440, 900), ("390x844", 390, 844)):
        vp = vp_data.get(name)
        if not isinstance(vp, dict):
            missing(f"{name}: runner results missing")
            continue
        vinfo = vp.get("viewport") or {}
        expect(f"{name} viewport", (vinfo.get("width"), vinfo.get("height")), (width, height), "stuck")
        for flow in vp.get("flowErrors") or []:
            end = flow.get("ending") if isinstance(flow, dict) else "stuck"
            msg = flow.get("message") if isinstance(flow, dict) else str(flow)
            if end not in endings:
                end = "stuck"
            endings[end].append(f"{name}: {msg}")
        fresh = vp.get("fresh")
        if not isinstance(fresh, dict):
            missing(f"{name}: Freshness snapshot missing")
            continue
        expect(f"{name} Freshness h1", fresh.get("h1"), "Freshness")
        expect(f"{name} Freshness hash", fresh.get("hash"), "#freshness")
        expect(f"{name} band counts match live data", fresh.get("bandCounts"), live_bands)
        expect(f"{name} status counts match live data", fresh.get("statusCounts"), live_status)
        expect(f"{name} counts come before stale rows", fresh.get("countsFirst"), True)
        if fresh.get("nothingPresent"):
            blank(f"{name}: nothing-stale sentence rendered while stale rows exist")
        if fresh.get("staleIds") != stale_ids:
            missing(f"{name}: stale rows expected {len(stale_ids)} ids matching live freshness.json, actual {len(fresh.get('staleIds') or [])}")
        else:
            passes.append(f"{name}: all {len(stale_ids)} stale rows shown in live order")
        if fresh.get("unknownIds") != unknown_ids:
            missing(f"{name}: unknown rows expected {len(unknown_ids)} ids matching live freshness.json, actual {len(fresh.get('unknownIds') or [])}")
        else:
            passes.append(f"{name}: all {len(unknown_ids)} unknown rows shown in live order")
        if fresh.get("oldestIds") != oldest_ids:
            missing(f"{name}: oldest rows expected {oldest_ids}, actual {fresh.get('oldestIds')}")
        oldest_links = fresh.get("oldestLinks") or []
        if len(oldest_links) != len(oldest_ids) or any(not str(h).startswith("#company/") for h in oldest_links):
            missing(f"{name}: every oldest row must link to its company page, actual links {oldest_links[:5]}")
        else:
            passes.append(f"{name}: all {len(oldest_links)} oldest rows link to company pages")
        wt = fresh.get("windowTable") or []
        exp_wt = [
            {"kind": w.get("kind"), "kindText": w.get("kind"), "days": str(w.get("days")), "reason": clean(w.get("reason"))}
            for w in (live_freshness.get("window_table") or [])
        ]
        if wt != exp_wt:
            missing(f"{name}: refresh window table differs from live data/freshness.json")
        else:
            passes.append(f"{name}: refresh window table matches live data ({len(exp_wt)} kinds)")
        row = fresh.get("targetRow")
        if not isinstance(row, dict):
            missing(f"{name}: stale row {target_row.get('id') if target_row else '?'} was not shown")
        elif target_row is not None:
            rid = target_row["id"]
            expect(f"{name} stale row {rid} company", row.get("company"), clean(target_row.get("company")))
            expect(f"{name} stale row {rid} kind", row.get("kind"), target_row.get("kind"))
            expect(f"{name} stale row {rid} date", row.get("date"), str(target_row.get("date")))
            expect(f"{name} stale row {rid} age", row.get("age"), f"{target_row.get('age_days')} days")
            expect(f"{name} stale row {rid} window", row.get("window"), f"{target_row.get('window_days')} days")
            expect(f"{name} stale row {rid} status", row.get("statusText"), target_row.get("status"))
            expect(f"{name} stale row {rid} company link", row.get("companyHref"), f"#company/{target_row.get('company_id')}")
            expect(f"{name} stale row {rid} source link", row.get("sourceHref"), target_row.get("source_url"))
            if not row.get("hasSourceLink") or clean(target_row.get("source_title")) not in clean(row.get("sourceText")):
                missing(f"{name}: stale row {rid} source link text missing {target_row.get('source_title')!r}, actual {row.get('sourceText')!r}")
            target_report[name] = {
                "id": rid, "company": row.get("company"), "date": row.get("date"), "age": row.get("age"),
                "window": row.get("window"), "source": row.get("sourceHref"), "sourceText": row.get("sourceText"),
            }
        if target_row is not None:
            clicked = vp.get("clicked")
            if not isinstance(clicked, dict):
                stuck(f"{name}: stale row company link click produced no company page")
            else:
                expect(f"{name} click-through company id", clicked.get("companyId"), target_row.get("company_id"), "stuck")
                expect(f"{name} click-through hash", clicked.get("hash"), f"#company/{target_row.get('company_id')}", "stuck")
                expect(f"{name} click-through h1", clicked.get("h1"), clean(target_row.get("company")), "stuck")
                expect(f"{name} click-through not-found screen", clicked.get("notFound"), False, "stuck")
            back = vp.get("back")
            if not isinstance(back, dict):
                stuck(f"{name}: browser Back from company page produced no Freshness view")
            else:
                expect(f"{name} Back h1", back.get("h1"), "Freshness", "stuck")
                expect(f"{name} Back hash", back.get("hash"), "#freshness", "stuck")
                if not back.get("staleRows"):
                    missing(f"{name}: Freshness after Back shows no stale rows")
        overflow = (fresh.get("viewport") or {})
        overflow_report[name] = {"fresh": overflow.get("overflow"), "innerWidth": overflow.get("innerWidth")}
        if overflow.get("innerWidth") != width:
            stuck(f"{name}: innerWidth expected {width}, actual {overflow.get('innerWidth')}")
        if (width == 390 or width == 1440) and (overflow.get("overflow") or 0) > 1:
            stuck(f"{name}: horizontal overflow {overflow.get('overflow')}px at {width} wide")
        pin = vp.get("pinned")
        if not isinstance(pin, dict):
            missing(f"{name}: pinned Freshness snapshot missing")
            continue
        expect(f"{name} pinned h1", pin.get("h1"), "Freshness")
        expect(f"{name} pinned date", pin.get("pinnedDate"), pinned.get("today"))
        expect(f"{name} pinned sentence", pin.get("sentence"), sentence)
        expect(f"{name} pinned sentence visible", pin.get("nothingVisible"), True)
        expect(f"{name} pinned stale rows", pin.get("staleRows"), 0)
        expect(f"{name} pinned stale count", pin.get("statusCounts", {}).get("stale"), pin_status.get("stale"))
        expect(f"{name} pinned status counts match live pinned data", pin.get("statusCounts"), pin_status)
        expect(f"{name} pinned band counts match live pinned data", pin.get("bandCounts"), pin_bands)
        expect(f"{name} pinned unknown rows", pin.get("unknownRows"), pin_summary.get("status", {}).get("unknown"))
        expect(f"{name} pinned oldest row count", pin.get("oldestRows"), pin_oldest_count)
        expect(f"{name} pinned counts first", pin.get("countsFirst"), True)
        pv = pin.get("viewport") or {}
        overflow_report[name]["pinned"] = pv.get("overflow")
        if (pv.get("overflow") or 0) > 1:
            stuck(f"{name}: pinned horizontal overflow {pv.get('overflow')}px at {width} wide")
        pinned_report[name] = {
            "date": pin.get("pinnedDate"), "sentence": pin.get("sentence"),
            "staleRows": pin.get("staleRows"), "unknownRows": pin.get("unknownRows"), "oldestRows": pin.get("oldestRows"),
        }
        if not any(isinstance(x, str) and x.startswith(f"{name}:") for x in endings["missing"]) and not any(isinstance(x, str) and x.startswith(f"{name}:") for x in endings["blank"]) and not any(isinstance(x, str) and x.startswith(f"{name}:") for x in endings["stuck"]):
            passes.append(f"{name}: Freshness counts, rows, window table, source link, click-through, Back and pinned sentence all pass")

    if console_errors:
        for err in console_errors:
            stuck(f"console/page/request error: {err}")
    if not console_errors:
        passes.append("0 console errors across both viewports")

    for ending, label in (("missing", "ending 1: missing"), ("blank", "ending 2: blank"), ("stuck", "ending 3: stuck")):
        if endings[ending]:
            for msg in endings[ending]:
                print(f"check_freshness_ui.py: FAIL [{label}] {msg}")
        else:
            print(f"check_freshness_ui.py: {label}: PASS (0)")

    if any(endings.values()):
        print(
            f"check_freshness_ui.py: FAIL ({len(endings['missing'])} missing, {len(endings['blank'])} blank, "
            f"{len(endings['stuck'])} stuck; {len(console_errors)} console errors; target {base})"
        )
        return 1

    tr = target_report.get("390x844") or target_report.get("1440x900") or {}
    pr = pinned_report.get("390x844") or pinned_report.get("1440x900") or {}
    print(
        f"check_freshness_ui.py: PASS (public URL {base}; 1440x900 and 390x844; bands {live_bands}; status {live_status}; "
        f"stale rows {len(stale_ids)}, unknown rows {len(unknown_ids)}, oldest rows {len(oldest_ids)} with company links; "
        f"stale row {tr.get('id')} {tr.get('company')} date={tr.get('date')} age={tr.get('age')} window={tr.get('window')} "
        f"source={tr.get('source')}; click-through to #company/{target_row.get('company_id') if target_row else ''} and Back to #freshness; "
        f"pinned {pr.get('date')} sentence shown with {pr.get('staleRows')} stale rows; 0 console errors; "
        f"390px overflow fresh={overflow_report.get('390x844', {}).get('fresh')} pinned={overflow_report.get('390x844', {}).get('pinned')}; "
        f"endings missing=0 blank=0 stuck=0)"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
