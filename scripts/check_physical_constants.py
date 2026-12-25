#!/usr/bin/env python3
"""Check that physical method constants have one declared source.

The fetch script defines CLOUD_COVER_THRESHOLD_PCT and NOMINAL_REVISIT_DAYS,
filters scenes with the cloud constant, and writes both values into
data/physical_checks.json under \"constants\". app.js renders both values from
D.checks.constants for the page text. This check fails when the fetch script and
data/physical_checks.json disagree, when app.js does not read the stored
constants, or when the old hard-coded phrases appear again.

Run: python3 scripts/check_physical_constants.py
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS))
import fetch_physical_checks as fpc  # noqa: E402


def main():
    failures = []
    expected = {
        "cloud_cover_threshold_pct": fpc.CLOUD_COVER_THRESHOLD_PCT,
        "nominal_revisit_days": fpc.NOMINAL_REVISIT_DAYS,
    }
    try:
        checks = json.loads((ROOT / "data" / "physical_checks.json").read_text(encoding="utf-8"))
    except Exception as e:  # noqa: BLE001
        print(f"check_physical_constants.py: FAIL (cannot read data/physical_checks.json: {e})")
        return 1
    actual = checks.get("constants")
    if actual != expected:
        failures.append(f"data/physical_checks.json constants expected={expected} actual={actual}")
    fetch_src = (ROOT / "scripts" / "fetch_physical_checks.py").read_text(encoding="utf-8")
    if re.search(r"<\s*30\b", fetch_src):
        failures.append("fetch_physical_checks.py still compares cloud_cover with a literal 30 instead of CLOUD_COVER_THRESHOLD_PCT")
    if "CLOUD_COVER_THRESHOLD_PCT" not in fetch_src:
        failures.append("fetch_physical_checks.py does not use CLOUD_COVER_THRESHOLD_PCT")
    app_src = (ROOT / "app.js").read_text(encoding="utf-8")
    if "D.checks.constants.cloud_cover_threshold_pct" not in app_src:
        failures.append("app.js page text does not read D.checks.constants.cloud_cover_threshold_pct")
    if "D.checks.constants.nominal_revisit_days" not in app_src:
        failures.append("app.js page text does not read D.checks.constants.nominal_revisit_days")
    if re.search(r"cloud\s+cover\s+under\s+\d+\s*%", app_src, re.I):
        failures.append("app.js has a hard-coded cloud cover percentage in page text")
    if re.search(r"about\s+\d+\s+days", app_src, re.I):
        failures.append("app.js has a hard-coded nominal revisit day count in page text")
    if failures:
        for f in failures:
            print(f"check_physical_constants.py: FAIL {f}")
        print(f"check_physical_constants.py: FAIL ({len(failures)} problem(s))")
        return 1
    print(
        f"check_physical_constants.py: PASS (cloud_cover_threshold_pct={expected['cloud_cover_threshold_pct']}, "
        f"nominal_revisit_days={expected['nominal_revisit_days']}; fetch script, data/physical_checks.json and app.js agree)"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
