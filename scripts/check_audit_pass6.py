#!/usr/bin/env python3
"""Regression harness for the audit defect classes and the next-slice decisions.

Each proof injects its defect into a temporary copy of this repository and runs
the relevant check. A red proof is good when the target check fails (non-zero
exit) with a one-line reason that names the planted value, expected and actual.
Run with no arguments to verify every proof is caught (exit 0 when every
injected defect is caught, 1 otherwise). Run --red N to execute one proof and
exit with the target check's failing code (expected 1); exit 2 means the
injected defect was not caught.

Classes 1, 6 and 7 have a browser mode and a static mode. Static mode runs
scripts/check_provenance.py --static with PATH empty, reads committed
data/*.json and tests/fixtures/dom_snapshot.json, and launches no browser.
Browser mode runs the live browser checks and is the stronger check. The default
auto mode uses browser mode when Chromium is available and falls back to static
mode when it is not. All other proofs need no browser.

Run:  python3 scripts/check_audit_pass6.py
      python3 scripts/check_audit_pass6.py --mode static
      python3 scripts/check_audit_pass6.py --red 1 --mode static
      python3 scripts/check_audit_pass6.py --red 1 --mode browser
"""
import argparse
import json
import os
import stat
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS_DIR))
IGNORE = __import__("shutil").ignore_patterns(".git", "dist", "__pycache__", "node_modules", "*.pyc")
CREATED_TMP = []
NO_BROWSER_ENV = {"PATH": ""}


def copy_repo():
    td = Path(tempfile.mkdtemp(prefix="audit-pass6-"))
    CREATED_TMP.append(td)
    dst = td / "repo"
    __import__("shutil").copytree(ROOT, dst, ignore=IGNORE)
    return dst, td


def cleanup_tmp():
    for td in CREATED_TMP:
        __import__("shutil").rmtree(td, ignore_errors=True)
    CREATED_TMP.clear()


def mutate(path, old, new, count=1):
    text = path.read_text(encoding="utf-8")
    if old not in text:
        raise RuntimeError(f"mutation target not found in {path.name}: {old[:120]!r}")
    path.write_text(text.replace(old, new, count), encoding="utf-8", newline="\n")


def load_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def save_json(path, data):
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")


def run(cmd, cwd, env=None, timeout=240):
    e = os.environ.copy()
    if env is not None:
        e.update(env)
    try:
        p = subprocess.run(cmd, cwd=str(cwd), capture_output=True, text=True, env=e, timeout=timeout)
        out = (p.stdout or "") + (p.stderr or "")
        return p.returncode, out
    except subprocess.TimeoutExpired:
        return 124, "timed out"


def run_py(copy, code, env=None):
    return run([sys.executable, "-c", code], copy, env=env)


def tail_relevant(out, limit=6):
    lines = [ln.strip() for ln in out.splitlines() if ln.strip()]
    wanted = [ln for ln in lines if ("FAIL" in ln or "PASS" in ln or "Error" in ln or "Traceback" in ln or "issues" in ln)]
    use = wanted or lines
    return use[-limit:]


def record(label, cmd_display, code, out):
    return {"label": label, "cmd": cmd_display, "code": code, "ok": code != 0, "out": out}


def run_static_check(dst):
    return run([sys.executable, "scripts/check_provenance.py", "--static"], dst, env=NO_BROWSER_ENV, timeout=60)


def browser_ready():
    """Check for existing Playwright, acorn and a launchable Chromium without installing."""
    try:
        import check_live_figures as clf
    except Exception:  # noqa: BLE001
        return False
    dirs = clf.module_dirs()
    pw = clf.find_module(dirs, "playwright")
    acorn = clf.find_module(dirs, "acorn")
    chrome = clf.find_chromium()
    if not pw or not acorn or not chrome:
        return False
    env = clf.build_env(pw, acorn)
    env["LIVE_CHROMIUM"] = chrome
    js = (
        "const {chromium}=require(process.env.LIVE_PLAYWRIGHT);"
        "(async()=>{const b=await chromium.launch({headless:true,executablePath:process.env.LIVE_CHROMIUM,args:['--no-sandbox','--disable-dev-shm-usage']});await b.close();})()"
        ".catch(e=>{process.stderr.write(String(e));process.exit(1);});"
    )
    try:
        p = subprocess.run(["node", "-e", js], capture_output=True, text=True, env=env, timeout=25)
        return p.returncode == 0
    except Exception:  # noqa: BLE001
        return False


def proof_1_browser():
    """String field binding: replace 6.3% in E01 prose while stamp stays magnitude_text."""
    dst, _td = copy_repo()
    app = dst / "app.js"
    old = 'style="white-space:normal;min-width:220px;max-width:330px">${esc(r.magnitude_text)}</td>'
    new = 'style="white-space:normal;min-width:220px;max-width:330px">${esc(r.magnitude_text.split("6.3%").join("5,000,000"))}</td>'
    mutate(app, old, new, count=1)
    out = []
    for script in ("scripts/check_provenance.py", "scripts/check_live_figures.py"):
        code, text = run([sys.executable, script], dst, timeout=240)
        out.append(record(f"browser {script}", f"python3 {script}", code, text))
    return out


def proof_1_static():
    """Saved DOM snapshot: replace 6.3% with planted 5,000,000 in E01 magnitude tokens."""
    dst, _td = copy_repo()
    fp = dst / "tests" / "fixtures" / "dom_snapshot.json"
    fixture = load_json(fp)
    hit = False
    for b in fixture.get("stringBindings", []):
        if b.get("view") == "ledger" and b.get("field") == "rows[0].magnitude_text":
            b["tokens"] = ["5,000,000" if str(x) == "6.3%" else x for x in b.get("tokens", [])]
            hit = True
            break
    if not hit:
        raise RuntimeError("fixture binding ledger rows[0].magnitude_text not found")
    save_json(fp, fixture)
    code, text = run_static_check(dst)
    return [record("static check_provenance.py --static (no browser)", "PATH='' python3 scripts/check_provenance.py --static", code, text)]


def proof_2():
    """Derived specs/formulas: mutate stored formula and add a stored-only derived spec."""
    dst, _td = copy_repo()
    prov_path = dst / "data" / "provenance.json"
    prov = load_json(prov_path)
    d = prov["derived"]
    d["companies.countries.length"]["formula"] = "count of entries in companies"
    d["audit.fake.length"] = {
        "file": "data/companies.json",
        "value": "15",
        "formula": "count of distinct country values across companies",
        "rounding": "exact",
        "spec": {"kind": "length", "file": "data/companies.json", "path": "companies"},
    }
    save_json(prov_path, prov)
    code, text = run([sys.executable, "scripts/check_provenance.py", "--derived-only"], dst, timeout=60)
    return [record("provenance derived-only", "python3 scripts/check_provenance.py --derived-only", code, text)]


def proof_3():
    """Link allowlist: unlisted 403 URL on a listed host, fake DART URL, missing date, bad count."""
    out = []

    # A. Fake dead link on an allowlisted host with a stub curl returning 403.
    dst, tmp = copy_repo()
    comp_path = dst / "data" / "companies.json"
    comp = load_json(comp_path)
    comp["companies"][0]["free_float"]["source"] = "https://www.emarketstorage.it/sites/default/files/comunicati/2026-10/FAKE-dead.pdf"
    save_json(comp_path, comp)
    stub = tmp / "bin"
    stub.mkdir()
    curl = stub / "curl"
    curl.write_text(
        "#!/bin/sh\n"
        "out=\"\"; url=\"\"\n"
        "while [ $# -gt 0 ]; do\n"
        "  case \"$1\" in\n"
        "    -o|-A|-w|-m) if [ \"$1\" = \"-o\" ]; then out=\"$2\"; fi; shift 2;;\n"
        "    -*) shift;;\n"
        "    *) url=\"$1\"; shift;;\n"
        "  esac\n"
        "done\n"
        "case \"$url\" in\n"
        "  *FAKE*|*emarketstorage*|*ft.com*|*fisco*|*marketscreener*) code=403;;\n"
        "  *dart.fss.or.kr*|*kind.krx.co.kr*) code=000;;\n"
        "  *) code=200;;\n"
        "esac\n"
        "[ -n \"$out\" ] && : > \"$out\"\n"
        "printf '%s' \"$code\"\n"
        "exit 0\n",
        encoding="utf-8",
    )
    curl.chmod(curl.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    env = {"PATH": f"{stub}:{os.environ.get('PATH', '')}"}
    code, text = run([sys.executable, "scripts/check_links.py"], dst, env=env, timeout=120)
    out.append(record("unlisted 403 URL on listed host", "check_links.py with stub curl returning 403 for FAKE URL", code, text))

    # B. Fake DART rcpNo failure must not be tolerated by refresh.link_check_status.
    dst2, _td2 = copy_repo()
    py = (
        "import sys\n"
        "sys.path.insert(0, 'scripts')\n"
        "import check_links, refresh\n"
        "allow, errs = check_links.load_allowlist()\n"
        "urls = [e['url'] for e in allow['tolerated_failures']['links']]\n"
        "fake = 'https://dart.fss.or.kr/dsaf001/main.do?rcpNo=99999999999999'\n"
        "fails = urls + [fake]\n"
        "out = f\"check_links.py: 57 OK, 5 known bot-blocked, {len(fails)} FAILED, 0 DOC MISMATCH, total 79\\n\"\n"
        "out += ''.join(f\"  FAIL: fake {i} -> {u} [403]\\n\" for i, u in enumerate(fails))\n"
        "ok, n, msg = refresh.link_check_status(1, out)\n"
        "print('link_check_status ok=', ok, 'n=', n, 'msg=', msg)\n"
        "raise SystemExit(0 if ok else 1)\n"
    )
    code, text = run_py(dst2, py)
    out.append(record("fake DART rcpNo tolerated by refresh", "python3 -c refresh.link_check_status with 7 fails including fake DART URL", code, text))

    # C. Listed URL with no last_hand_checked date must fail before any fetch.
    dst3, _td3 = copy_repo()
    ap = dst3 / "data" / "link_allowlist.json"
    allow = load_json(ap)
    allow["bot_blocked"]["links"][0].pop("last_hand_checked", None)
    save_json(ap, allow)
    code, text = run([sys.executable, "scripts/check_links.py"], dst3, timeout=30)
    out.append(record("allowlist entry with no date", "check_links.py with first listed URL date removed", code, text))

    # D. expected_count differs from the listed URLs must fail before any fetch.
    dst4, _td4 = copy_repo()
    ap = dst4 / "data" / "link_allowlist.json"
    allow = load_json(ap)
    allow["bot_blocked"]["expected_count"] = 6
    save_json(ap, allow)
    code, text = run([sys.executable, "scripts/check_links.py"], dst4, timeout=30)
    out.append(record("allowlist expected_count mismatch", "check_links.py with bot_blocked expected_count=6 and 5 listed URLs", code, text))
    return out


def proof_4():
    """FAIL detail line must print the link's own code: inject stale loop-code behaviour."""
    dst, _td = copy_repo()
    path = dst / "scripts" / "check_links.py"
    old = (
        '    for label, u, fail_code in report["fails"]:\n'
        '        print(f"  FAIL: {label} -> {u} [{fail_code}] expected=\\"HTTP 200 or an allowlisted blocked URL\\" actual=\\"HTTP {fail_code} for an unlisted URL\\"")'
    )
    new = (
        '    last_code = "200"\n'
        '    for label, u, fail_code in report["fails"]:\n'
        '        print(f"  FAIL: {label} -> {u} [{last_code}] expected=\\"HTTP 200 or an allowlisted blocked URL\\" actual=\\"HTTP {last_code} for an unlisted URL\\"")'
    )
    mutate(path, old, new)
    code, text = run([sys.executable, "scripts/check_links.py", "--self-test"], dst, timeout=30)
    return [record("stale loop code on FAIL line", "python3 scripts/check_links.py --self-test on injected stale-code bug", code, text)]


def proof_5():
    """Physical state claim in an asset note must fail unless backed by a physical check."""
    dst, _td = copy_repo()
    ap = dst / "data" / "assets.geo.json"
    assets = load_json(ap)
    for a in assets["assets"]:
        if a["id"] == "toho-onahama":
            a["source_note"] += " Zinc roaster stopped."
            break
    save_json(ap, assets)
    code, text = run([sys.executable, "scripts/validate_data.py"], dst, timeout=60)
    return [record("asset note plant-state claim", "validate_data.py with 'stopped' appended to Toho Onahama note", code, text)]


def proof_6_browser():
    """Filtered ledger count stamped with rows.visible.length (wrong record for Enter)."""
    dst, _td = copy_repo()
    app = dst / "app.js"
    old = 'if (d !== "All" && c === "All" && !hasText) return "rows.decisions." + d + ".length";'
    new = 'if (d !== "All" && c === "All" && !hasText) return "rows.visible.length";'
    mutate(app, old, new)
    out = []
    for script in ("scripts/check_provenance.py", "scripts/check_live_figures.py"):
        code, text = run([sys.executable, script], dst, timeout=240)
        out.append(record(f"browser {script}", f"python3 {script} with Enter filter stamped rows.visible.length", code, text))
    return out


def proof_6_static():
    """Saved DOM snapshot: Enter state points at rows.visible.length instead of its own record."""
    dst, _td = copy_repo()
    fp = dst / "tests" / "fixtures" / "dom_snapshot.json"
    fixture = load_json(fp)
    hit = False
    for st in fixture.get("filteredStates", []):
        if st.get("name") == "Enter":
            st["field"] = "rows.visible.length"
            hit = True
            break
    if not hit:
        raise RuntimeError("fixture filtered state Enter not found")
    save_json(fp, fixture)
    code, text = run_static_check(dst)
    return [record("static check_provenance.py --static (no browser)", "PATH='' python3 scripts/check_provenance.py --static", code, text)]


def proof_7_browser():
    """Scene datetime date-only rule missing from README must fail check_provenance."""
    dst, _td = copy_repo()
    readme = dst / "README.md"
    mutate(
        readme,
        "scene datetimes truncated to the date (YYYY-MM-DD) from the stored ISO timestamp, with the count of records that use that rule reported on PASS",
        "scene timestamps shown as before",
    )
    code, text = run([sys.executable, "scripts/check_provenance.py"], dst, timeout=240)
    return [record("browser README date-only rule declaration", "check_provenance.py with README scene datetime declaration removed", code, text)]


def proof_7_static():
    """Static mode: README date-only declaration removed, no browser needed."""
    dst, _td = copy_repo()
    readme = dst / "README.md"
    mutate(
        readme,
        "scene datetimes truncated to the date (YYYY-MM-DD) from the stored ISO timestamp, with the count of records that use that rule reported on PASS",
        "scene timestamps shown as before",
    )
    code, text = run_static_check(dst)
    return [record("static check_provenance.py --static (no browser)", "PATH='' python3 scripts/check_provenance.py --static", code, text)]


def proof_8():
    """Physical constants must agree between fetch script, data and app.js page text."""
    out = []

    dst, _td = copy_repo()
    mutate(dst / "scripts" / "fetch_physical_checks.py", "CLOUD_COVER_THRESHOLD_PCT = 30", "CLOUD_COVER_THRESHOLD_PCT = 25")
    code, text = run([sys.executable, "scripts/check_physical_constants.py"], dst, timeout=30)
    out.append(record("fetch constant disagrees with data", "check_physical_constants.py with CLOUD_COVER_THRESHOLD_PCT=25", code, text))

    dst2, _td2 = copy_repo()
    app = dst2 / "app.js"
    mutate(
        app,
        'with cloud cover under <span data-pf="data/physical_checks.json" data-pd="constants.cloud_cover_threshold_pct">${esc(D.checks.constants.cloud_cover_threshold_pct)}</span>%',
        "with cloud cover under 30%",
    )
    mutate(
        app,
        'nominal at about <span data-pf="data/physical_checks.json" data-pd="constants.nominal_revisit_days">${esc(D.checks.constants.nominal_revisit_days)}</span> days',
        "nominal at about 5 days",
    )
    code, text = run([sys.executable, "scripts/check_physical_constants.py"], dst2, timeout=30)
    out.append(record("page text hard-codes constants", "check_physical_constants.py with app.js 30% and 5 days restored as literals", code, text))
    return out


def proof_9():
    """Decision 1: country-only, text and combined filtered counts need their own records."""
    out = []

    # A. Country-only count points at rows.visible.length.
    dst, _td = copy_repo()
    fp = dst / "tests" / "fixtures" / "dom_snapshot.json"
    fixture = load_json(fp)
    hit = False
    for st in fixture.get("filteredStates", []):
        if st.get("name") == "country":
            st["field"] = "rows.visible.length"
            hit = True
            break
    if not hit:
        raise RuntimeError("fixture country state not found")
    save_json(fp, fixture)
    code, text = run_static_check(dst)
    out.append(record("country-only filtered count stamped rows.visible.length", "PATH='' python3 scripts/check_provenance.py --static", code, text))

    # B. Text filtered derived record removed from data/provenance.json.
    dst2, _td2 = copy_repo()
    prov_path = dst2 / "data" / "provenance.json"
    prov = load_json(prov_path)
    field = "rows.filters.text.e22-e23-e24.length"
    if field not in prov.get("derived", {}):
        raise RuntimeError(f"provenance derived field {field} not found")
    del prov["derived"][field]
    save_json(prov_path, prov)
    code, text = run_static_check(dst2)
    out.append(record("text filtered derived record missing", "PATH='' python3 scripts/check_provenance.py --static", code, text))

    # C. Combined count forgets the text part of the field path.
    dst3, _td3 = copy_repo()
    fp = dst3 / "tests" / "fixtures" / "dom_snapshot.json"
    fixture = load_json(fp)
    hit = False
    for st in fixture.get("filteredStates", []):
        if st.get("name") == "combined":
            st["field"] = "rows.filters.decision.Add.country.india.length"
            hit = True
            break
    if not hit:
        raise RuntimeError("fixture combined state not found")
    save_json(fp, fixture)
    code, text = run_static_check(dst3)
    out.append(record("combined filtered count path omits text state", "PATH='' python3 scripts/check_provenance.py --static", code, text))
    return out


def proof_10():
    """Decision 2: allowlist deduplicates exact URLs and counts URLs, not citations."""
    out = []

    # A. Duplicate exact URL entry fails.
    dst, _td = copy_repo()
    ap = dst / "data" / "link_allowlist.json"
    allow = load_json(ap)
    dup = json.loads(json.dumps(allow["bot_blocked"]["links"][1]))
    allow["bot_blocked"]["links"].append(dup)
    allow["bot_blocked"]["expected_count"] = len(allow["bot_blocked"]["links"])
    save_json(ap, allow)
    code, text = run([sys.executable, "scripts/check_links.py"], dst, timeout=30)
    out.append(record("duplicate exact URL in allowlist", "check_links.py with shared emarketstorage URL listed twice", code, text))

    # B. Citing records list must name every record, including Danieli free_float.
    dst2, _td2 = copy_repo()
    ap = dst2 / "data" / "link_allowlist.json"
    allow = load_json(ap)
    for e in allow["bot_blocked"]["links"]:
        if e.get("url", "").endswith("20261007_190283.pdf"):
            e["records"] = [x for x in e["records"] if x != "danieli free_float"]
            break
    save_json(ap, allow)
    code, text = run([sys.executable, "scripts/check_links.py"], dst2, timeout=30)
    out.append(record("allowlist records missing danieli free_float", "check_links.py with danieli free_float removed from shared URL records", code, text))

    # C. expected_count must count URLs, not citations (old 6 citations vs 5 URLs).
    dst3, _td3 = copy_repo()
    ap = dst3 / "data" / "link_allowlist.json"
    allow = load_json(ap)
    allow["bot_blocked"]["expected_count"] = 6
    save_json(ap, allow)
    code, text = run([sys.executable, "scripts/check_links.py"], dst3, timeout=30)
    out.append(record("allowlist expected_count counts citations", "check_links.py with bot_blocked expected_count=6 and 5 listed URLs", code, text))
    return out


def proof_11():
    """Derived formula two-way rule: drop an input; spec/formula mismatch that changes the value."""
    out = []

    dst, _td = copy_repo()
    mutate(
        dst / "scripts" / "provenance_derived.py",
        "0.35 x materiality + ",
        "0.35 x size + ",
    )
    mutate(
        dst / "scripts" / "provenance_derived.py",
        '"materiality high = 1, medium = 0.6, low = 0.25; "',
        '"size high = 1, medium = 0.6, low = 0.25; "',
    )
    code, text = run([sys.executable, "scripts/check_provenance.py", "--derived-only"], dst, timeout=60)
    out.append(record("derived formula drops spec input materiality", "check_provenance.py --derived-only with materiality dropped from RANK_FORMULA", code, text))

    dst2, _td2 = copy_repo()
    old = (
        '        {"kind": "count", "file": EVID, "path": "rows",\n'
        '         "where": [{"field": "thesis_effect", "op": "eq", "value": "breaks"},\n'
        '                   {"field": "category", "op": "eq", "value": "Guidance credibility"}]},\n'
        "        'count of evidence rows with thesis_effect \"breaks\" and category \"Guidance credibility\"')"
    )
    new = (
        '        {"kind": "count", "file": EVID, "path": "rows",\n'
        '         "where": [{"field": "thesis_effect", "op": "eq", "value": "breaks"},\n'
        '                   {"field": "category", "op": "eq", "value": "Capital allocation"}]},\n'
        "        'count of evidence rows with thesis_effect \"breaks\" and category \"Guidance credibility\"')"
    )
    mutate(dst2 / "scripts" / "provenance_derived.py", old, new)
    code, text = run([sys.executable, "scripts/check_provenance.py", "--derived-only"], dst2, timeout=60)
    out.append(record("spec category changed while formula still names Guidance credibility", "check_provenance.py --derived-only with spec/formula mismatch changing the count", code, text))
    return out


PROOFS = {
    1: (proof_1_browser, proof_1_static),
    2: (proof_2, None),
    3: (proof_3, None),
    4: (proof_4, None),
    5: (proof_5, None),
    6: (proof_6_browser, proof_6_static),
    7: (proof_7_browser, proof_7_static),
    8: (proof_8, None),
    9: (proof_9, None),
    10: (proof_10, None),
    11: (proof_11, None),
}


def records_for(n, mode):
    browser_fn, static_fn = PROOFS[n]
    records = []
    if mode == "browser":
        if browser_fn is not None:
            records.extend(browser_fn())
        if static_fn is not None:
            records.extend(static_fn())
    elif mode == "static":
        if static_fn is not None:
            records.extend(static_fn())
        elif browser_fn is not None:
            records.extend(browser_fn())
    return records


def show_proof(n, records):
    for r in records:
        state = "FAILED AS EXPECTED" if r["ok"] else "UNEXPECTED PASS (defect not caught)"
        print(f"  [{n}] {r['label']}: {r['cmd']} -> exit {r['code']} ({state})")
        for line in tail_relevant(r["out"]):
            print("      " + line)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--red", type=int, choices=sorted(PROOFS), help="run one red proof and exit with the target check's code")
    ap.add_argument("--mode", choices=["auto", "browser", "static"], default="auto", help="proof mode for classes 1, 6 and 7 (default auto)")
    ap.add_argument("--static", action="store_true", help="alias for --mode static")
    args = ap.parse_args()
    if args.static:
        args.mode = "static"
    if args.mode == "auto":
        mode = "browser" if browser_ready() else "static"
    else:
        mode = args.mode
    if mode == "browser" and not browser_ready():
        print("check_audit_pass6.py: SETUP ERROR (browser mode requested but Chromium or Node packages are not launchable; use --mode static)")
        return 2
    static_note = "no browser" if mode == "static" else "browser mode, plus static proofs for classes 1, 6 and 7"
    try:
        if args.red:
            n = args.red
            records = records_for(n, mode)
            show_proof(n, records)
            if records and all(r["ok"] for r in records):
                code = records[0]["code"]
                print(f"check_audit_pass6.py: RED PROOF {n} OK (target check failed with exit {code}, as expected; mode={mode}, {static_note})")
                return code if code != 0 else 1
            print(f"check_audit_pass6.py: RED PROOF {n} FAILED (at least one target check passed on injected defect; mode={mode})")
            return 2

        all_ok = True
        for n in sorted(PROOFS):
            try:
                records = records_for(n, mode)
            except Exception as e:  # noqa: BLE001
                print(f"  [{n}] harness error: {e}")
                all_ok = False
                continue
            show_proof(n, records)
            if not records or not all(r["ok"] for r in records):
                all_ok = False
        if not all_ok:
            print("check_audit_pass6.py: FAIL (one or more injected defects were not caught)")
            return 1
        print(f"check_audit_pass6.py: PASS ({len(PROOFS)} red proofs caught; all injected defects made their target checks fail; mode={mode}, {static_note})")
        return 0
    finally:
        cleanup_tmp()


if __name__ == "__main__":
    sys.exit(main())
