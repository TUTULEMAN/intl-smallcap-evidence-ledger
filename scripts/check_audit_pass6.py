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


class Output(str):
    """Combined stdout+stderr text that keeps the streams separate for the head-of-stderr rule."""

    def __new__(cls, stdout, stderr=""):
        obj = str.__new__(cls, (stdout or "") + (stderr or ""))
        obj.stdout = stdout or ""
        obj.stderr = stderr or ""
        return obj


def run(cmd, cwd, env=None, timeout=240):
    e = os.environ.copy()
    if env is not None:
        e.update(env)
    try:
        p = subprocess.run(cmd, cwd=str(cwd), capture_output=True, text=True, env=e, timeout=timeout)
        return p.returncode, Output(p.stdout or "", p.stderr or "")
    except subprocess.TimeoutExpired:
        return 124, Output("", "timed out")
    except Exception as e:  # noqa: BLE001
        return 125, Output("", f"cannot run command: {e}")


def run_py(copy, code, env=None, timeout=240):
    return run([sys.executable, "-c", code], copy, env=env, timeout=timeout)


def head_lines(text, limit=8):
    """Return the first non-empty lines, never the tail."""
    return [ln.rstrip() for ln in str(text or "").splitlines() if ln.strip()][:limit]


def proof_ok(code, out, stderr, expected):
    """A red proof passes only for exit 1, no traceback, and the expected failure class."""
    if code != 1:
        return False
    if not expected:
        return False
    classes = expected if isinstance(expected, (list, tuple)) else [expected]
    if not any(cls in out for cls in classes):
        return False
    if "Traceback (most recent call last)" in out or "Traceback (most recent call last)" in stderr:
        return False
    return True


def record(label, cmd_display, code, out, expected=""):
    text = str(out)
    stdout = getattr(out, "stdout", text)
    stderr = getattr(out, "stderr", "")
    return {
        "label": label, "cmd": cmd_display, "code": code,
        "ok": proof_ok(code, text, stderr, expected),
        "out": text, "stdout": stdout, "stderr": stderr, "expected": expected,
    }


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
        expected = "[string binding]" if "provenance" in script else "string field bindings: FAIL"
        out.append(record(f"browser {script}", f"python3 {script}", code, text, expected))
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
    return [record("static check_provenance.py --static (no browser)", "PATH='' python3 scripts/check_provenance.py --static", code, text, "[string binding]")]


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
    return [record("provenance derived-only", "python3 scripts/check_provenance.py --derived-only", code, text, "[derived formula]")]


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
    out.append(record("unlisted 403 URL on listed host", "check_links.py with stub curl returning 403 for FAKE URL", code, text, "FAIL:"))

    # B. Fake DART rcpNo failure must not be tolerated by refresh.link_check_status.
    dst2, _td2 = copy_repo()
    py = (
        "import sys\n"
        "sys.path.insert(0, 'scripts')\n"
        "import check_links, refresh\n"
        "allow, errs = check_links.load_allowlist()\n"
        "urls = [e['url'] for e in allow['tolerated_failures']['links']]\n"
        "fake = 'https://dart.fss.or.kr/dsaf001/main.do?rcpNo=99999999999999'\n"
        "fails = urls[1:] + [fake]\n"
        "out = f\"check_links.py: 57 OK, 5 known bot-blocked, {len(fails)} FAILED, 0 DOC MISMATCH, total 79\\n\"\n"
        "out += ''.join(f\"  FAIL: fake {i} -> {u} [403]\\n\" for i, u in enumerate(fails))\n"
        "ok, n, msg = refresh.link_check_status(1, out)\n"
        "print('link_check_status ok=', ok, 'n=', n, 'msg=', msg)\n"
        "raise SystemExit(0 if ok else 1)\n"
    )
    code, text = run_py(dst2, py)
    out.append(record("fake DART rcpNo tolerated by refresh", "python3 -c refresh.link_check_status with 6 fails where one listed URL is replaced by a fake DART URL", code, text, "unlisted failed URL"))

    # C. Listed URL with no last_hand_checked date must fail before any fetch.
    dst3, _td3 = copy_repo()
    ap = dst3 / "data" / "link_allowlist.json"
    allow = load_json(ap)
    allow["bot_blocked"]["links"][0].pop("last_hand_checked", None)
    save_json(ap, allow)
    code, text = run([sys.executable, "scripts/check_links.py"], dst3, timeout=30)
    out.append(record("allowlist entry with no date", "check_links.py with first listed URL date removed", code, text, "last_hand_checked"))

    # D. expected_count differs from the listed URLs must fail before any fetch.
    dst4, _td4 = copy_repo()
    ap = dst4 / "data" / "link_allowlist.json"
    allow = load_json(ap)
    allow["bot_blocked"]["expected_count"] = 6
    save_json(ap, allow)
    code, text = run([sys.executable, "scripts/check_links.py"], dst4, timeout=30)
    out.append(record("allowlist expected_count mismatch", "check_links.py with bot_blocked expected_count=6 and 5 listed URLs", code, text, "expected_count"))
    return out


def proof_4():
    """FAIL detail line must print the link's own code: inject stale loop-code behaviour."""
    dst, _td = copy_repo()
    path = dst / "scripts" / "check_links.py"
    old = (
        '    for label, u, fail_code in report["fails"]:\n'
        '        exp = (report.get("failed_expected") or {}).get((label, u, fail_code))\n'
        '        if fail_code == "429":\n'
        '            actual = "HTTP 429 rate limited, not a 403 bot block"\n'
        '        elif exp:\n'
        '            actual = f"HTTP {fail_code} for a listed URL with expected_codes={exp}"\n'
        '        else:\n'
        '            actual = f"HTTP {fail_code} for an unlisted URL"\n'
        '        print(f"  FAIL: {label} -> {u} [{fail_code}] expected=\\"HTTP 200 or an allowlisted expected code\\" actual=\\"{actual}\\"")'
    )
    new = (
        '    last_code = "200"\n'
        '    for label, u, fail_code in report["fails"]:\n'
        '        print(f"  FAIL: {label} -> {u} [{last_code}] expected=\\"HTTP 200 or an allowlisted expected code\\" actual=\\"HTTP {last_code} for an unlisted URL\\"")'
    )
    mutate(path, old, new)
    code, text = run([sys.executable, "scripts/check_links.py", "--self-test"], dst, timeout=30)
    return [record("stale loop code on FAIL line", "python3 scripts/check_links.py --self-test on injected stale-code bug", code, text, "FAIL check_links.py self-test")]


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
    return [record("asset note plant-state claim", "validate_data.py with 'stopped' appended to Toho Onahama note", code, text, "physical state claim")]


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
        expected = "[filtered ledger]" if "provenance" in script else "filtered ledger count: FAIL"
        out.append(record(f"browser {script}", f"python3 {script} with Enter filter stamped rows.visible.length", code, text, expected))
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
    return [record("static check_provenance.py --static (no browser)", "PATH='' python3 scripts/check_provenance.py --static", code, text, "[filtered ledger]")]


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
    return [record("browser README date-only rule declaration", "check_provenance.py with README scene datetime declaration removed", code, text, "[precision declaration]")]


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
    return [record("static check_provenance.py --static (no browser)", "PATH='' python3 scripts/check_provenance.py --static", code, text, "[precision declaration]")]


def proof_8():
    """Physical constants must agree between fetch script, data and app.js page text."""
    out = []

    dst, _td = copy_repo()
    mutate(dst / "scripts" / "fetch_physical_checks.py", "CLOUD_COVER_THRESHOLD_PCT = 30", "CLOUD_COVER_THRESHOLD_PCT = 25")
    code, text = run([sys.executable, "scripts/check_physical_constants.py"], dst, timeout=30)
    out.append(record("fetch constant disagrees with data", "check_physical_constants.py with CLOUD_COVER_THRESHOLD_PCT=25", code, text, "constants expected"))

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
    out.append(record("page text hard-codes constants", "check_physical_constants.py with app.js 30% and 5 days restored as literals", code, text, "hard-coded literal"))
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
    out.append(record("country-only filtered count stamped rows.visible.length", "PATH='' python3 scripts/check_provenance.py --static", code, text, "[filtered ledger]"))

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
    out.append(record("text filtered derived record missing", "PATH='' python3 scripts/check_provenance.py --static", code, text, "[bad derived]"))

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
    out.append(record("combined filtered count path omits text state", "PATH='' python3 scripts/check_provenance.py --static", code, text, "[filtered ledger]"))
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
    out.append(record("duplicate exact URL in allowlist", "check_links.py with shared emarketstorage URL listed twice", code, text, "duplicate URL"))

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
    out.append(record("allowlist records missing danieli free_float", "check_links.py with danieli free_float removed from shared URL records", code, text, "records:"))

    # C. expected_count must count URLs, not citations (old 6 citations vs 5 URLs).
    dst3, _td3 = copy_repo()
    ap = dst3 / "data" / "link_allowlist.json"
    allow = load_json(ap)
    allow["bot_blocked"]["expected_count"] = 6
    save_json(ap, allow)
    code, text = run([sys.executable, "scripts/check_links.py"], dst3, timeout=30)
    out.append(record("allowlist expected_count counts citations", "check_links.py with bot_blocked expected_count=6 and 5 listed URLs", code, text, "expected_count"))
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
    out.append(record("derived formula drops spec input materiality", "check_provenance.py --derived-only with materiality dropped from RANK_FORMULA", code, text, "[bad derived]"))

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
    out.append(record("spec category changed while formula still names Guidance credibility", "check_provenance.py --derived-only with spec/formula mismatch changing the count", code, text, "[bad derived]"))
    return out


def write_stub_curl(tmp, overrides=None):
    """Write a stub curl returning fixed HTTP codes; overrides map shell patterns to codes."""
    stub = tmp / "bin"
    stub.mkdir(parents=True, exist_ok=True)
    lines = [
        "#!/bin/sh\n",
        "out=\"\"; url=\"\"\n",
        "while [ $# -gt 0 ]; do\n",
        "  case \"$1\" in\n",
        "    -o|-A|-w|-m) if [ \"$1\" = \"-o\" ]; then out=\"$2\"; fi; shift 2;;\n",
        "    -*) shift;;\n",
        "    *) url=\"$1\"; shift;;\n",
        "  esac\n",
        "done\n",
        "case \"$url\" in\n",
    ]
    for pat, code in (overrides or []):
        lines.append(f"  {pat}) code={code};;\n")
    lines += [
        "  *emarketstorage*|*ft.com*|*fisco*|*marketscreener*) code=403;;\n",
        "  *dart.fss.or.kr*|*kind.krx.co.kr*) code=000;;\n",
        "  *) code=200;;\n",
        "esac\n",
        "[ -n \"$out\" ] && : > \"$out\"\n",
        "printf '%s' \"$code\"\n",
        "exit 0\n",
    ]
    curl = stub / "curl"
    curl.write_text("".join(lines), encoding="utf-8")
    curl.chmod(curl.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return stub


def proof_12():
    """Allowlist honesty: expected codes, 429 apart, multiset, freshness, still cited."""
    out = []
    dst, tmp = copy_repo()
    for i, bad in enumerate(("404", "410", "500", "429")):
        stub = write_stub_curl(tmp / f"stub{i}", [("*ft.com*", bad)])
        env = {"PATH": f"{stub}:{os.environ.get('PATH', '')}"}
        code, text = run([sys.executable, "scripts/check_links.py"], dst, env=env, timeout=120)
        label = f"listed bot_blocked URL returns HTTP {bad}"
        out.append(record(label, f"check_links.py with stub curl returning {bad} for listed ft.com URL", code, text, "listed bot_blocked URL returned"))

    stub = write_stub_curl(tmp / "stub_tol", [("*20251218800677*", "500")])
    env = {"PATH": f"{stub}:{os.environ.get('PATH', '')}"}
    code, text = run([sys.executable, "scripts/check_links.py"], dst, env=env, timeout=120)
    out.append(record("listed tolerated URL returns HTTP 500", "check_links.py with stub curl returning 500 for listed DART URL", code, text, "listed tolerated URL returned an unexpected HTTP code"))

    dst2, _td2 = copy_repo()
    ap = dst2 / "data" / "link_allowlist.json"
    allow = load_json(ap)
    allow["bot_blocked"]["links"][0]["last_hand_checked"] = "2025-01-01"
    save_json(ap, allow)
    code, text = run([sys.executable, "scripts/check_links.py"], dst2, timeout=30)
    out.append(record("stale last_hand_checked date", "check_links.py with last_hand_checked 2025-01-01", code, text, "freshness limit"))

    dst3, _td3 = copy_repo()
    comp_path = dst3 / "data" / "companies.json"
    comp = load_json(comp_path)
    for c in comp["companies"]:
        if c["id"] == "nihon-yamamura-glass":
            c["free_float"]["source"] = "https://example.invalid/no-longer-cited"
            break
    save_json(comp_path, comp)
    code, text = run([sys.executable, "scripts/check_links.py"], dst3, timeout=30)
    out.append(record("listed URL no longer cited by data", "check_links.py with ft.com URL removed from companies.json", code, text, "not cited by any record"))

    dst4, _td4 = copy_repo()
    ap = dst4 / "data" / "link_allowlist.json"
    allow = load_json(ap)
    allow["bot_blocked"]["links"][0]["expected_codes"] = ["404"]
    save_json(ap, allow)
    code, text = run([sys.executable, "scripts/check_links.py"], dst4, timeout=30)
    out.append(record("bot_blocked expected_codes allows 404", "check_links.py with bot_blocked expected_codes [404]", code, text, "expected_codes"))

    dst5, _td5 = copy_repo()
    py = (
        "import sys\n"
        "sys.path.insert(0, 'scripts')\n"
        "import check_links\n"
        "allow, errs = check_links.load_allowlist()\n"
        "blocked = [e['url'] for e in allow['bot_blocked']['links']]\n"
        "urls = blocked[:-1] + ['https://example.invalid/swapped-blocked.pdf']\n"
        "items = [{'label': 'blocked test', 'url': u, 'row': None} for u in urls]\n"
        "fetched = [('403', b'') for _ in urls]\n"
        "report = check_links.evaluate(items, fetched, allow)\n"
        "mismatch = [m for m in report['allow_fails'] if 'bot_blocked URL multiset' in m]\n"
        "for m in report['allow_fails']:\n"
        "    print('  ALLOWLIST FAIL [allowlist]: ' + m)\n"
        "print('multiset mismatch found:', bool(mismatch))\n"
        "raise SystemExit(1 if mismatch else 0)\n"
    )
    code, text = run_py(dst5, py, timeout=30)
    out.append(record("bot_blocked URL multiset differs with same count", "check_links.evaluate with 5 blocked URLs where one listed URL is swapped", code, text, "bot_blocked URL multiset"))
    return out


def proof_13():
    """Physical constants check reads the fetch filter and scans method and app wording."""
    out = []

    dst, _td = copy_repo()
    mutate(
        dst / "scripts" / "fetch_physical_checks.py",
        's["cloud_cover"] < CLOUD_COVER_THRESHOLD_PCT',
        's["cloud_cover"] < 20',
    )
    code, text = run([sys.executable, "scripts/check_physical_constants.py"], dst, timeout=30)
    out.append(record("fetch filter uses literal 20 while constant is 30", "check_physical_constants.py with fetch filter cloud_cover < 20 and constant 30", code, text, "fetch filter comparison value"))

    dst2, _td2 = copy_repo()
    pp = dst2 / "data" / "physical_checks.json"
    checks = load_json(pp)
    checks["method"] = str(checks.get("method") or "") + " Cloud cover under 20% counts as clear; nominal revisit every 10 days."
    save_json(pp, checks)
    code, text = run([sys.executable, "scripts/check_physical_constants.py"], dst2, timeout=30)
    out.append(record("method text names contradictory 20% cloud and 10 day revisit", "check_physical_constants.py with method text cloud cover under 20% and revisit every 10 days", code, text, "data/physical_checks.json method"))

    dst3, _td3 = copy_repo()
    app = dst3 / "app.js"
    mutate(
        app,
        "Commercial imagery (Planet, SkySat, SAR) was not bought or used.",
        "Any scene with 20% cloud is treated as clear and revisit is every 10 days. Commercial imagery (Planet, SkySat, SAR) was not bought or used.",
    )
    code, text = run([sys.executable, "scripts/check_physical_constants.py"], dst3, timeout=30)
    out.append(record("app.js wording names contradictory cloud and revisit numbers", "check_physical_constants.py with app.js wording 20% cloud and revisit every 10 days", code, text, "app.js wording"))
    return out


def proof_14():
    """Plant-state rule: synonyms, evidence and company text, specific asset id backing."""
    out = []

    dst, _td = copy_repo()
    ap = dst / "data" / "assets.geo.json"
    assets = load_json(ap)
    for a in assets["assets"]:
        if a["id"] == "toho-onahama":
            a["source_note"] += " Zinc roaster halted and operating; site suspended, mothballed, ramping and shut."
            break
    save_json(ap, assets)
    code, text = run([sys.executable, "scripts/validate_data.py"], dst, timeout=60)
    out.append(record("asset source note with all six new plant-state synonyms", "validate_data.py with halted, operating, suspended, mothballed, ramping and shut appended to Toho Onahama note", code, text, "physical state claim"))

    dst2, _td2 = copy_repo()
    evp = dst2 / "data" / "evidence.json"
    ev = load_json(evp)
    for r in ev["rows"]:
        if r["id"] == "E06":
            r["summary_en"] += " Takaoka Plant halted and operating."
            break
    save_json(evp, ev)
    code, text = run([sys.executable, "scripts/validate_data.py"], dst2, timeout=60)
    out.append(record("evidence summary plant-state claim tied to Takaoka Plant", "validate_data.py with Takaoka Plant halted and operating appended to E06 summary", code, text, "physical state claim"))

    dst3, _td3 = copy_repo()
    cp = dst3 / "data" / "companies.json"
    comp = load_json(cp)
    for c in comp["companies"]:
        if c["id"] == "young-poong":
            c["thesis"] += " Seokpo Refinery shut."
            break
    save_json(cp, comp)
    code, text = run([sys.executable, "scripts/validate_data.py"], dst3, timeout=60)
    out.append(record("company thesis plant-state claim tied to Seokpo Refinery", "validate_data.py with Seokpo Refinery shut appended to young-poong thesis", code, text, "physical state claim"))

    dst4, _td4 = copy_repo()
    pp = dst4 / "data" / "physical_checks.json"
    checks = load_json(pp)
    checks["physical_changes_claimed"] = 1
    save_json(pp, checks)
    ap4 = dst4 / "data" / "assets.geo.json"
    assets4 = load_json(ap4)
    for a in assets4["assets"]:
        if a["id"] == "toho-onahama":
            a["source_note"] += " Zinc roaster stopped."
            break
    save_json(ap4, assets4)
    code, text = run([sys.executable, "scripts/validate_data.py"], dst4, timeout=60)
    out.append(record("global physical_changes_claimed flag does not back an asset claim", "validate_data.py with physical_changes_claimed=1 and stopped added to Toho Onahama note", code, text, "per-asset"))

    dst5, _td5 = copy_repo()
    evp5 = dst5 / "data" / "evidence.json"
    ev5 = load_json(evp5)
    for r in ev5["rows"]:
        if r["id"] == "E01":
            r["summary_en"] += " A plant was halted."
            break
    save_json(evp5, ev5)
    code, text = run([sys.executable, "scripts/validate_data.py"], dst5, timeout=60)
    out.append(record("evidence summary plant-state claim with no specific asset id", "validate_data.py with 'A plant was halted' appended to E01 summary", code, text, "tied to a specific registered asset id"))
    return out


def proof_15_browser():
    """Minus sign kept in token list; word-only stamped strings bound by rendered text."""
    out = []

    dst, _td = copy_repo()
    mutate(
        dst / "app.js",
        'style="white-space:normal;min-width:220px;max-width:330px">${esc(r.magnitude_text)}</td>',
        'style="white-space:normal;min-width:220px;max-width:330px">${esc(r.magnitude_text.replace("-22.0%", "22.0%"))}</td>',
        count=1,
    )
    for script in ("scripts/check_provenance.py", "scripts/check_live_figures.py"):
        code, text = run([sys.executable, script], dst, timeout=240)
        expected = "[string binding]" if "provenance" in script else "string field bindings: FAIL"
        out.append(record(f"browser minus sign dropped in ledger ({script})", f"python3 {script} with -22.0% rendered as 22.0%", code, text, expected))

    dst2, _td2 = copy_repo()
    mutate(
        dst2 / "app.js",
        '<span class="ev-inline" data-pf="data/evidence.json" data-pd="${esc(evPath(r, "event_type"))}">${esc(r.event_type)}</span>',
        '<span class="ev-inline" data-pf="data/evidence.json" data-pd="${esc(evPath(r, "event_type"))}">${esc("Dividend cut")}</span>',
        count=1,
    )
    for script in ("scripts/check_provenance.py", "scripts/check_live_figures.py"):
        code, text = run([sys.executable, script], dst2, timeout=240)
        expected = "[string binding]" if "provenance" in script else "string field bindings: FAIL"
        out.append(record(f"browser word-only event_type rendered as different words ({script})", f"python3 {script} with rank-card event_type rendered as Dividend cut", code, text, expected))
    return out


def proof_15_static():
    """Saved DOM snapshot: minus sign token and word-only rendered text are both bound."""
    out = []

    dst, _td = copy_repo()
    fp = dst / "tests" / "fixtures" / "dom_snapshot.json"
    fixture = load_json(fp)
    hit = False
    for b in fixture.get("stringBindings", []):
        if b.get("view") == "ledger" and b.get("field") == "rows[26].magnitude_text":
            b["tokens"] = [str(x).replace("-22.0%", "22.0%") for x in b.get("tokens", [])]
            b["text"] = str(b.get("text") or "").replace("-22.0%", "22.0%")
            hit = True
            break
    if not hit:
        raise RuntimeError("fixture binding ledger rows[26].magnitude_text not found")
    save_json(fp, fixture)
    code, text = run_static_check(dst)
    out.append(record("static minus sign dropped from saved token list", "PATH='' python3 scripts/check_provenance.py --static", code, text, "[string binding]"))

    dst2, _td2 = copy_repo()
    fp2 = dst2 / "tests" / "fixtures" / "dom_snapshot.json"
    fixture2 = load_json(fp2)
    hit = False
    for b in fixture2.get("stringBindings", []):
        if b.get("view") == "ledger" and b.get("field") == "rows[0].event_type" and not b.get("tokens"):
            b["text"] = "Dividend cut"
            hit = True
            break
    if not hit:
        raise RuntimeError("fixture word-only binding ledger rows[0].event_type not found")
    save_json(fp2, fixture2)
    code, text = run_static_check(dst2)
    out.append(record("static word-only stamped string rendered as different words", "PATH='' python3 scripts/check_provenance.py --static", code, text, "[string binding]"))
    return out


def proof_16_browser():
    """Thesis contracts must show the derived label and the inputs for computed values."""
    out = []

    dst, _td = copy_repo()
    mutate(
        dst / "app.js",
        "? ' <span class=\"chip derived-label\">derived</span>' : \"\"",
        '? "" : ""',
        count=2,
    )
    code, text = run([sys.executable, "scripts/check_provenance.py"], dst, timeout=240)
    out.append(record("browser derived label removed from market cap / free float rows", "check_provenance.py with derived-label chip removed", code, text, "[derived label]"))

    dst2, _td2 = copy_repo()
    mutate(
        dst2 / "app.js",
        "c.free_float.note ? ` (<span data-pf=\"data/companies.json\"",
        "(c.free_float.note && /third-party|quote page/i.test(c.free_float.note)) ? ` (<span data-pf=\"data/companies.json\"",
        count=1,
    )
    code, text = run([sys.executable, "scripts/check_provenance.py"], dst2, timeout=240)
    out.append(record("browser derived free float inputs hidden again", "check_provenance.py with free_float note shown only for third-party notes", code, text, "[derived label]"))
    return out


def proof_16_static():
    """Saved DOM snapshot: derived label and inputs are checked in browser-free mode too."""
    out = []

    dst, _td = copy_repo()
    fp = dst / "tests" / "fixtures" / "dom_snapshot.json"
    fixture = load_json(fp)
    hit = False
    for card in fixture.get("contractCards", []):
        if card.get("name") == "Taekwang Industrial Co., Ltd.":
            card["derivedLabels"] = []
            hit = True
            break
    if not hit:
        raise RuntimeError("fixture Taekwang contract card not found")
    save_json(fp, fixture)
    code, text = run_static_check(dst)
    out.append(record("static derived label removed from saved Taekwang card", "PATH='' python3 scripts/check_provenance.py --static", code, text, "[derived label]"))

    dst2, _td2 = copy_repo()
    fp2 = dst2 / "tests" / "fixtures" / "dom_snapshot.json"
    fixture2 = load_json(fp2)
    hit = False
    for card in fixture2.get("contractCards", []):
        if card.get("name") == "Bulten AB":
            card["marketCap"] = "Market cap: 907.7 SEK at 2026-12-24"
            hit = True
            break
    if not hit:
        raise RuntimeError("fixture Bulten contract card not found")
    save_json(fp2, fixture2)
    code, text = run_static_check(dst2)
    out.append(record("static derived market cap inputs hidden from saved Bulten card", "PATH='' python3 scripts/check_provenance.py --static", code, text, "[derived label]"))
    return out


def proof_17_browser():
    """390 px rank header must wrap so name, ticker, score and bars all show."""
    dst, _td = copy_repo()
    mutate(
        dst / "styles.css",
        ".rank-head{flex-wrap:wrap;white-space:normal;overflow:visible;row-gap:4px}",
        ".rank-head{flex-wrap:nowrap;white-space:nowrap;overflow:hidden;row-gap:4px}",
    )
    run([sys.executable, "scripts/make_offline_bundle.py"], dst, timeout=60)
    code, text = run([sys.executable, "scripts/check_ui_states.py"], dst, timeout=240)
    return [record("browser 390 px narrow header nowrap on rank cards, decisions, Monday pack and exceptions", "check_ui_states.py with narrow .rank-head restored to nowrap", code, text, "390 px narrow layout")]


def proof_17_static():
    """Browser-free narrow CSS guard catches the nowrap header rule."""
    dst, _td = copy_repo()
    mutate(
        dst / "styles.css",
        ".rank-head{flex-wrap:wrap;white-space:normal;overflow:visible;row-gap:4px}",
        ".rank-head{flex-wrap:nowrap;white-space:nowrap;overflow:hidden;row-gap:4px}",
    )
    code, text = run([sys.executable, "scripts/check_ui_states.py", "--static"], dst, env=NO_BROWSER_ENV, timeout=30)
    return [record("static narrow CSS guard (no browser)", "PATH='' python3 scripts/check_ui_states.py --static", code, text, "[narrow layout]")]


def proof_18_browser():
    """Ledger filter state lives in the hash, deep links apply filters, reload keeps them."""
    out = []

    dst, _td = copy_repo()
    mutate(
        dst / "app.js",
        '    if (hash.indexOf("ledger?") === 0) {\n      const params = new URLSearchParams(hash.slice("ledger?".length));',
        '    if (hash.indexOf("ledger?") === 0) {\n      return { view: "ledger", unknown: "", filters: { decision: "All", country: "All", text: "" } };\n      const params = new URLSearchParams(hash.slice("ledger?".length));',
    )
    run([sys.executable, "scripts/make_offline_bundle.py"], dst, timeout=60)
    code, text = run([sys.executable, "scripts/check_ui_states.py"], dst, timeout=240)
    out.append(record("browser filtered ledger deep link ignores hash filters", "check_ui_states.py with parseHash returning default ledger filters for ledger? query", code, text, "ledger filtered deep link"))

    dst2, _td2 = copy_repo()
    mutate(dst2 / "app.js", "    if (parsed.filters) {", "    if (false && parsed.filters) {")
    run([sys.executable, "scripts/make_offline_bundle.py"], dst2, timeout=60)
    code, text = run([sys.executable, "scripts/check_ui_states.py"], dst2, timeout=240)
    out.append(record("browser reload drops ledger filters", "check_ui_states.py with applyHash ignoring parsed ledger filters", code, text, "ledger filter reload"))
    return out


def proof_18_static():
    """Browser-free guard catches a ledger filter handler that does not sync the hash."""
    dst, _td = copy_repo()
    mutate(
        dst / "app.js",
        "if (fd) fd.onchange = () => { STATE.ledger.decision = fd.value; syncLedgerHash(); render(); };",
        "if (fd) fd.onchange = () => { STATE.ledger.decision = fd.value; render(); };",
    )
    code, text = run([sys.executable, "scripts/check_ui_states.py", "--static"], dst, env=NO_BROWSER_ENV, timeout=30)
    return [record("static deep link hash guard (no browser)", "PATH='' python3 scripts/check_ui_states.py --static", code, text, "[deep link]")]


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
    12: (proof_12, None),
    13: (proof_13, None),
    14: (proof_14, None),
    15: (proof_15_browser, proof_15_static),
    16: (proof_16_browser, proof_16_static),
    17: (proof_17_browser, proof_17_static),
    18: (proof_18_browser, proof_18_static),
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


def relevant_lines(r, limit=6):
    text = r.get("out") or ""
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    expected = r.get("expected") or ""
    classes = expected if isinstance(expected, (list, tuple)) else [expected]
    hits = [ln for ln in lines if any(cls and cls in ln for cls in classes)]
    if hits:
        return hits[:limit]
    wanted = [ln for ln in lines if ("FAIL" in ln or "Error" in ln or "Traceback" in ln or "expected" in ln)]
    return (wanted or lines)[:limit]


def show_proof(n, records):
    for r in records:
        if r["ok"]:
            state = "FAILED AS EXPECTED"
        elif r["code"] == 0:
            state = "UNEXPECTED PASS (defect not caught)"
        elif r["code"] != 1:
            state = f"BROKEN SETUP (target check exited {r['code']}, not a caught defect)"
        else:
            state = "BROKEN SETUP (expected failure class missing or traceback)"
        print(f"  [{n}] {r['label']}: {r['cmd']} -> exit {r['code']} (expected class {r['expected']!r}; {state})")
        for line in relevant_lines(r):
            print("      " + line)
        stderr = r.get("stderr") or ""
        if stderr.strip():
            for line in head_lines(stderr, 6):
                print("      stderr head: " + line)
        if not r["ok"] and not any(cls and cls in (r.get("out") or "") for cls in (r["expected"] if isinstance(r["expected"], (list, tuple)) else [r["expected"]])):
            print(f"      expected failure class {r['expected']!r} missing from target check output")


def self_test_setup_guards():
    """Class 2 proof: a crash or a nonzero exit without the expected class must fail a proof."""
    checks = []
    checks.append(("nonzero exit without expected class is rejected", proof_ok(1, "some failure with no class", "", "[string binding]") is False))
    checks.append(("crash with traceback is rejected", proof_ok(1, "Traceback (most recent call last):\nRuntimeError: boom", "Traceback (most recent call last):\nRuntimeError: boom", "[string binding]") is False))
    checks.append(("zero exit is rejected", proof_ok(0, "PASS [string binding]", "", "[string binding]") is False))
    checks.append(("unexpected exit code 2 is rejected", proof_ok(2, "FAIL [string binding]", "", "[string binding]") is False))
    checks.append(("exit 1 with expected class is accepted", proof_ok(1, "check_provenance.py: FAIL [string binding] rendered token", "", "[string binding]") is True))
    sample = "\n".join(f"stderr-line-{i}" for i in range(1, 10))
    checks.append(("stderr shows the head, not the last line", head_lines(sample, 4) == ["stderr-line-1", "stderr-line-2", "stderr-line-3", "stderr-line-4"]))
    # Precision declaration must fail check_provenance before any browser/node launch.
    dst, _td = copy_repo()
    mutate(
        dst / "README.md",
        "scene datetimes truncated to the date (YYYY-MM-DD) from the stored ISO timestamp, with the count of records that use that rule reported on PASS",
        "scene timestamps shown as before",
    )
    code, text = run([sys.executable, "scripts/check_provenance.py"], dst, env=NO_BROWSER_ENV, timeout=60)
    out = str(text)
    checks.append((
        "precision declaration runs before any browser",
        code == 1 and "[precision declaration]" in out and "no browser launched" in out and "runner exit" not in out and "node not found" not in out,
    ))
    failed = 0
    for name, ok in checks:
        print(f"  [self-test] {name}: {'PASS' if ok else 'FAIL'}")
        if not ok:
            failed += 1
    if failed:
        print(f"check_audit_pass6.py: FAIL self-test ({failed} broken-setup guard(s) did not reject)")
        return 1
    print("check_audit_pass6.py: PASS self-test (broken setup rejected: crash, nonzero exit without expected class, zero exit and unexpected exit code all fail the proof; stderr head printed; precision declaration checked before any browser)")
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--red", type=int, choices=sorted(PROOFS), help="run one red proof and exit with the target check's code")
    ap.add_argument("--mode", choices=["auto", "browser", "static"], default="auto", help="proof mode for classes 1, 6 and 7 (default auto)")
    ap.add_argument("--static", action="store_true", help="alias for --mode static")
    ap.add_argument("--self-test", action="store_true", help="verify broken-setup guards for class 2")
    args = ap.parse_args()
    if args.static:
        args.mode = "static"
    if args.self_test:
        try:
            return self_test_setup_guards()
        finally:
            cleanup_tmp()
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
                print(f"check_audit_pass6.py: RED PROOF {n} OK (target check failed with exit {code} and the expected failure class; mode={mode}, {static_note})")
                return code if code != 0 else 1
            print(f"check_audit_pass6.py: RED PROOF {n} FAILED (broken setup rejected: target did not fail with exit 1 and the expected failure class; mode={mode})")
            return 2

        all_ok = True
        order = sorted(PROOFS)
        if mode == "browser":
            # Class 7 (precision declaration) runs before any browser proof.
            order = [7] + [n for n in order if n != 7]
        for n in order:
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
            print("check_audit_pass6.py: FAIL (one or more injected defects were not caught, or a proof had a broken setup)")
            return 1
        print(f"check_audit_pass6.py: PASS ({len(PROOFS)} red proofs caught; all injected defects made their target checks fail with exit 1 and the expected failure class; mode={mode}, {static_note}; required static mode is run separately with --mode static)")
        return 0
    finally:
        cleanup_tmp()


if __name__ == "__main__":
    sys.exit(main())
