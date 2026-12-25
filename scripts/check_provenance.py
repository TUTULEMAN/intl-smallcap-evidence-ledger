#!/usr/bin/env python3
"""Verify provenance stamps for every rendered figure in Smallcap Codex.

The browser runner (scripts/live_figures_runner.js) renders all 11 views,
collects every visible numeric token, and reports the provenance stamp
attributes attached to each figure (view, label, token, data-prov, data-file,
data-sha256, data-field, data-fetched).

This check fails when:
  * a rendered figure has no provenance stamp,
  * a stamped file path is not one of the five allowed data files or does not exist,
  * a stamp or provenance record sha256 does not match the committed data file,
  * a stamped field path is not present in its source data file and is not a
    declared derived value in data/provenance.json,
  * a stamp points at a container (an array or object) instead of a scalar
    field or a declared derived value,
  * a stored value and the rendered token disagree beyond an explicit rounding
    rule (latitude and longitude rounded to 4 decimals; cloud_cover rounded to
    1 decimal with an optional % sign; rank scores declared rounded to 2 decimals),
  * a declared derived value does not match the committed data recomputed from
    its formula spec,
  * a figure id does not equal the content-derived id
    (FNV-1a 64 over file + newline + field + newline + rendered token),
  * a stamp's fetched date differs from the fetched date recorded in
    data/provenance.json, which is kept separate from the build time in
    data/provenance_build.json,
  * data/provenance.json has no figures object, or figures is empty,
  * data/provenance.json does not contain the matching record for a rendered figure.

Run:  python3 scripts/check_provenance.py
Requires Node with Playwright and acorn (the same dependencies as
scripts/check_live_figures.py).
"""
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS_DIR))
import check_live_figures as clf  # noqa: E402
import provenance_derived as pder  # noqa: E402

SCHEMA = "smallcap-codex-provenance-v2"
ALLOWED_FILES = [
    "data/evidence.json",
    "data/companies.json",
    "data/assets.geo.json",
    "data/physical_checks.json",
    "data/site.json",
]
MISSING = object()
BUILD_FILE = "data/provenance_build.json"
TOKEN_RE = re.compile(r"(?:\d{4}-\d{2}-\d{2}(?:T\d{2}:\d{2}:\d{2}Z)?)|(?:\+?\d[\d,]*(?:\.\d+)?%?)")


def sha256_file(rel):
    return hashlib.sha256((ROOT / rel).read_bytes()).hexdigest()


def load_data(rel):
    return json.loads((ROOT / rel).read_text(encoding="utf-8"))


def fetched_dates():
    """Return the fetched date for each allowed data file.

    Static research files use the research date stated in data/evidence.json.
    physical_checks.json uses its as_of timestamp and site.json uses its as_of date.
    These stay separate from the build time in data/provenance_build.json.
    """
    evidence = load_data("data/evidence.json")
    m = re.search(r"during research on (\d{4}-\d{2}-\d{2})", evidence.get("note", ""))
    if not m:
        raise ValueError("data/evidence.json note has no research date (expected 'during research on YYYY-MM-DD')")
    research = m.group(1)
    checks = load_data("data/physical_checks.json")
    site = load_data("data/site.json")
    checks_as_of = checks.get("as_of")
    site_as_of = site.get("as_of")
    if not isinstance(checks_as_of, str) or not checks_as_of:
        raise ValueError("data/physical_checks.json has no as_of timestamp")
    if not isinstance(site_as_of, str) or not site_as_of:
        raise ValueError("data/site.json has no as_of date")
    return {
        "data/evidence.json": research,
        "data/companies.json": research,
        "data/assets.geo.json": research,
        "data/physical_checks.json": checks_as_of,
        "data/site.json": site_as_of,
    }


def file_meta():
    fetched = fetched_dates()
    out = {}
    for rel in ALLOWED_FILES:
        p = ROOT / rel
        if not p.is_file():
            raise FileNotFoundError(f"source data file not found: {rel}")
        out[rel] = {"sha256": sha256_file(rel), "fetched": fetched[rel]}
    return out


def read_build_meta():
    """Build time lives outside data/provenance.json so a no-op rebuild has no diff."""
    p = ROOT / BUILD_FILE
    if not p.is_file():
        return None
    try:
        meta = json.loads(p.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {"built_at": "", "error": "cannot parse data/provenance_build.json"}
    return meta if isinstance(meta, dict) else {"built_at": "", "error": "data/provenance_build.json is not an object"}


def fnv1a64(text):
    h = 0xCBF29CE484222325
    for b in text.encode("utf-8"):
        h ^= b
        h = (h * 0x100000001B3) & 0xFFFFFFFFFFFFFFFF
    return f"{h:016x}"


def figure_id(file, field, value):
    return "fig-" + fnv1a64(f"{file}\n{field}\n{value}")


def resolve_path(doc, path):
    """Resolve a field path such as rows[3].date, companies[0].market_cap.value,
    assets[2].location, assets.<asset-id>.stac.scenes_in_window, rows."""
    if not isinstance(path, str) or not path:
        return MISSING
    cur = doc
    for seg in path.split("."):
        m = re.match(r"^([^\[\]]+)((?:\[\d+\])*)$", seg)
        if not m:
            return MISSING
        name = m.group(1)
        if not isinstance(cur, dict) or name not in cur:
            return MISSING
        cur = cur[name]
        for idx_s in re.findall(r"\[(\d+)\]", m.group(2)):
            idx = int(idx_s)
            if not isinstance(cur, list) or idx < 0 or idx >= len(cur):
                return MISSING
            cur = cur[idx]
    return cur


def describe_value(value):
    if isinstance(value, list):
        return f"array with {len(value)} item(s) (a container, not the shown number)"
    if isinstance(value, dict):
        return f"object with {len(value)} key(s) (a container, not the shown number)"
    if value is None:
        return "null (not a scalar number or string)"
    if isinstance(value, bool):
        return f"boolean {value} (not a scalar number or string)"
    return type(value).__name__


def check_scalar_value(field, value, token):
    """Return (ok, expected_display, reason) for a scalar field and rendered token."""
    token = str(token)
    if isinstance(value, str):
        if token == value:
            return True, value, ""
        if (field.endswith(".datetime") and re.fullmatch(r"\d{4}-\d{2}-\d{2}", token)
                and value[:10] == token):
            return True, value[:10], ""
        found = TOKEN_RE.findall(value)
        if token in found:
            return True, value, ""
        expected = value if len(found) <= 1 else " / ".join(dict.fromkeys(found[:8]))
        return False, expected, "rendered token is not a token of the stored string value"
    if isinstance(value, bool) or value is None:
        return False, describe_value(value), "field is not a scalar number or string"
    if isinstance(value, (int, float)):
        if field.endswith(".lat") or field.endswith(".lon"):
            expected = f"{float(value):.4f}"
            if re.fullmatch(r"-?\d+\.\d{4}", token) is not None and token == expected:
                return True, expected, ""
            return False, expected, "latitude and longitude must show the stored number rounded to exactly 4 decimals"
        if field.endswith(".cloud_cover"):
            expected = f"{float(value):.1f}"
            norm = token[:-1] if token.endswith("%") else token
            if (token in (expected, expected + "%")
                    and re.fullmatch(r"-?\d+\.\d", norm) is not None
                    and norm == expected):
                return True, expected, ""
            return False, expected, "cloud cover must show the stored number rounded to exactly 1 decimal, with an optional % sign"
        expected = str(value)
        if token == expected:
            return True, expected, ""
        return False, expected, "rendered token disagrees with the stored number"
    return False, describe_value(value), "field is not a scalar number or string"


def check_derived_value(entry, token):
    """Return (ok, expected_display, reason) for a declared derived value and token."""
    token = str(token)
    expected = str(entry.get("value"))
    rounding = entry.get("rounding")
    formula = entry.get("formula") or ""
    if rounding == "2dp":
        ok = token == expected and re.fullmatch(r"-?\d+\.\d{2}", token) is not None
        reason = f"derived value must show the declared value {expected} rounded to 2 decimals; formula: {formula}"
        return ok, expected, "" if ok else reason
    ok = token == expected
    reason = f"derived value must equal the declared value {expected}; formula: {formula}"
    return ok, expected, "" if ok else reason


def validate_derived(prov, docs):
    """Validate declared derived values and return (derived_map, failures)."""
    failures = []
    derived = prov.get("derived")
    if not isinstance(derived, dict):
        failures.append(("schema", 'data/provenance.json has no derived object (counts and rank scores must be declared derived values)'))
        return {}, failures
    out = {}
    for key, entry in sorted(derived.items()):
        if not isinstance(entry, dict):
            failures.append(("bad derived", f'field="{q(key)}" expected="a derived value object" actual="not an object"'))
            continue
        file = entry.get("file")
        value = entry.get("value")
        formula = entry.get("formula")
        rounding = entry.get("rounding")
        spec = entry.get("spec")
        if file not in ALLOWED_FILES:
            failures.append(("bad derived", f'field="{q(key)}" expected="one of the five allowed data files" actual="{q(file)}"'))
            continue
        if not isinstance(formula, str) or not formula.strip():
            failures.append(("bad derived", f'field="{q(key)}" expected="a plain-word formula" actual="{q(formula)}"'))
            continue
        if rounding not in ("exact", "2dp"):
            failures.append(("bad derived", f'field="{q(key)}" expected="rounding exact or 2dp" actual="{q(rounding)}"'))
            continue
        try:
            raw = pder.compute(spec, docs)
            computed = pder.format_value(raw, rounding)
        except Exception as e:  # noqa: BLE001
            failures.append(("bad derived", f'field="{q(key)}" expected="a valid derived spec" actual="{q(e)}"'))
            continue
        if spec.get("file") != file:
            failures.append((
                "bad derived",
                f'field="{q(key)}" file="{q(file)}" expected="primary file matches derived spec file {q(spec.get("file"))}" actual="{q(file)}"',
            ))
            continue
        if str(value) != computed:
            failures.append((
                "derived mismatch",
                f'field="{q(key)}" expected="{q(computed)}" actual="{q(value)}" - declared derived value disagrees with the committed data',
            ))
        out[key] = entry
    return out, failures


def run_runner(bootstrap=None):
    if not clf.RUNNER_JS_PATH.is_file() or not clf.EXTRACT_JS_PATH.is_file():
        raise RuntimeError("missing runner files scripts/live_figures_runner.js or scripts/live_figures_extract.js")
    pw, acorn = clf.ensure_modules()
    if not pw or not acorn:
        raise RuntimeError("Node packages playwright and acorn are not available")
    env = clf.build_env(pw, acorn)
    env["LIVE_EXTRACT"] = str(clf.EXTRACT_JS_PATH)
    with tempfile.TemporaryDirectory(prefix="smallcap-codex-provenance-") as tmp:
        runner = Path(tmp) / "live_runner.js"
        runner.write_text(clf.RUNNER_JS_PATH.read_text(encoding="utf-8"), encoding="utf-8")
        if bootstrap is not None:
            boot = Path(tmp) / "provenance_bootstrap.json"
            boot.write_text(json.dumps(bootstrap, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
            env["LIVE_PROVENANCE_BOOTSTRAP"] = str(boot)
        try:
            r = subprocess.run(
                ["node", str(runner), str(clf.ROOT)],
                cwd=str(clf.ROOT),
                capture_output=True,
                text=True,
                env=env,
                timeout=240,
            )
        except FileNotFoundError as e:
            raise RuntimeError("node not found on PATH") from e
        except subprocess.TimeoutExpired as e:
            raise RuntimeError("headless Chromium check timed out after 240 seconds") from e
    if r.returncode != 0 or not r.stdout.strip():
        tail = (r.stderr or r.stdout or "").strip().splitlines()
        msg = tail[-1] if tail else "no output"
        raise RuntimeError(f"runner exit {r.returncode}: {msg[:400]}")
    try:
        data = json.loads(r.stdout)
    except json.JSONDecodeError as e:
        raise RuntimeError(f"cannot parse runner output: {e}") from e
    if not isinstance(data.get("tokenResults"), list):
        raise RuntimeError("runner output has no tokenResults")
    return data


def q(s, limit=180):
    s = str(s if s is not None else "").replace("\n", " ").replace("\r", " ").replace('"', "'")
    return s if len(s) <= limit else s[: limit - 3] + "..."


def field_problem(file, field, docs, derived):
    """Return (kind, detail, expected_display, actual) for a stamp field.

    kind is "ok", "missing", "container", "not scalar" or "derived undeclared file".
    """
    if field in derived:
        entry = derived[field]
        if entry.get("file") != file:
            return (
                "stamp mismatch",
                f'file="{q(file)}" field="{q(field)}" expected="primary file {q(entry.get("file"))} for this derived value" actual="{q(file)}"',
                entry.get("file"),
                file,
            )
        return "ok", "", None, None
    if file not in docs:
        return "missing", 'expected="one of the five existing data files" actual="path does not exist or is not allowed"', "an allowed data file", file
    value = resolve_path(docs[file], field)
    if value is MISSING:
        return (
            "missing field",
            f'expected="field present in {q(file)} or declared in data/provenance.json derived" actual="not found"',
            "field present or declared derived",
            "not found",
        )
    if isinstance(value, (list, dict)):
        return (
            "container field",
            f'expected="a scalar field or declared derived value" actual="{describe_value(value)}" - stamp points at a container, not the shown number',
            "a scalar field or declared derived value",
            describe_value(value),
        )
    if value is None or isinstance(value, bool):
        return (
            "not scalar",
            f'expected="a scalar number or string field" actual="{describe_value(value)}"',
            "a scalar number or string field",
            describe_value(value),
        )
    return "ok", "", None, None


def validate(prov, runner_data):
    """Return (failures, summary_counts). Each failure is (class, line)."""
    failures = []
    counts = {"figures": 0, "stamped": 0, "records": 0, "derived": 0}

    def fail(cls, msg):
        failures.append((cls, msg))

    if not isinstance(prov, dict):
        fail("schema", "data/provenance.json is not a JSON object")
        return failures, counts
    if prov.get("schema") != SCHEMA:
        fail("schema", f'data/provenance.json schema expected "{SCHEMA}", actual "{q(prov.get("schema"))}"')
    if "built_at" in prov:
        fail("schema", "data/provenance.json must not contain built_at; build time belongs in data/provenance_build.json")

    try:
        current = file_meta()
    except Exception as e:  # noqa: BLE001
        fail("file", f"cannot read committed source files: {e}")
        return failures, counts

    files = prov.get("files")
    if not isinstance(files, dict):
        fail("schema", "data/provenance.json has no files object")
        files = {}
    for rel in sorted(files):
        if rel not in ALLOWED_FILES:
            fail("file", f'data/provenance.json files has disallowed path "{q(rel)}"')
    for rel in ALLOWED_FILES:
        meta = files.get(rel, {}) if isinstance(files.get(rel), dict) else {}
        if rel not in files:
            fail("missing file", f'data/provenance.json files is missing "{rel}"')
            continue
        sha = meta.get("sha256")
        fetched = meta.get("fetched")
        if sha != current[rel]["sha256"]:
            fail(
                "wrong hash",
                f'file="{rel}" field="files.sha256" expected="{current[rel]["sha256"]}" actual="{q(sha)}" (provenance.json does not match committed file)',
            )
        if not fetched:
            fail("missing fetched date", f'file="{rel}" field="files.fetched" expected="a fetched date" actual="empty"')
        elif fetched != current[rel]["fetched"]:
            fail(
                "wrong fetched date",
                f'file="{rel}" field="files.fetched" expected="{current[rel]["fetched"]}" actual="{q(fetched)}"',
            )

    docs = {}
    for rel in ALLOWED_FILES:
        try:
            docs[rel] = load_data(rel)
        except Exception as e:  # noqa: BLE001
            fail("file", f'file="{rel}" cannot be parsed: {e}')

    derived, derived_failures = validate_derived(prov, docs)
    failures.extend(derived_failures)
    counts["derived"] = len(prov.get("derived") or {}) if isinstance(prov.get("derived"), dict) else 0

    figures = prov.get("figures", MISSING)
    if figures is MISSING:
        fail(
            "missing figures",
            'file="data/provenance.json" field="figures" expected="a non-empty object of figure records" actual="missing"',
        )
        figures = {}
    elif not isinstance(figures, dict):
        fail(
            "schema",
            f'file="data/provenance.json" field="figures" expected="a non-empty object of figure records" actual="{q(type(figures).__name__)}"',
        )
        figures = {}
    elif not figures:
        fail(
            "empty figures",
            'file="data/provenance.json" field="figures" expected="a non-empty object of figure records" actual="empty object (0 records)"',
        )
    counts["records"] = len(figures)
    for fid, rec in sorted(figures.items()):
        if not isinstance(rec, dict):
            fail("schema", f'figure="{q(fid)}" record is not an object')
            continue
        file = rec.get("file")
        field = rec.get("field")
        value = str(rec.get("value"))
        sha = rec.get("sha256")
        fetched = rec.get("fetched")
        if rec.get("id") != fid:
            fail("wrong id", f'figure="{q(fid)}" field="id" expected="{q(fid)}" actual="{q(rec.get("id"))}"')
        if file not in ALLOWED_FILES or not (ROOT / str(file)).is_file():
            fail("missing file", f'figure="{q(fid)}" file="{q(file)}" expected="one of the five existing data files"')
            continue
        if sha != current[file]["sha256"]:
            fail(
                "wrong hash",
                f'figure="{q(fid)}" file="{file}" field="sha256" expected="{current[file]["sha256"]}" actual="{q(sha)}"',
            )
        if fetched != current[file]["fetched"]:
            fail(
                "wrong fetched date",
                f'figure="{q(fid)}" file="{file}" field="fetched" expected="{current[file]["fetched"]}" actual="{q(fetched)}"',
            )
        kind, detail, _exp, _act = field_problem(file, str(field), docs, derived)
        if kind == "stamp mismatch":
            fail(kind, f'figure="{q(fid)}" {detail}')
        elif kind != "ok":
            fail(kind, f'figure="{q(fid)}" file="{file}" field="{q(field)}" value="{q(value)}" {detail}')
        elif field in derived:
            ok, exp, why = check_derived_value(derived[field], value)
            if not ok:
                fail(
                    "value mismatch",
                    f'figure="{q(fid)}" file="{file}" field="{q(field)}" value="{q(value)}" expected="{q(exp)}" actual="{q(value)}" - {why}',
                )
        else:
            ok, exp, why = check_scalar_value(str(field), resolve_path(docs[file], str(field)), value)
            if not ok:
                fail(
                    "value mismatch",
                    f'figure="{q(fid)}" file="{file}" field="{q(field)}" value="{q(value)}" expected="{q(exp)}" actual="{q(value)}" - {why}',
                )
        expected_id = figure_id(file, str(field), str(value))
        if fid != expected_id:
            fail(
                "wrong id",
                f'figure="{q(fid)}" file="{file}" field="{q(field)}" value="{q(value)}" expected="{expected_id}" actual="{q(fid)}"',
            )

    tokens = runner_data.get("tokenResults", [])
    figure_tokens = [t for t in tokens if t.get("figure")]
    counts["figures"] = len(figure_tokens)
    view_names = {
        "changed": "What changed", "dec-Enter": "Decision view: Enter", "dec-Hold": "Decision view: Hold",
        "dec-Add": "Decision view: Add", "dec-Trim": "Decision view: Trim", "dec-Exit": "Decision view: Exit",
        "ledger": "Evidence Ledger", "contracts": "Thesis contracts", "monday": "Monday pack",
        "exceptions": "Daily exceptions", "physical": "Physical Reality",
    }
    stamped = 0
    for t in figure_tokens:
        view = view_names.get(t.get("view"), t.get("view") or "")
        base = f'view="{q(view)}" label="{q(t.get("label"))}" token="{q(t.get("token"))}"'
        prov_id = t.get("provId") or ""
        prov_file = t.get("provFile") or ""
        prov_field = t.get("provField") or ""
        prov_sha = t.get("provSha") or ""
        prov_fetched = t.get("provFetched") or ""
        if not (prov_id and prov_file and prov_field and prov_sha and prov_fetched):
            missing = [k for k, v in [("data-prov", prov_id), ("data-file", prov_file), ("data-field", prov_field), ("data-sha256", prov_sha), ("data-fetched", prov_fetched)] if not v]
            fail(
                "missing stamp",
                f'{base} expected="a provenance stamp (file, sha256, field, fetched date, id)" actual="{("missing " + ", ".join(missing)) if missing else "no stamp"}"',
            )
            continue
        stamped += 1
        stamp_ok = True
        if prov_file not in ALLOWED_FILES or not (ROOT / prov_file).is_file():
            fail(
                "missing file",
                f'{base} file="{q(prov_file)}" expected="one of the five existing data files" actual="path does not exist or is not allowed"',
            )
            stamp_ok = False
        else:
            if prov_sha != current[prov_file]["sha256"]:
                fail(
                    "wrong hash",
                    f'{base} file="{prov_file}" field="stamp sha256" expected="{current[prov_file]["sha256"]}" actual="{q(prov_sha)}"',
                )
                stamp_ok = False
            if prov_fetched != current[prov_file]["fetched"]:
                fail(
                    "wrong fetched date",
                    f'{base} file="{prov_file}" field="stamp fetched" expected="{current[prov_file]["fetched"]}" actual="{q(prov_fetched)}"',
                )
                stamp_ok = False
            kind, detail, _exp, _act = field_problem(prov_file, prov_field, docs, derived)
            if kind == "stamp mismatch":
                fail(kind, f"{base} {detail}")
                stamp_ok = False
            elif kind != "ok":
                fail(kind, f'{base} file="{prov_file}" field="{q(prov_field)}" {detail}')
                stamp_ok = False
            elif prov_field in derived:
                ok, exp, why = check_derived_value(derived[prov_field], t.get("token"))
                if not ok:
                    fail(
                        "value mismatch",
                        f'{base} file="{prov_file}" field="{q(prov_field)}" expected="{q(exp)}" actual="{q(t.get("token"))}" - {why}',
                    )
                    stamp_ok = False
            else:
                ok, exp, why = check_scalar_value(prov_field, resolve_path(docs[prov_file], prov_field), t.get("token"))
                if not ok:
                    fail(
                        "value mismatch",
                        f'{base} file="{prov_file}" field="{q(prov_field)}" expected="{q(exp)}" actual="{q(t.get("token"))}" - {why}',
                    )
                    stamp_ok = False
        expected_id = figure_id(prov_file, prov_field, str(t.get("token") or ""))
        if prov_id != expected_id:
            fail(
                "wrong id",
                f'{base} file="{q(prov_file)}" field="{q(prov_field)}" expected="{expected_id}" actual="{q(prov_id)}"',
            )
            stamp_ok = False
        rec = figures.get(prov_id)
        if not isinstance(rec, dict):
            fail(
                "missing provenance record",
                f'{base} id="{q(prov_id)}" expected="a matching record in data/provenance.json figures" actual="not found"',
            )
            stamp_ok = False
        else:
            if rec.get("file") != prov_file or rec.get("field") != prov_field or str(rec.get("value")) != str(t.get("token")):
                fail(
                    "stamp mismatch",
                    f'{base} id="{q(prov_id)}" expected="record file={q(prov_file)} field={q(prov_field)} value={q(t.get("token"))}" actual="file={q(rec.get("file"))} field={q(rec.get("field"))} value={q(rec.get("value"))}"',
                )
                stamp_ok = False
            if rec.get("sha256") != current.get(prov_file, {}).get("sha256"):
                fail(
                    "wrong hash",
                    f'{base} id="{q(prov_id)}" field="record sha256" expected="{current.get(prov_file, {}).get("sha256")}" actual="{q(rec.get("sha256"))}"',
                )
                stamp_ok = False
            if rec.get("fetched") != current.get(prov_file, {}).get("fetched"):
                fail(
                    "wrong fetched date",
                    f'{base} id="{q(prov_id)}" field="record fetched" expected="{current.get(prov_file, {}).get("fetched")}" actual="{q(rec.get("fetched"))}"',
                )
                stamp_ok = False
        if not stamp_ok:
            pass
    counts["stamped"] = stamped
    return failures, counts


def print_failures(failures, counts):
    order = [
        "missing figures", "empty figures",
        "missing stamp", "wrong hash", "missing field", "container field", "not scalar",
        "value mismatch", "derived mismatch", "bad derived", "wrong id",
        "missing provenance record", "stamp mismatch",
    ]
    for cls in order:
        for fcls, line in failures:
            if fcls == cls:
                print(f"check_provenance.py: FAIL [{cls}] {line}")
    for fcls, line in failures:
        if fcls not in order:
            print(f"check_provenance.py: FAIL [{fcls}] {line}")
    print(
        f"check_provenance.py: FAIL ({counts['figures']} rendered figures checked, "
        f"{counts['stamped']} stamped, {len(failures)} failure(s))"
    )


def main():
    prov_path = ROOT / "data" / "provenance.json"
    if not prov_path.is_file():
        print("check_provenance.py: FAIL (data/provenance.json not found; run scripts/build_provenance.py)")
        return 1
    try:
        prov = json.loads(prov_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        print(f"check_provenance.py: FAIL (cannot parse data/provenance.json: {e})")
        return 1
    try:
        runner_data = run_runner()
    except Exception as e:  # noqa: BLE001
        print(f"check_provenance.py: FAIL ({e})")
        return 1
    failures, counts = validate(prov, runner_data)
    if failures:
        print_failures(failures, counts)
        return 1
    build = read_build_meta()
    if build is None:
        build_note = "build time not recorded (data/provenance_build.json not present; kept separate from data/provenance.json)"
    elif build.get("error"):
        build_note = f"build time file problem: {build['error']}"
    else:
        build_note = f"build time in separate data/provenance_build.json={build.get('built_at')}; not in data/provenance.json"
    print(
        f"check_provenance.py: PASS ({counts['figures']} rendered figures checked, "
        f"{counts['stamped']} stamped, {counts['records']} figure records, "
        f"{counts['derived']} declared derived values, "
        f"{len(ALLOWED_FILES)} files sha256-matched; {build_note}; "
        f"fetched dates recorded per file, separate from build time)"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
