#!/usr/bin/env python3
"""Build data/provenance.json from the rendered site.

Steps:
  1. Compute the committed sha256 and fetched date for each of the five data files.
     Fetched dates stay separate from the build time written to data/provenance_build.json.
  2. Compute the declared derived values (counts and rank scores) from the committed data.
  3. Pass a bootstrap {schema, files, derived, figures:{}} to the browser runner through
     LIVE_PROVENANCE_BOOTSTRAP in a temporary directory outside the repo, so the runtime
     can attach stamps while the runner renders all 11 views. data/provenance.json is not
     written or touched during this step.
  4. Run scripts/live_figures_runner.js in headless Chromium and read the
     provenance attributes collected from every rendered figure.
  5. Build the figure records in memory. Fail closed, with no write, when there are zero
     records, when any rendered figure token has no record, or when validation finds a
     problem. Do not write a partial file.
  6. Write data/provenance.json exactly once, at the end, only after the records are loaded
     and validation passes; then write data/provenance_build.json. A failed build leaves
     data/provenance.json byte-identical to the committed file.

The build time is written to data/provenance_build.json, a separate file the page
reads, so a no-op rebuild produces no diff in data/provenance.json.

Run:  python3 scripts/build_provenance.py
"""
import hashlib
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


def restore_bytes(path, data):
    if data is None:
        if path.exists():
            path.unlink()
        return
    tmp = path.with_name(path.name + ".restore.tmp")
    tmp.write_bytes(data)
    os.replace(tmp, path)


def write_outputs(prov, built_at):
    """Write provenance.json once, then build meta; restore both if the second write fails."""
    prov_path = ROOT / "data" / "provenance.json"
    meta_path = ROOT / "data" / "provenance_build.json"
    old_prov = prov_path.read_bytes() if prov_path.is_file() else None
    old_meta = meta_path.read_bytes() if meta_path.is_file() else None
    write_prov(prov)
    try:
        write_build_meta(built_at)
    except Exception:
        restore_bytes(prov_path, old_prov)
        restore_bytes(meta_path, old_meta)
        raise


def write_dom_snapshot(runner_data):
    """Keep tests/fixtures/dom_snapshot.json in step with the render and data dates."""
    path = ROOT / "tests" / "fixtures" / "dom_snapshot.json"
    keys = ["name", "view", "viewName", "filters", "shown", "rowCount", "visibleRowIds", "hasStamp", "field", "provId", "modalText"]
    fixture = {
        "note": "Saved DOM snapshot fixture for browser-free static provenance checks. Captured from the app.js render in the browser runner; regenerate after an intentional app.js or data change.",
        "app_sha256": hashlib.sha256((ROOT / "app.js").read_bytes()).hexdigest(),
        "stringBindings": runner_data.get("stringBindings", []),
        "filteredStates": [{k: st.get(k) for k in keys} for st in runner_data.get("filteredStates", [])],
        "contractCards": runner_data.get("contractCards", []),
    }
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(fixture, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    os.replace(tmp, path)


def main():
    os.chdir(ROOT)
    try:
        files = cp.file_meta()
        docs = {rel: cp.load_data(rel) for rel in cp.ALLOWED_FILES}
        derived = pder.build_derived(docs)
        built_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        bootstrap = {"schema": cp.SCHEMA, "files": files, "derived": derived, "figures": {}}
        runner_data = cp.run_runner(bootstrap=bootstrap)
    except Exception as e:  # noqa: BLE001
        print(f"build_provenance.py: FAIL ({e})")
        return 1
    token_results = runner_data.get("tokenResults", [])
    figure_tokens = [t for t in token_results if t.get("figure")]
    records = {}
    missing_records = []
    for t in figure_tokens:
        file = t.get("provFile") or ""
        field = t.get("provField") or ""
        sha = t.get("provSha") or ""
        fetched = t.get("provFetched") or ""
        prov_id = t.get("provId") or ""
        missing = [k for k, v in [("data-prov", prov_id), ("data-file", file), ("data-field", field), ("data-sha256", sha), ("data-fetched", fetched)] if not v]
        if missing:
            missing_records.append(
                f'view="{cp.q(t.get("view"))}" label="{cp.q(t.get("label"))}" token="{cp.q(t.get("token"))}" '
                f'expected="a provenance stamp (file, sha256, field, fetched date, id)" actual="missing {", ".join(missing)}"'
            )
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
    if not records:
        print(
            'build_provenance.py: FAIL [empty figures] expected="at least one figure record" '
            f'actual="{len(figure_tokens)} rendered figure token(s), 0 records" - data/provenance.json not written; file unchanged'
        )
        return 1
    unrecorded = [t for t in figure_tokens if not (t.get("provId") or "") or (t.get("provId") or "") not in records]
    if unrecorded or missing_records:
        lines = missing_records or [
            f'view="{cp.q(t.get("view"))}" label="{cp.q(t.get("label"))}" token="{cp.q(t.get("token"))}" '
            f'expected="a matching record in memory" actual="id not recorded"'
            for t in unrecorded
        ]
        for line in lines[:20]:
            print(f"build_provenance.py: FAIL [missing record] {line}")
        if len(lines) > 20:
            print(f"build_provenance.py: FAIL ... and {len(lines) - 20} more")
        print(
            f"build_provenance.py: FAIL ({len(lines)} rendered token(s) have no figure record; "
            "data/provenance.json not written; file unchanged)"
        )
        return 1
    final = {"schema": cp.SCHEMA, "files": files, "derived": derived, "figures": dict(sorted(records.items()))}
    failures, counts = cp.validate(final, runner_data)
    if failures:
        order = [
            "missing figures", "empty figures", "precision declaration",
            "missing stamp", "wrong hash", "missing field", "container field", "not scalar",
            "string binding", "value mismatch", "derived spec", "derived formula",
            "derived mismatch", "bad derived", "wrong id", "missing provenance record",
            "stamp mismatch", "filtered ledger",
        ]
        rows = [(c, line) for c in order for fcls, line in failures if fcls == c]
        rows += [(fcls, line) for fcls, line in failures if fcls not in order]
        for fcls, line in rows[:20]:
            print(f"build_provenance.py: FAIL [{fcls}] {line}")
        if len(rows) > 20:
            print(f"build_provenance.py: FAIL ... and {len(rows) - 20} more")
        print(
            f"build_provenance.py: FAIL ({len(rows)} figure or derived value problem(s); "
            "data/provenance.json not written; file unchanged)"
        )
        return 1
    try:
        write_outputs(final, built_at)
        write_dom_snapshot(runner_data)
    except Exception as e:  # noqa: BLE001
        print(f"build_provenance.py: FAIL (cannot write provenance outputs: {e}; data/provenance.json unchanged)")
        return 1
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
