#!/usr/bin/env python3
"""Regression harness for the audit pass 8 check holes and honesty defects.

Each proof module in scripts/audit_pass8/class_NN.py injects one attack into a
temporary copy of this repository and runs the target check. A red proof is
good when the target check exits 1 with the expected failure class and no
traceback. Run with no arguments to verify every available proof is caught.
Run --red N to run one proof. Exit 1 means the defect was caught; exit 2 means
the injected defect was not caught or the proof setup was broken.

Static mode runs browser-free proofs. Browser mode also runs proofs that need
Chromium (computed visibility, 390 px geometry, hashchange and history).
Classes 13 and 19 have both rich browser proofs and browser-free static proofs.

Run:  python3 scripts/check_audit_pass8.py
      python3 scripts/check_audit_pass8.py --mode static
      python3 scripts/check_audit_pass8.py --red 1 --mode static
"""
import argparse
import importlib.util
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS_DIR))
import check_audit_pass6 as p6  # noqa: E402

PROOF_DIR = SCRIPTS_DIR / "audit_pass8"


def proof_numbers():
    if not PROOF_DIR.is_dir():
        return []
    out = []
    for path in sorted(PROOF_DIR.glob("class_*.py")):
        stem = path.stem.split("_", 1)[1]
        if stem.isdigit():
            out.append(int(stem))
    return sorted(out)


def load_proof(n):
    path = PROOF_DIR / f"class_{n:02d}.py"
    if not path.is_file():
        raise FileNotFoundError(f"proof module not found: {path}")
    spec = importlib.util.spec_from_file_location(f"audit_pass8_class_{n:02d}", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def records_for(n, mode):
    mod = load_proof(n)
    records = []
    if mode == "browser":
        if hasattr(mod, "browser"):
            records.extend(mod.browser())
        if hasattr(mod, "static"):
            records.extend(mod.static())
    else:
        if hasattr(mod, "static"):
            records.extend(mod.static())
        elif hasattr(mod, "browser"):
            records.extend(mod.browser())
    return records


def mode_note(mode, nums):
    if mode == "static":
        return "no browser"
    browser_classes = [n for n in nums if hasattr(load_proof(n), "browser")]
    if browser_classes:
        return "browser mode, plus static proofs; browser-dependent classes: " + ", ".join(str(n) for n in browser_classes)
    return "browser mode, no browser needed for these proofs"


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--red", type=int, help="run one proof and exit with the target check's code")
    ap.add_argument("--mode", choices=["auto", "browser", "static"], default="auto")
    ap.add_argument("--static", action="store_true", help="alias for --mode static")
    args = ap.parse_args()
    if args.static:
        args.mode = "static"
    if args.mode == "auto":
        mode = "browser" if p6.browser_ready() else "static"
    else:
        mode = args.mode
    if mode == "browser" and not p6.browser_ready():
        print("check_audit_pass8.py: SETUP ERROR (browser mode requested but Chromium or Node packages are not launchable; use --mode static)")
        return 2
    nums = proof_numbers()
    if args.red:
        n = args.red
        if n not in nums:
            print(f"check_audit_pass8.py: SETUP ERROR (proof {n} not found in {PROOF_DIR})")
            return 2
    note = mode_note(mode, nums)
    saved_no_browser = os.environ.get("SMALLCAP_STATIC_NO_BROWSER")
    if mode == "static":
        # Fail closed if a static proof tries to launch the browser runner.
        os.environ["SMALLCAP_STATIC_NO_BROWSER"] = "1"
        if not args.red:
            for n in nums:
                mod = load_proof(n)
                if hasattr(mod, "browser"):
                    why = "browser sub-proof needs Chromium/Node" if hasattr(mod, "static") else "browser-only proof"
                    print(f"  [{n}] SKIPPED in static mode: {why}; run --mode browser for the browser proof")
    try:
        if args.red:
            n = args.red
            try:
                records = records_for(n, mode)
            except Exception as e:  # noqa: BLE001
                print(f"  [{n}] harness error: {e}")
                print(f"check_audit_pass8.py: RED PROOF {n} FAILED (harness error; mode={mode})")
                return 2
            p6.show_proof(n, records)
            if records and all(r["ok"] for r in records):
                code = records[0]["code"]
                print(f"check_audit_pass8.py: RED PROOF {n} OK (target check failed with exit {code} and the expected failure class; mode={mode}, {note})")
                return code if code != 0 else 1
            print(f"check_audit_pass8.py: RED PROOF {n} FAILED (broken setup rejected: target did not fail with exit 1 and the expected failure class; mode={mode})")
            return 2
        if mode == "browser":
            # Make sure the browser-free checks run first, before any browser launch.
            order = [n for n in nums if not hasattr(load_proof(n), "browser")] + [n for n in nums if hasattr(load_proof(n), "browser")]
        else:
            order = nums
        all_ok = True
        for n in order:
            try:
                records = records_for(n, mode)
            except Exception as e:  # noqa: BLE001
                print(f"  [{n}] harness error: {e}")
                all_ok = False
                continue
            p6.show_proof(n, records)
            if not records or not all(r["ok"] for r in records):
                all_ok = False
        if not all_ok:
            print("check_audit_pass8.py: FAIL (one or more injected defects were not caught, or a proof had a broken setup)")
            return 1
        print(f"check_audit_pass8.py: PASS ({len(nums)} red proofs caught; all injected defects made their target checks fail with exit 1 and the expected failure class; mode={mode}, {note}; required static mode is run separately with --mode static)")
        return 0
    finally:
        if saved_no_browser is None:
            os.environ.pop("SMALLCAP_STATIC_NO_BROWSER", None)
        else:
            os.environ["SMALLCAP_STATIC_NO_BROWSER"] = saved_no_browser
        p6.cleanup_tmp()


if __name__ == "__main__":
    sys.exit(main())
