#!/usr/bin/env python3
"""Regression harness for the eight audit pass 6 defect classes.

Each class injects its defect into a temporary copy of this repository and runs
the relevant check. A red proof is good when the target check fails (non-zero
exit). Run with no arguments to verify all eight classes are caught (exit 0
when every injected defect is caught, 1 otherwise). Run --red N to execute one
proof and exit with the target check's failing code (expected 1); exit 2 means
the injected defect was not caught.

Run:  python3 scripts/check_audit_pass6.py
      python3 scripts/check_audit_pass6.py --red 1
"""
import argparse
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
IGNORE = shutil.ignore_patterns(".git", "dist", "__pycache__", "node_modules", "*.pyc")
CREATED_TMP = []


def copy_repo():
    td = Path(tempfile.mkdtemp(prefix="audit-pass6-"))
    CREATED_TMP.append(td)
    dst = td / "repo"
    shutil.copytree(ROOT, dst, ignore=IGNORE)
    return dst, td


def cleanup_tmp():
    for td in CREATED_TMP:
        shutil.rmtree(td, ignore_errors=True)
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
    if env:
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


def proof_1():
    """String field binding: replace 6.3% in E01 prose while stamp stays magnitude_text."""
    dst, _td = copy_repo()
    app = dst / "app.js"
    old = 'style="white-space:normal;min-width:220px;max-width:330px">${esc(r.magnitude_text)}</td>'
    new = 'style="white-space:normal;min-width:220px;max-width:330px">${esc(r.magnitude_text.split("6.3%").join("5,000,000"))}</td>'
    mutate(app, old, new, count=1)
    out = []
    for script in ("scripts/check_provenance.py", "scripts/check_live_figures.py"):
        code, text = run([sys.executable, script], dst, timeout=240)
        out.append(record(script, f"python3 {script}", code, text))
    return out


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
        "out = f\"check_links.py: 60 OK, 6 known bot-blocked, {len(fails)} FAILED, 0 DOC MISMATCH, total 79\\n\"\n"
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

    # D. expected_count differs from the list must fail before any fetch.
    dst4, _td4 = copy_repo()
    ap = dst4 / "data" / "link_allowlist.json"
    allow = load_json(ap)
    allow["bot_blocked"]["expected_count"] = 5
    save_json(ap, allow)
    code, text = run([sys.executable, "scripts/check_links.py"], dst4, timeout=30)
    out.append(record("allowlist expected_count mismatch", "check_links.py with bot_blocked expected_count=5 and 6 listed URLs", code, text))
    return out


def proof_4():
    """FAIL detail line must print the link's own code: inject stale loop-code behaviour."""
    dst, _td = copy_repo()
    path = dst / "scripts" / "check_links.py"
    old = "    for label, u, fail_code in report[\"fails\"]:\n        print(f\"  FAIL: {label} -> {u} [{fail_code}]\")"
    new = "    last_code = \"200\"\n    for label, u, fail_code in report[\"fails\"]:\n        print(f\"  FAIL: {label} -> {u} [{last_code}]\")"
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


def proof_6():
    """Filtered ledger count stamped with rows.visible.length (wrong record for Enter)."""
    dst, _td = copy_repo()
    app = dst / "app.js"
    old = '(L.decision !== "All" && L.country === "All" ? `rows.decisions.${L.decision}.length` : "")'
    new = '(L.decision !== "All" && L.country === "All" ? "rows.visible.length" : "")'
    mutate(app, old, new)
    out = []
    for script in ("scripts/check_provenance.py", "scripts/check_live_figures.py"):
        code, text = run([sys.executable, script], dst, timeout=240)
        out.append(record(script, f"python3 {script} with Enter filter stamped rows.visible.length", code, text))
    return out


def proof_7():
    """Scene datetime date-only rule missing from README must fail check_provenance."""
    dst, _td = copy_repo()
    readme = dst / "README.md"
    mutate(
        readme,
        "scene datetimes truncated to the date (YYYY-MM-DD) from the stored ISO timestamp, with the count of records that use that rule reported on PASS",
        "scene timestamps shown as before",
    )
    code, text = run([sys.executable, "scripts/check_provenance.py"], dst, timeout=240)
    return [record("README date-only rule declaration", "check_provenance.py with README scene datetime declaration removed", code, text)]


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


PROOFS = {
    1: proof_1,
    2: proof_2,
    3: proof_3,
    4: proof_4,
    5: proof_5,
    6: proof_6,
    7: proof_7,
    8: proof_8,
}


def show_proof(n, records):
    for r in records:
        state = "FAILED AS EXPECTED" if r["ok"] else "UNEXPECTED PASS (defect not caught)"
        print(f"  [{n}] {r['label']}: {r['cmd']} -> exit {r['code']} ({state})")
        for line in tail_relevant(r["out"]):
            print("      " + line)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--red", type=int, choices=sorted(PROOFS), help="run one red proof and exit with the target check's code")
    args = ap.parse_args()
    try:
        if args.red:
            n = args.red
            records = PROOFS[n]()
            show_proof(n, records)
            if all(r["ok"] for r in records):
                code = records[0]["code"]
                print(f"check_audit_pass6.py: RED PROOF {n} OK (target check failed with exit {code}, as expected)")
                return code if code != 0 else 1
            print(f"check_audit_pass6.py: RED PROOF {n} FAILED (at least one target check passed on injected defect)")
            return 2

        all_ok = True
        for n in sorted(PROOFS):
            try:
                records = PROOFS[n]()
            except Exception as e:  # noqa: BLE001
                print(f"  [{n}] harness error: {e}")
                all_ok = False
                continue
            show_proof(n, records)
            if not all(r["ok"] for r in records):
                all_ok = False
        if not all_ok:
            print("check_audit_pass6.py: FAIL (one or more injected defects were not caught)")
            return 1
        print("check_audit_pass6.py: PASS (8 red proofs caught: all injected defects made their target checks fail)")
        return 0
    finally:
        cleanup_tmp()


if __name__ == "__main__":
    sys.exit(main())
