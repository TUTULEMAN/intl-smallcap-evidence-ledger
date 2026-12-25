#!/usr/bin/env python3
"""Build data/provenance.json from the rendered site.

Steps:
  1. Compute the committed sha256 and fetched date for each of the five data files.
     Fetched dates stay separate from the build time written to data/provenance_build.json.
  2. Compute the declared derived values (counts and rank scores) from the committed data.
  3. Write a bootstrap data/provenance.json with files and derived metadata so the
     browser runtime can attach stamps while the runner renders all 11 views.
  4. Run scripts/live_figures_runner.js in headless Chromium and read the
     provenance attributes collected from every rendered figure.
  5. Validate every figure with check_provenance.validate (scalar or declared derived
     field, matching sha256, value bound to token, correct id, matching fetched date)
     and write the final data/provenance.json with the figures records.

The build time is written to data/provenance_build.json, a separate file the page
reads, so a no-op rebuild produces no diff in data/provenance.json.

Run:  python3 scripts/build_provenance.py
"""
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS_DIR))
import check_provenance as cp  # noqa: E402
import provenance_derived as pder  # noqa: E402


def write_prov(prov):
    path = ROOT / "data" / "provenance.json"
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(prov, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    os.replace(tmp, path)


def write_build_meta(built_at):
    path = ROOT / "data" / "provenance_build.json"
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps({"built_at": built_at}, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    os.replace(tmp, path)


def main():
    os.chdir(ROOT)
    try:
        files = cp.file_meta()
        docs = {rel: cp.load_data(rel) for rel in cp.ALLOWED_FILES}
        derived = pder.build_derived(docs)
    except Exception as e:  # noqa: BLE001
        print(f"build_provenance.py: FAIL ({e})")
        return 1
    built_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    base = {"schema": cp.SCHEMA, "files": files, "derived": derived, "figures": {}}
    write_prov(base)
    try:
        runner_data = cp.run_runner()
    except Exception as e:  # noqa: BLE001
        print(f"build_provenance.py: FAIL ({e})")
        return 1
    token_results = runner_data.get("tokenResults", [])
    figure_tokens = [t for t in token_results if t.get("figure")]
    records = {}
    for t in figure_tokens:
        file = t.get("provFile") or ""
        field = t.get("provField") or ""
        sha = t.get("provSha") or ""
        fetched = t.get("provFetched") or ""
        prov_id = t.get("provId") or ""
        if not (file and field and sha and fetched and prov_id):
            continue
        records.setdefault(
            prov_id,
            {
                "id": prov_id,
                "value": str(t.get("token") or ""),
                "file": file,
                "field": field,
                "sha256": sha,
                "fetched": fetched,
            },
        )
    final = {"schema": cp.SCHEMA, "files": files, "derived": derived, "figures": dict(sorted(records.items()))}
    write_prov(final)
    failures, counts = cp.validate(final, runner_data)
    if failures:
        order = [
            "missing stamp", "wrong hash", "missing field", "container field", "not scalar",
            "value mismatch", "derived mismatch", "bad derived", "wrong id",
            "missing provenance record", "stamp mismatch",
        ]
        rows = [(c, line) for c in order for fcls, line in failures if fcls == c]
        rows += [(fcls, line) for fcls, line in failures if fcls not in order]
        for fcls, line in rows[:20]:
            print(f"build_provenance.py: FAIL [{fcls}] {line}")
        if len(rows) > 20:
            print(f"build_provenance.py: FAIL ... and {len(rows) - 20} more")
        print(f"build_provenance.py: FAIL ({len(rows)} figure or derived value problem(s); data/provenance.json written for inspection)")
        return 1
    write_build_meta(built_at)
    print(
        f"build_provenance.py: PASS (wrote data/provenance.json; {counts['figures']} rendered figures -> "
        f"{counts['records']} content-derived ids; {counts['derived']} declared derived values; "
        f"{len(files)} files sha256-matched; build time written to data/provenance_build.json={built_at})"
    )
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as e:  # noqa: BLE001
        print(f"build_provenance.py: FAIL ({e})")
        sys.exit(1)
