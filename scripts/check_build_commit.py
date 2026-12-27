#!/usr/bin/env python3
"""Check that the footer build commit matches the commit that built the served files.

The site footer prints the short commit recorded in data/provenance_build.json.
That commit must equal the latest commit that changed any served source file
(index.html, styles.css, app.js, data/site.json, data/companies.json,
data/evidence.json, data/assets.geo.json, data/physical_checks.json or
data/ipo_pipeline.json). The generated provenance files and build metadata are
build outputs, not build inputs, so the commit that records them does not move
the build commit.

Checks:
  * data/provenance_build.json exists, parses, and carries a short hex commit;
  * the commit equals git log -1 --format=%h -- <served source files>;
  * no served source file has uncommitted changes (otherwise the printed
    commit would not describe the bytes being served);
  * app.js renders D.provenanceBuild.commit inside the footer element #foot-build.

By default the script plants a wrong footer commit in data/provenance_build.json,
requires checker exit 1 with the expected FAIL line, restores the file
byte-for-byte and prints the matching sha256.

Run: python3 scripts/check_build_commit.py [--check-only]
Exit 0 = footer commit matches the build commit. Exit 1 = mismatch or problem.
"""
import argparse
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BUILD_META_REL = "data/provenance_build.json"
BUILD_META_PATH = ROOT / BUILD_META_REL
INPUT_FILES = [
    "index.html",
    "styles.css",
    "app.js",
    "data/site.json",
    "data/companies.json",
    "data/evidence.json",
    "data/assets.geo.json",
    "data/physical_checks.json",
    "data/ipo_pipeline.json",
]
SHORT_COMMIT_RE = re.compile(r"^[0-9a-f]{7,12}$")


def git(args):
    p = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True)
    if p.returncode != 0:
        raise RuntimeError((p.stderr or p.stdout or "git failed").strip()[:300])
    return p.stdout


def expected_build_commit():
    """Return the short commit that last changed any served source file."""
    out = git(["log", "-1", "--format=%h", "--", *INPUT_FILES]).strip()
    if not out:
        raise RuntimeError("no git commit touches the served source files")
    return out.splitlines()[0].strip()


def dirty_inputs():
    """Return served source files with uncommitted changes."""
    out = git(["status", "--porcelain", "--", *INPUT_FILES])
    return [ln for ln in out.splitlines() if ln.strip()]


def validate(check_dirty=True):
    failures = []
    passes = []
    try:
        expected = expected_build_commit()
    except Exception as e:  # noqa: BLE001
        return [], [f"FAIL: {BUILD_META_REL}: cannot read git history for the served files: {e}"], ""
    try:
        meta = json.loads(BUILD_META_PATH.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return [], [f"FAIL: {BUILD_META_REL}: file missing (expected footer build commit {expected!r})"], expected
    except Exception as e:  # noqa: BLE001
        return [], [f"FAIL: {BUILD_META_REL}: cannot parse JSON: {e}"], expected
    if not isinstance(meta, dict):
        return [], [f"FAIL: {BUILD_META_REL}: expected a JSON object"], expected
    commit = meta.get("commit")
    if not isinstance(commit, str) or not commit.strip():
        failures.append(f"FAIL: {BUILD_META_REL}: footer build commit missing (expected {expected!r})")
    else:
        commit = commit.strip()
        if not SHORT_COMMIT_RE.fullmatch(commit):
            failures.append(f"FAIL: {BUILD_META_REL}: footer build commit {commit!r} is not a short hex commit")
        elif commit != expected:
            failures.append(
                f"FAIL: footer build commit {commit!r} differs from the commit {expected!r} that built the served files "
                f"(latest commit touching app.js, index.html, styles.css or the six data files)"
            )
    built_at = meta.get("built_at")
    if not isinstance(built_at, str) or not built_at.strip():
        failures.append(f"FAIL: {BUILD_META_REL}: built_at missing (the build record needs a UTC timestamp)")
    app = (ROOT / "app.js").read_text(encoding="utf-8")
    if 'id="foot-build"' not in app or 'provenanceBuild' not in app or '$("#foot-build").textContent' not in app:
        failures.append(
            'FAIL: app.js: footer does not render D.provenanceBuild.commit inside #foot-build '
            '(the printed commit must come from data/provenance_build.json)'
        )
    if check_dirty:
        dirty = dirty_inputs()
        if dirty:
            failures.append(
                "FAIL: served source files have uncommitted changes: "
                + ", ".join(ln.split()[-1] for ln in dirty)
                + " (commit the served files before relying on the footer build commit)"
            )
    if not failures:
        passes.append(
            f"PASS build commit: footer commit {commit} equals the latest commit touching the served files "
            f"({len(INPUT_FILES)} files checked); built_at {built_at}"
        )
    return passes, failures, expected


def run_check_only():
    return subprocess.run(
        [sys.executable, str(Path(__file__).resolve()), "--check-only"],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check-only", action="store_true", help="run the check without the mutation proof")
    args = ap.parse_args()

    passes, failures, _expected = validate()
    if failures:
        for line in failures:
            print(line)
        print(f"check_build_commit.py: FAIL ({len(failures)} problem(s) in {BUILD_META_REL})")
        return 1
    for line in passes:
        print(line)

    proof_note = ""
    if not args.check_only:
        original = BUILD_META_PATH.read_bytes()
        before = hashlib.sha256(original).hexdigest()
        doc = json.loads(original.decode("utf-8"))
        doc["commit"] = "0000000"
        mutated = (json.dumps(doc, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
        if mutated == original:
            print(f"FAIL: {BUILD_META_REL}: mutation proof did not change bytes")
            print("check_build_commit.py: FAIL (mutation proof did not hold)")
            return 1
        proc = None
        try:
            BUILD_META_PATH.write_bytes(mutated)
            proc = run_check_only()
        finally:
            BUILD_META_PATH.write_bytes(original)
        after = hashlib.sha256(BUILD_META_PATH.read_bytes()).hexdigest()
        if before != after:
            print(f"FAIL: {BUILD_META_REL}: restore is not byte-equal: {before} != {after}")
            print("check_build_commit.py: FAIL (mutation proof did not hold)")
            return 1
        output = (proc.stdout or "") + (proc.stderr or "")
        lines = [ln for ln in output.splitlines() if ln.startswith("FAIL: ")]
        want = "footer build commit '0000000' differs from the commit"
        hits = [ln for ln in lines if want in ln]
        if proc.returncode != 1 or not hits:
            print(
                f"FAIL: {BUILD_META_REL}: mutation proof expected checker exit 1 and a footer commit mismatch line, "
                f"actual exit {proc.returncode}, FAIL lines {lines[:4]}"
            )
            print("check_build_commit.py: FAIL (mutation proof did not hold)")
            return 1
        print(f"PROOF wrong footer build commit: checker exit {proc.returncode}; red line: {hits[0]}")
        print(f"PROOF wrong footer build commit: restored {BUILD_META_REL} byte-equal sha256={after}")
        proof_note = ", 1 mutation proof with byte-equal restore"

    print(
        f"check_build_commit.py: PASS ({_expected} matches the footer build commit in {BUILD_META_REL}; "
        f"{len(INPUT_FILES)} served source files checked{proof_note})"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
