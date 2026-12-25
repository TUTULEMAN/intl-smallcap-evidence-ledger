#!/usr/bin/env python3
"""Build data/provenance.json from the rendered demo.

Steps:
  1. Compute the committed sha256 and fetched date for each of the five data files.
     Fetched dates stay separate from built_at.
  2. Write a bootstrap data/provenance.json with files metadata so the browser
     runtime can attach stamps while the runner renders all 11 views.
  3. Run scripts/live_figures_runner.js in headless Chromium and read the
     provenance attributes collected from every rendered figure.
  4. Verify every figure has a stamp, allowed file, matching sha256, existing
     field path, correct content-derived id and matching fetched date.
  5. Write the final data/provenance.json with the figures records.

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


def write_prov(prov):
    path = ROOT / "data" / "provenance.json"
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(prov, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    os.replace(tmp, path)


def main():
    os.chdir(ROOT)
    try:
        files = cp.file_meta()
    except Exception as e:  # noqa: BLE001
        print(f"build_provenance.py: FAIL ({e})")
        return 1
    built_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    base = {"schema": cp.SCHEMA, "built_at": built_at, "files": files, "figures": {}}
    write_prov(base)
    try:
        runner_data = cp.run_runner()
    except Exception as e:  # noqa: BLE001
        print(f"build_provenance.py: FAIL ({e})")
        return 1
    try:
        docs = {rel: cp.load_data(rel) for rel in cp.ALLOWED_FILES}
    except Exception as e:  # noqa: BLE001
        print(f"build_provenance.py: FAIL (cannot parse source data: {e})")
        return 1
    token_results = runner_data.get("tokenResults", [])
    figure_tokens = [t for t in token_results if t.get("figure")]
    view_names = {
        "changed": "What changed", "dec-Enter": "Decision view: Enter", "dec-Hold": "Decision view: Hold",
        "dec-Add": "Decision view: Add", "dec-Trim": "Decision view: Trim", "dec-Exit": "Decision view: Exit",
        "ledger": "Evidence Ledger", "contracts": "Thesis contracts", "monday": "Monday pack",
        "exceptions": "Daily exceptions", "physical": "Physical Reality",
    }
    records = {}
    failures = []
    for t in figure_tokens:
        view = view_names.get(t.get("view"), t.get("view") or "")
        where = f'view="{view}" label="{t.get("label")}" token="{t.get("token")}"'
        file = t.get("provFile") or ""
        field = t.get("provField") or ""
        sha = t.get("provSha") or ""
        fetched = t.get("provFetched") or ""
        prov_id = t.get("provId") or ""
        if not (file and field and sha and fetched and prov_id):
            failures.append(f"[missing stamp] {where} (runtime attached no complete provenance stamp)")
            continue
        if file not in cp.ALLOWED_FILES or file not in docs:
            failures.append(f'[missing file] {where} file="{file}" is not one of the five source data files')
            continue
        if sha != files[file]["sha256"]:
            failures.append(f'[wrong hash] {where} file="{file}" stamp sha256="{sha}" expected="{files[file]["sha256"]}"')
            continue
        if fetched != files[file]["fetched"]:
            failures.append(f'[wrong fetched date] {where} file="{file}" fetched="{fetched}" expected="{files[file]["fetched"]}"')
            continue
        if cp.resolve_path(docs[file], field) is cp.MISSING:
            failures.append(f'[missing field] {where} file="{file}" field="{field}" is not present')
            continue
        expected_id = cp.figure_id(file, field, str(t.get("token") or ""))
        if prov_id != expected_id:
            failures.append(f'[wrong id] {where} file="{file}" field="{field}" id="{prov_id}" expected="{expected_id}"')
            continue
        records.setdefault(
            prov_id,
            {
                "id": prov_id,
                "value": str(t.get("token") or ""),
                "file": file,
                "field": field,
                "sha256": files[file]["sha256"],
                "fetched": files[file]["fetched"],
            },
        )
    final = {"schema": cp.SCHEMA, "built_at": built_at, "files": files, "figures": dict(sorted(records.items()))}
    write_prov(final)
    if failures:
        for line in failures[:20]:
            print(f"build_provenance.py: FAIL {line}")
        if len(failures) > 20:
            print(f"build_provenance.py: FAIL ... and {len(failures) - 20} more")
        print(f"build_provenance.py: FAIL ({len(failures)} figure(s) missing or inconsistent provenance; data/provenance.json written for inspection)")
        return 1
    print(
        f"build_provenance.py: PASS (wrote data/provenance.json; {len(figure_tokens)} rendered figures -> "
        f"{len(records)} content-derived ids; {len(files)} files sha256-matched; built_at={built_at})"
    )
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as e:  # noqa: BLE001
        print(f"build_provenance.py: FAIL ({e})")
        sys.exit(1)
