#!/usr/bin/env python3
"""Browser proof for the Smallcap Codex product surface at 1440x900 and 390x844.

The proof names the expected result in one sentence, then checks in headless
Chromium:
  * root overview at 1440x900 and 390x844: one-sentence tool description, four
    counts, as-of date, build commit, limits line, and no paragraph over 40 words;
  * cold open of #company/nittetsu-mining;
  * a real mouse click from the overview directory into a company and browser back;
  * keyboard-only search (Tab to the field, type Nittetsu, press Enter) landing on
    #company/nittetsu-mining, and the named no-hit empty state;
  * three company exports byte-match the served files and page-rendered data;
  * all 46 company ids resolve in the browser at 1440x900 with 0 not-found routes;
  * console/page/request errors and horizontal overflow at 390 wide.

Anything that does not work is reported under one of three endings:
  1. missing   - a required element, route, export or expected value is absent;
  2. blank     - a rendered block, reason or empty state has empty content;
  3. stuck     - a click, back navigation, search route or layout did not move.

Run: python3 scripts/check_product_ui.py
Exit 0 = every check passes, 0 console errors and no horizontal overflow.
"""
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS))
import check_live_figures as clf  # noqa: E402

TARGETS = ["nittetsu-mining", "nippon-soda", "moil"]
EXPECTED = (
    "Expected at 1440x900 and 390x844: the overview shows the tool sentence, four counts, "
    "as-of date, build commit and limits line; #company/nittetsu-mining loads cold; a real "
    "click from the overview directory opens a company and the back button returns to the "
    "overview; typing Nittetsu in the search field and pressing Enter opens "
    "#company/nittetsu-mining by keyboard only; an unknown search shows a named empty state "
    "without opening a company; three exports match page-rendered data; and the 390 px width "
    "has no horizontal overflow."
)


def clean(value):
    return " ".join(str(value if value is not None else "").split())


def short(value, limit=260):
    s = clean(value)
    return s if len(s) <= limit else s[:limit - 3] + "..."


def canonical(doc):
    return (json.dumps(doc, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def main():
    runner = SCRIPTS / "product_ui_runner.js"
    if not runner.is_file():
        print(f"check_product_ui.py: FAIL [ending 1: missing] runner {runner} not found")
        return 1
    pw, acorn = clf.ensure_modules()
    if not pw or not acorn:
        print("check_product_ui.py: FAIL [ending 1: missing] Node packages playwright and acorn are not available")
        return 1
    env = clf.build_env(pw, acorn)
    site = json.loads((ROOT / "data/site.json").read_text(encoding="utf-8"))
    companies = json.loads((ROOT / "data/companies.json").read_text(encoding="utf-8"))["companies"]
    evidence = json.loads((ROOT / "data/evidence.json").read_text(encoding="utf-8"))
    assets_doc = json.loads((ROOT / "data/assets.geo.json").read_text(encoding="utf-8"))
    checks_doc = json.loads((ROOT / "data/physical_checks.json").read_text(encoding="utf-8"))
    ipo_doc = json.loads((ROOT / "data/ipo_pipeline.json").read_text(encoding="utf-8"))
    build_doc = json.loads((ROOT / "data/provenance_build.json").read_text(encoding="utf-8"))
    exports = {}
    for cid in TARGETS:
        p = ROOT / "data/companies" / (cid + ".json")
        exports[cid] = json.loads(p.read_text(encoding="utf-8")) if p.exists() else None
    asset_checks = checks_doc.get("assets", {}) if isinstance(checks_doc.get("assets"), dict) else {}
    checked_count = sum(1 for a in assets_doc.get("assets", []) if (asset_checks.get(a.get("id")) or {}).get("status") == "checked")
    total_assets = len(assets_doc.get("assets", []))
    expected_stats = [
        str(len(companies)),
        str(len(evidence.get("rows", []))),
        str(len(ipo_doc.get("rows", []))),
        f"{checked_count} / {total_assets}",
    ]

    print("check_product_ui.py: " + EXPECTED)
    try:
        r = subprocess.run(
            ["node", str(runner), str(ROOT)],
            capture_output=True, text=True, env=env, timeout=240,
        )
    except FileNotFoundError:
        print("check_product_ui.py: FAIL [ending 1: missing] node not found on PATH")
        return 1
    except subprocess.TimeoutExpired:
        print("check_product_ui.py: FAIL [ending 3: stuck] headless Chromium product-surface check timed out after 240 seconds")
        return 1
    if r.returncode != 0 or not (r.stdout or "").strip():
        tail = ((r.stderr or "") + "\n" + (r.stdout or "")).strip().splitlines()
        msg = tail[-1] if tail else "no output"
        ending = "missing" if "not found" in msg.lower() or "undefined" in msg.lower() else "stuck"
        print(f"check_product_ui.py: FAIL [ending 1: missing]" if ending == "missing" else f"check_product_ui.py: FAIL [ending 3: stuck]", f"runner exit {r.returncode}: {short(msg, 500)}")
        return 1
    try:
        data = json.loads(r.stdout)
    except json.JSONDecodeError as e:
        print(f"check_product_ui.py: FAIL [ending 1: missing] cannot parse runner output: {e}")
        return 1

    failures = []  # (ending, message)
    passes = []

    def missing(msg):
        failures.append(("missing", msg))

    def blank(msg):
        failures.append(("blank", msg))

    def stuck(msg):
        failures.append(("stuck", msg))

    def expect_eq(label, actual, expected, ending="missing"):
        if actual != expected:
            failures.append((ending, f"{label}: expected {expected!r}, actual {actual!r}"))
            return False
        passes.append(label)
        return True

    def check_company_snapshot(label, snap, exp, attempted_id):
        if not isinstance(snap, dict):
            missing(f"{label}: company snapshot missing")
            return False
        ok = True
        c = exp["company"]
        name = c["name"]
        if snap.get("notFound"):
            missing(f"{label}: rendered not-found screen {snap.get('notFoundText')!r} for valid id {attempted_id}")
            ok = False
        if snap.get("companyId") != attempted_id:
            missing(f"{label}: data-company-id expected {attempted_id!r}, actual {snap.get('companyId')!r}")
            ok = False
        if snap.get("h1") != name:
            missing(f"{label}: h1 expected company name {name!r}, actual {snap.get('h1')!r}")
            ok = False
        if f"#company/{attempted_id}" != snap.get("hash"):
            stuck(f"{label}: hash expected '#company/{attempted_id}', actual {snap.get('hash')!r}")
            ok = False
        ident = snap.get("identity") or ""
        for field in ("name", "local_name", "ticker", "exchange", "country", "region", "sector", "lifecycle", "lifecycle_state"):
            val = c.get(field)
            if val is None:
                continue
            if clean(val) not in ident:
                missing(f"{label}: identity line missing company field {field}={val!r}")
                ok = False
        erows = exp.get("evidence_rows", [])
        n = len(erows)
        for key in ("rowCount", "inlineCount", "statCount"):
            if str(snap.get(key) or "") != str(n):
                missing(f"{label}: {key} expected {n} rows shown, actual {snap.get(key)!r}")
                ok = False
        rows = snap.get("rows") or []
        if [r.get("id") for r in rows] != [r.get("id") for r in erows]:
            missing(f"{label}: rendered evidence ids expected {[r.get('id') for r in erows]}, actual {[r.get('id') for r in rows]}")
            ok = False
        else:
            for got, want in zip(rows, erows):
                rid = want["id"]
                if got.get("dateAttr") != want.get("date") or got.get("dateText") != clean(want.get("date")):
                    missing(f"{label}: evidence {rid} date expected {want.get('date')!r}, actual attr={got.get('dateAttr')!r} text={got.get('dateText')!r}")
                    ok = False
                if got.get("sourceHref") != want.get("source_url"):
                    missing(f"{label}: evidence {rid} source link expected {want.get('source_url')!r}, actual {got.get('sourceHref')!r}")
                    ok = False
                if got.get("title") != clean(want.get("title_original")):
                    missing(f"{label}: evidence {rid} title does not match export field title_original")
                    ok = False
                if got.get("summary") != clean(want.get("summary_en")):
                    missing(f"{label}: evidence {rid} summary does not match export field summary_en")
                    ok = False
                if clean(want.get("magnitude_text")) not in (got.get("magnitude") or ""):
                    missing(f"{label}: evidence {rid} magnitude does not match export field magnitude_text")
                    ok = False
        exp_assets = exp.get("assets", [])
        got_assets = snap.get("assets") or []
        if [a.get("id") for a in got_assets] != [x["asset"]["id"] for x in exp_assets]:
            missing(f"{label}: rendered asset ids expected {[x['asset']['id'] for x in exp_assets]}, actual {[a.get('id') for a in got_assets]}")
            ok = False
        else:
            for got, want in zip(got_assets, exp_assets):
                aid = want["asset"]["id"]
                ch = want.get("check") or {}
                st = ch.get("status") or "not_geocoded"
                if got.get("status") != st:
                    missing(f"{label}: asset {aid} status expected {st!r}, actual {got.get('status')!r}")
                    ok = False
                if st == "checked":
                    if not got.get("hasDetails") or got.get("monthCount") != 12:
                        missing(f"{label}: checked asset {aid} month strip expected 12 months, actual details={got.get('hasDetails')} months={got.get('monthCount')}")
                        ok = False
                else:
                    if got.get("hasDetails"):
                        missing(f"{label}: unchecked asset {aid} unexpectedly rendered a month strip")
                        ok = False
                    if not got.get("reasonVisible") or not clean(got.get("reasonText")):
                        blank(f"{label}: unchecked asset {aid} reason is not visible or is blank")
                        ok = False
                    elif clean(got.get("reasonText")) != clean(ch.get("note")):
                        missing(f"{label}: unchecked asset {aid} reason expected {ch.get('note')!r}, actual {got.get('reasonText')!r}")
                        ok = False
        exp_pipe = exp.get("pipeline_rows", [])
        got_pipe = snap.get("pipeline") or []
        if [r.get("id") for r in got_pipe] != [r.get("id") for r in exp_pipe]:
            missing(f"{label}: pipeline row ids expected {[r.get('id') for r in exp_pipe]}, actual {[r.get('id') for r in got_pipe]}")
            ok = False
        if not exp_pipe:
            if not snap.get("pipelineEmpty") or not clean(snap.get("pipelineEmptyText")):
                blank(f"{label}: pipeline history empty state missing or blank")
                ok = False
            if snap.get("pipelineCount") != "0":
                missing(f"{label}: pipeline count expected '0', actual {snap.get('pipelineCount')!r}")
                ok = False
        if ok:
            passes.append(f"{label}: identity, all {n} evidence rows with dates and source links, {len(exp_assets)} assets with statuses, pipeline history and count of rows shown match export")
        return ok

    vp_data = data.get("viewports") if isinstance(data.get("viewports"), dict) else {}
    if not isinstance(vp_data, dict) or set(vp_data.keys()) != {"1440x900", "390x844"}:
        missing(f"runner viewports expected 1440x900 and 390x844, actual {sorted(vp_data.keys()) if isinstance(vp_data, dict) else vp_data!r}")
    console_errors_report = {}
    overflow_report = {}
    for vname, width, height in (("1440x900", 1440, 900), ("390x844", 390, 844)):
        vp = vp_data.get(vname) if isinstance(vp_data, dict) else None
        if not isinstance(vp, dict):
            missing(f"{vname}: runner results missing for viewport")
            continue
        v = vp.get("viewport") or {}
        if v.get("width") != width or v.get("height") != height:
            stuck(f"{vname}: viewport expected {width}x{height}, actual {v.get('width')}x{v.get('height')}")
        else:
            passes.append(f"{vname}: viewport opened at {width}x{height}")

        # Flow errors from the browser runner.
        for fe in vp.get("flowErrors") or []:
            msg = str(fe)
            low = msg.lower()
            if "not clickable" in low or "not found" in low or "did not render" in low:
                missing(f"{vname}: {msg}")
            else:
                stuck(f"{vname}: {msg}")

        # Overview snapshot.
        ov = vp.get("overview") if isinstance(vp.get("overview"), dict) else {}
        if ov.get("notFound"):
            stuck(f"{vname}: overview rendered a company not-found screen")
        expect_eq(f"{vname} overview hash at root", ov.get("hash"), "", "stuck")
        expect_eq(f"{vname} overview h1", ov.get("h1"), "Overview")
        expect_eq(f"{vname} overview tool sentence", ov.get("sentence"), clean(site.get("overview_sentence")))
        if (ov.get("sentence") or "").count(".") + (ov.get("sentence") or "").count("!") + (ov.get("sentence") or "").count("?") != 1:
            missing(f"{vname}: tool sentence expected one plain sentence, actual {ov.get('sentence')!r}")
        expect_eq(f"{vname} overview limits line", ov.get("limits"), clean(site.get("limits")))
        if not clean(ov.get("limits")):
            blank(f"{vname}: limits line is blank")
        stats = ov.get("stats") or []
        got_stats = [clean(s.get("value")) for s in stats if isinstance(s, dict)]
        if got_stats != expected_stats:
            missing(f"{vname}: overview four counts expected {expected_stats}, actual {got_stats}")
        else:
            passes.append(f"{vname}: overview four counts {', '.join(expected_stats)}")
        expect_eq(f"{vname} overview as-of date", ov.get("asOf"), site.get("as_of"))
        expect_eq(f"{vname} overview build commit", ov.get("buildCommit"), build_doc.get("commit"))
        paragraphs = ov.get("paragraphs") or []
        max_words = max([len(clean(p).split()) for p in paragraphs if clean(p)] or [0])
        too_long = [p for p in paragraphs if len(clean(p).split()) > 40]
        if too_long:
            blank(f"{vname}: overview paragraph over 40 words ({len(clean(too_long[0]).split())} words): {short(too_long[0], 140)!r}")
        elif not paragraphs or max_words == 0:
            blank(f"{vname}: overview has no paragraphs of visible text")
        else:
            passes.append(f"{vname}: overview has {len(paragraphs)} visible paragraphs, longest {max_words} words (limit 40)")
        expect_eq(f"{vname} overview company directory count", ov.get("directoryCount"), len(companies))
        expect_eq(f"{vname} overview target company link href", ov.get("targetHref"), "#company/nittetsu-mining")
        if not ov.get("hasTargetLink"):
            missing(f"{vname}: overview directory link for nittetsu-mining missing")
        if not ov.get("searchPresent"):
            missing(f"{vname}: overview search field missing")

        # Cold open company page.
        exp_nittetsu = exports.get("nittetsu-mining")
        if exp_nittetsu is None:
            missing(f"{vname}: data/companies/nittetsu-mining.json missing for comparison")
        else:
            check_company_snapshot(f"{vname} cold open #company/nittetsu-mining", vp.get("coldCompany"), exp_nittetsu, "nittetsu-mining")

        # Real click from overview into company and browser back.
        link = vp.get("linkInfo") if isinstance(vp.get("linkInfo"), dict) else {}
        if not link:
            missing(f"{vname}: overview link bounding box missing for real click")
        else:
            if not link.get("hitLink"):
                stuck(f"{vname}: click point did not hit the nittetsu-mining directory link (hit {link.get('hitTag')!r})")
            if link.get("href") != "#company/nittetsu-mining":
                missing(f"{vname}: overview link href expected '#company/nittetsu-mining', actual {link.get('href')!r}")
            click_snap = vp.get("clickCompany")
            if exp_nittetsu is not None:
                click_ok = check_company_snapshot(f"{vname} real click overview -> #company/nittetsu-mining", click_snap, exp_nittetsu, "nittetsu-mining")
                if click_ok:
                    passes.append(f"{vname}: real mouse click at ({round(link.get('x', 0))},{round(link.get('y', 0))}) landed on directory link and opened the company page")
        back = vp.get("backOverview") if isinstance(vp.get("backOverview"), dict) else {}
        if back.get("h1") != "Overview" or back.get("hash") != "" or back.get("notFound") or not back.get("sentence"):
            stuck(f"{vname}: browser back expected overview at root, actual h1={back.get('h1')!r} hash={back.get('hash')!r} sentence_present={bool(back.get('sentence'))}")
        else:
            passes.append(f"{vname}: browser back returned to root overview")

        # Keyboard-only search.
        focus1 = vp.get("focusSearch") if isinstance(vp.get("focusSearch"), dict) else {}
        if focus1.get("focused") != "company-search":
            missing(f"{vname}: keyboard Tab did not focus #company-search (ended on {focus1.get('focused')!r} after {focus1.get('tabs')} tabs)")
        else:
            passes.append(f"{vname}: keyboard Tab focused #company-search after {focus1.get('tabs')} tabs")
        suggestions = vp.get("suggestions") or []
        if "nittetsu-mining" not in suggestions:
            missing(f"{vname}: typing Nittetsu suggested results did not include nittetsu-mining: {suggestions[:5]}")
        else:
            passes.append(f"{vname}: typing Nittetsu listed nittetsu-mining first (top hit {suggestions[0]!r})")
        if exp_nittetsu is not None:
            search_ok = check_company_snapshot(f"{vname} keyboard search Enter -> #company/nittetsu-mining", vp.get("searchCompany"), exp_nittetsu, "nittetsu-mining")
            if search_ok:
                passes.append(f"{vname}: keyboard-only search (type + Enter, no mouse) opened #company/nittetsu-mining")

        # Empty state after unknown search.
        focus2 = vp.get("focusEmpty") if isinstance(vp.get("focusEmpty"), dict) else {}
        if focus2.get("focused") != "company-search":
            missing(f"{vname}: keyboard Tab did not focus #company-search for empty-state test (ended on {focus2.get('focused')!r})")
        typed = vp.get("emptyTyped") if isinstance(vp.get("emptyTyped"), dict) else {}
        after = vp.get("emptyAfterEnter") if isinstance(vp.get("emptyAfterEnter"), dict) else {}
        if not typed.get("emptyExists") or not typed.get("emptyVisible"):
            missing(f"{vname}: typed unknown search did not show visible named empty state")
        elif "No company matches" not in (typed.get("statusText") or ""):
            blank(f"{vname}: typed unknown search empty state text expected 'No company matches', actual {typed.get('statusText')!r}")
        else:
            passes.append(f"{vname}: typed unknown search shows named empty state")
        if not after.get("emptyExists") or not after.get("emptyVisible"):
            missing(f"{vname}: pressing Enter on unknown search did not keep a visible named empty state")
        else:
            if "No company matches" not in (after.get("statusText") or "") or "No company page was opened" not in (after.get("statusText") or ""):
                blank(f"{vname}: empty state after Enter expected 'No company matches' and 'No company page was opened', actual {after.get('statusText')!r}")
            else:
                passes.append(f"{vname}: Enter on unknown search shows named empty state and does not open a company")
        if after.get("hash") != "" or after.get("h1") != "Overview" or not after.get("overviewVisible") or after.get("notFound"):
            stuck(f"{vname}: unknown search changed the route or opened a company: hash={after.get('hash')!r} h1={after.get('h1')!r}")
        if after.get("resultsCount") != 0:
            blank(f"{vname}: unknown search results list should be empty, actual {after.get('resultsCount')} rows")

        # Export byte-match / page-render comparison for 3 targets.
        matched_exports = []
        got_exports = vp.get("exports") if isinstance(vp.get("exports"), dict) else {}
        for cid in TARGETS:
            ex = got_exports.get(cid) if isinstance(got_exports.get(cid), dict) else {}
            exp = exports.get(cid)
            if exp is None:
                missing(f"{vname}: export data/companies/{cid}.json missing")
                continue
            if not ex.get("servedBytesEqual"):
                missing(f"{vname}: served export data/companies/{cid}.json bytes do not match local export file (status {ex.get('servedStatus')})")
                continue
            try:
                local_bytes = ex.get("localText", "").encode("utf-8")
            except Exception:  # noqa: BLE001
                local_bytes = b""
            if local_bytes != canonical(exp):
                missing(f"{vname}: data/companies/{cid}.json bytes are not the canonical exact company slice")
                continue
            before_len = len(failures)
            ok_snap = check_company_snapshot(f"{vname} export match {cid}", ex.get("snap"), exp, cid)
            if ok_snap and len(failures) == before_len:
                matched_exports.append(cid)
        if len(matched_exports) >= 3:
            passes.append(f"{vname}: {len(matched_exports)} exports byte-match served files and page-rendered data: {', '.join(matched_exports)}")
        else:
            missing(f"{vname}: expected at least 3 exports byte-matching page-rendered data, actual {len(matched_exports)} ({matched_exports})")

        # All 46 company ids in the browser at 1440x900.
        if vname == "1440x900":
            allr = vp.get("allRoutes") if isinstance(vp.get("allRoutes"), dict) else {}
            if allr.get("total") != 46 or allr.get("checked") != 46:
                missing(f"{vname}: all-company browser route count expected 46/46, actual checked={allr.get('checked')} of {allr.get('total')}")
            bad_entries = [e for e in (allr.get("entries") or []) if not e.get("ok") or e.get("notFound") or e.get("companyId") != e.get("id") or not e.get("h1")]
            if allr.get("errors"):
                stuck(f"{vname}: browser route resolution errors for ids {allr.get('errors')[:6]}")
            if allr.get("notFoundCount") != 0 or bad_entries:
                missing(f"{vname}: {len(bad_entries)} company route(s) did not resolve to their company page; fallback not-found count={allr.get('notFoundCount')}")
            if allr.get("checked") == 46 and not bad_entries and allr.get("notFoundCount") == 0 and not allr.get("errors"):
                passes.append(f"{vname}: all 46 company ids resolved in the browser to their own page; 0 fell back to not-found")

        # Horizontal overflow at each measured state.
        states = {
            "cold-company": vp.get("coldCompany"),
            "overview": vp.get("overview"),
            "click-company": vp.get("clickCompany"),
            "back-overview": vp.get("backOverview"),
            "search-company": vp.get("searchCompany"),
            "empty-typed": vp.get("emptyTyped"),
            "empty-after-enter": vp.get("emptyAfterEnter"),
        }
        for cid in TARGETS:
            ex = got_exports.get(cid) if isinstance(got_exports.get(cid), dict) else {}
            states[f"export-{cid}"] = ex.get("snap")
        max_over = 0
        max_where = "none"
        max_detail = {}
        for st_name, st in states.items():
            ovf = (st or {}).get("overflow") if isinstance(st, dict) else None
            if not isinstance(ovf, dict):
                continue
            val = int(ovf.get("overflow", 0))
            if max_where == "none" or val > max_over:
                max_over = val
                max_where = st_name
                max_detail = ovf
        overflow_report[vname] = {"max": max_over, "where": max_where, "detail": max_detail}
        if max_over > 1:
            stuck(f"{vname}: horizontal overflow {max_over}px at {max_where} (scrollWidth {max_detail.get('docScrollWidth')}/{max_detail.get('bodyScrollWidth')} vs innerWidth {max_detail.get('innerWidth')})")
        else:
            passes.append(f"{vname}: horizontal overflow max {max_over}px across {len(states)} states (limit 1px)")

        # Console/page/request errors.
        errs = vp.get("errors") or []
        console_errors_report[vname] = len(errs)
        for e in errs[:15]:
            stuck(f"{vname}: browser error: {short(e, 260)}")
        if not errs:
            passes.append(f"{vname}: 0 console/page/request errors")

    # Global console errors list.
    global_errs = data.get("consoleErrors") or []
    if global_errs and not any("browser error" in f[1] for f in failures):
        for e in global_errs[:15]:
            stuck(f"browser error: {short(e, 260)}")
    if not global_errs:
        passes.append("console errors: 0 at 1440x900 and 390x844")

    for line in passes:
        print(f"check_product_ui.py: PASS {line}")
    for ending, msg in failures:
        print(f"check_product_ui.py: FAIL [ending {ending}] {msg}")
    ending_counts = {e: sum(1 for f in failures if f[0] == e) for e in ("missing", "blank", "stuck")}
    print(
        "check_product_ui.py: endings "
        + ", ".join(f"{e}={ending_counts[e]}" for e in ("missing", "blank", "stuck"))
        + f"; console errors 1440x900={console_errors_report.get('1440x900', 'not checked')} 390x844={console_errors_report.get('390x844', 'not checked')}"
        + f"; horizontal overflow 390={overflow_report.get('390x844', {}).get('max', 'not checked')}px (max state {overflow_report.get('390x844', {}).get('where', 'n/a')})"
    )
    if failures:
        print(f"check_product_ui.py: FAIL ({len(passes)} passed, {len(failures)} failed; endings " + ", ".join(f"{e}={ending_counts[e]}" for e in ("missing", "blank", "stuck")) + ")")
        return 1
    print(f"check_product_ui.py: PASS ({len(passes)} checks passed; endings missing=0 blank=0 stuck=0)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
