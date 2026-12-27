#!/usr/bin/env python3
"""Verify provenance stamps for every rendered figure in Smallcap Codex.

The browser runner (scripts/live_figures_runner.js) renders all 16 views,
collects every visible numeric token, and reports the provenance stamp
attributes attached to each figure (view, label, token, data-prov, data-file,
data-sha256, data-field, data-fetched).

This check fails when:
  * a rendered figure has no provenance stamp,
  * a stamped file path is not one of the seven allowed data files or does not exist,
  * a stamp or provenance record sha256 does not match the committed data file,
  * a stamped field path is not present in its source data file and is not a
    declared derived value in data/provenance.json,
  * a stamp points at a container (an array or object) instead of a scalar
    field or a declared derived value,
  * a stored value and the rendered token disagree beyond an explicit rounding
    rule (latitude and longitude rounded to 4 decimals; cloud_cover rounded to
    1 decimal with an optional % sign; rank scores declared rounded to 2 decimals;
    scene datetimes truncated to the date (YYYY-MM-DD) from the stored ISO
    timestamp, with the count of records using that rule reported on PASS),
  * a string field renders a different ordered token sequence than the stored
    string value (all numbers in order must match, a leading minus sign is part
    of the token, and word-only strings must render the stored words; one
    matching member is not enough),
  * a Thesis contract card hides a market cap or free float note, or a computed
    value lacks a visible derived label beside its inputs,
  * a declared derived value does not match the committed data recomputed from
    provenance_derived.py (the stored spec and formula must equal the generator;
    the generator is the only source of specs),
  * a figure id does not equal the content-derived id
    (FNV-1a 64 over file + newline + field + newline + rendered token),
  * a stamp's fetched date differs from the fetched date recorded in
    data/provenance.json, which is kept separate from the build time in
    data/provenance_build.json,
  * data/provenance.json has no figures object, or figures is empty,
  * data/provenance.json does not contain the matching record for a rendered figure,
  * any filtered ledger count (decision only, country only, text, and combined
    decision/country/text) cannot be clicked to a note naming an existing
    derived record that holds the shown value and whose field path names that
    filter state,
  * the scene datetime date-only rule or string-binding rule is not declared in
    this docstring or README.md.

Static mode reads the committed data/*.json and the saved DOM snapshot fixture
tests/fixtures/dom_snapshot.json instead of launching Chromium. It validates
the derived records, precision declaration, saved string bindings, saved
contract cards and saved filtered ledger states, including expected and actual
values in each failure.

Run:  python3 scripts/check_provenance.py
       python3 scripts/check_provenance.py --static
Requires Node with Playwright and acorn for browser mode (the same dependencies
as scripts/check_live_figures.py). Static mode needs no browser and no Node
packages.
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
    "data/ipo_pipeline.json",
    "data/freshness.json",
]
MISSING = object()
BUILD_FILE = "data/provenance_build.json"
TOKEN_RE = re.compile(
    r"(?:\d{4}-\d{2}-\d{2}(?:T\d{2}:\d{2}:\d{2}Z)?)|(?:(?<![\w%.])-\d[\d,]*(?:\.\d+)?%?|\+?\d[\d,]*(?:\.\d+)?%?)"
)
DATETIME_DATE_ONLY_RULE = "scene datetimes truncated to the date (YYYY-MM-DD) from the stored ISO timestamp"


def precision_declaration_issues():
    """Return problems with the declared date-only scene datetime rule."""
    issues = []
    sources = []
    try:
        sources.append(("README.md", (ROOT / "README.md").read_text(encoding="utf-8")))
    except Exception as e:  # noqa: BLE001
        issues.append(f"cannot read README.md: {e}")
    sources.append(("scripts/check_provenance.py docstring", __doc__ or ""))
    for name, text in sources:
        low = text.lower()
        if "scene datetime" not in low:
            issues.append(f'{name} expected="declares the scene datetime date-only rule" actual="missing scene datetime declaration"')
        if "yyyy-mm-dd" not in low:
            issues.append(f'{name} expected="states the date-only format YYYY-MM-DD" actual="missing YYYY-MM-DD"')
        if "count of records" not in low and name != "scripts/check_provenance.py docstring":
            issues.append(f'{name} expected="says the count of records using the rule is reported" actual="missing count of records statement"')
    return issues


def expected_string_tokens(field, value):
    """Full ordered numeric token list for a rendered string field."""
    if isinstance(field, str) and field.endswith(".datetime") and re.match(r"^\d{4}-\d{2}-\d{2}", str(value)):
        return [str(value)[:10]]
    return TOKEN_RE.findall(str(value))


def normalize_text(value):
    return re.sub(r"\s+", " ", str(value or "")).strip()


def binding_text_problem(field, value, text):
    """Return a one-line problem when rendered text differs from the stored string.

    Word-only fields (no numeric tokens) require exact normalised equality, so a
    leading negation or extra words cannot pass by containment. Numeric fields
    keep the full ordered-token check plus the stored text binding.
    """
    if not isinstance(text, str) or not text.strip():
        return 'expected="rendered text for the stamped string field" actual="missing rendered text" - word-only strings must bind too'
    rendered = normalize_text(text)
    stored = normalize_text(value)
    need = stored[:10] if (isinstance(field, str) and field.endswith(".datetime") and re.match(r"^\d{4}-\d{2}-\d{2}", stored)) else stored
    word_only = not expected_string_tokens(field, stored)
    if word_only:
        if rendered != need:
            return (
                f'expected="word-only rendered text equals stored string value {q(need)}" actual="{q(rendered)}" '
                "- word-only strings require exact normalised equality; leading negation and extra words are rejected"
            )
        return None
    if need and need not in rendered:
        return (
            f'expected="rendered text contains stored string value {q(need)}" actual="{q(rendered)}" '
            "- rendered words differ from the stored string value (word-only strings must bind too)"
        )
    return None


def sha256_file(rel):
    return hashlib.sha256((ROOT / rel).read_bytes()).hexdigest()


def load_data(rel):
    return json.loads((ROOT / rel).read_text(encoding="utf-8"))


def fetched_dates():
    """Return the fetched date for each allowed data file.

    Static research files use the research date stated in data/evidence.json.
    physical_checks.json uses its as_of timestamp, site.json uses its as_of date
    and ipo_pipeline.json uses its own as_of date.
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
    ipo = load_data("data/ipo_pipeline.json")
    ipo_as_of = ipo.get("as_of")
    freshness = load_data("data/freshness.json")
    freshness_as_of = freshness.get("as_of") or freshness.get("today")
    if not isinstance(checks_as_of, str) or not checks_as_of:
        raise ValueError("data/physical_checks.json has no as_of timestamp")
    if not isinstance(site_as_of, str) or not site_as_of:
        raise ValueError("data/site.json has no as_of date")
    if not isinstance(ipo_as_of, str) or not ipo_as_of:
        raise ValueError("data/ipo_pipeline.json has no as_of date")
    if not isinstance(freshness_as_of, str) or not freshness_as_of:
        raise ValueError("data/freshness.json has no as_of date")
    return {
        "data/evidence.json": research,
        "data/companies.json": research,
        "data/assets.geo.json": research,
        "data/physical_checks.json": checks_as_of,
        "data/site.json": site_as_of,
        "data/ipo_pipeline.json": ipo_as_of,
        "data/freshness.json": freshness_as_of,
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
        found = expected_string_tokens(field, value)
        if token in found:
            return True, value, ""
        expected = value if len(found) <= 1 else " / ".join(dict.fromkeys(found[:8]))
        return False, expected, "rendered token is not an ordered number token of the stored string value"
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
    """Validate declared derived values against the generator, not the stored spec.

    scripts/provenance_derived.py is the only source of specs and formulas. The
    stored spec must equal the generated spec, the stored formula must equal the
    generated formula and name its spec inputs, and the stored value must equal
    the value computed by the generator from the committed data.
    """
    failures = []
    derived = prov.get("derived")
    if not isinstance(derived, dict):
        failures.append(("schema", 'data/provenance.json has no derived object (counts and rank scores must be declared derived values)'))
        return {}, failures
    try:
        app_src = (ROOT / "app.js").read_text(encoding="utf-8")
        for msg in pder.app_rank_weight_errors(app_src):
            failures.append(("rank weights", msg))
    except Exception as e:  # noqa: BLE001
        failures.append(("rank weights", f'cannot compare rank weights with app.js: {q(e)}'))
    try:
        generated = pder.build_derived(docs)
    except Exception as e:  # noqa: BLE001
        failures.append(("bad derived", f'provenance_derived.py generator failed: {q(e)}'))
        return {}, failures
    extra = sorted(set(derived) - set(generated))
    missing = sorted(set(generated) - set(derived))
    for key in extra:
        failures.append((
            "derived spec",
            f'field="{q(key)}" expected="a derived value generated by scripts/provenance_derived.py" '
            'actual="extra stored derived entry; specs cannot come from data/provenance.json"',
        ))
    for key in missing:
        failures.append((
            "bad derived",
            f'field="{q(key)}" expected="the generated derived value declared in data/provenance.json" actual="missing"',
        ))
    out = {}
    for key in sorted(generated):
        if key not in derived:
            continue
        entry = derived.get(key)
        gen = generated[key]
        if not isinstance(entry, dict):
            failures.append(("bad derived", f'field="{q(key)}" expected="a derived value object" actual="not an object"'))
            continue
        file = entry.get("file")
        value = entry.get("value")
        formula = entry.get("formula")
        rounding = entry.get("rounding")
        spec = entry.get("spec")
        if file not in ALLOWED_FILES:
            failures.append(("bad derived", f'field="{q(key)}" expected="one of the seven allowed data files" actual="{q(file)}"'))
            continue
        if not isinstance(formula, str) or not formula.strip():
            failures.append(("bad derived", f'field="{q(key)}" expected="a plain-word formula" actual="{q(formula)}"'))
            continue
        if rounding not in ("exact", "2dp"):
            failures.append(("bad derived", f'field="{q(key)}" expected="rounding exact or 2dp" actual="{q(rounding)}"'))
            continue
        stored_problems = pder.formula_errors(spec, formula) if isinstance(spec, dict) else []
        if stored_problems:
            failures.append((
                "derived formula",
                f'field="{q(key)}" expected="plain-word formula names every spec input and no input or condition outside its spec" '
                f'actual="formula {q(formula)} {q("; ".join(stored_problems))}"',
            ))
        if formula != gen.get("formula"):
            failures.append((
                "derived formula",
                f'field="{q(key)}" expected="{q(gen.get("formula"))}" actual="{q(formula)}" '
                '- formula must match scripts/provenance_derived.py',
            ))
        if spec != gen.get("spec"):
            failures.append((
                "derived spec",
                f'field="{q(key)}" expected="spec generated by scripts/provenance_derived.py: '
                f'{q(json.dumps(gen.get("spec"), sort_keys=True, ensure_ascii=False))}" '
                f'actual="{q(json.dumps(spec, sort_keys=True, ensure_ascii=False))}" '
                '- stored spec is not trusted; provenance_derived.py is the only source',
            ))
        if entry.get("file") != gen.get("file"):
            failures.append(("bad derived", f'field="{q(key)}" file="{q(file)}" expected="primary file matches generated file {q(gen.get("file"))}" actual="{q(file)}"'))
        if rounding != gen.get("rounding"):
            failures.append(("bad derived", f'field="{q(key)}" rounding="{q(rounding)}" expected="matches generated rounding {q(gen.get("rounding"))}" actual="{q(rounding)}"'))
        if str(value) != str(gen.get("value")):
            failures.append((
                "derived mismatch",
                f'field="{q(key)}" expected="{q(gen.get("value"))}" actual="{q(value)}" '
                '- declared derived value disagrees with the committed data recomputed from the generator',
            ))
        out[key] = gen
    return out, failures


def run_runner(bootstrap=None):
    if os.environ.get("SMALLCAP_STATIC_NO_BROWSER") == "1":
        raise RuntimeError("browser runner blocked in static mode (SMALLCAP_STATIC_NO_BROWSER=1)")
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


def derived_note_problems(note):
    """Return problems when a derived note lacks numeric inputs or a source reference."""
    text = str(note or "")
    numbers = [t for t in expected_string_tokens("note", text) if re.search(r"\d", t)]
    problems = []
    if len(numbers) < 2:
        problems.append("numeric inputs")
    if not re.search(
        r"\b(?:report|reports|filing|statement|accounts|governance|prospectus|annual|quarter|quarterly|interim|Q[1-4]\s+\d{4}|p\.?\s*\d+|page\s+\d+|https?://)\b",
        text,
        re.I,
    ):
        problems.append("source reference")
    return problems


def contract_derived_issues(cards, docs):
    """Return failure lines when Thesis contracts hide derived labels or note inputs."""
    issues = []
    companies = docs.get("data/companies.json", {}).get("companies", []) if isinstance(docs, dict) else []
    if not isinstance(cards, list) or not cards:
        return ['view="Thesis contracts" expected="rendered contract cards" actual="missing contract card data" - derived labels and inputs cannot be checked']
    by_name = {str(c.get("name") or ""): c for c in cards if isinstance(c, dict)}
    for c in companies:
        name = str(c.get("name") or "")
        card = by_name.get(name)
        if not isinstance(card, dict):
            issues.append(f'view="Thesis contracts" company="{q(name)}" expected="a rendered contract card" actual="missing"')
            continue
        labels = [str(x) for x in (card.get("derivedLabels") or [])]
        for field, key in (("market_cap", "marketCap"), ("free_float", "freeFloat")):
            obj = c.get(field) or {}
            note = str(obj.get("note") or "")
            value = str(obj.get("value") or "")
            row = str(card.get(key) or "")
            if not note:
                continue
            derived = bool(re.match(r"^derived\b", note, re.I) or "(derived)" in value.lower())
            if note not in row:
                issues.append(
                    f'view="Thesis contracts" company="{q(name)}" field="{field}.note" '
                    f'expected="contract shows inputs {q(note)}" actual="{q(row)}" '
                    "- contract hides the inputs of a computed or annotated value"
                )
            if derived and "derived" not in labels:
                issues.append(
                    f'view="Thesis contracts" company="{q(name)}" field="{field}" '
                    'expected="a visible derived label" actual="no derived-label span in the market cap / free float rows" '
                    "- a computed value must show the derived label"
                )
            elif derived and "derived" not in row:
                issues.append(
                    f'view="Thesis contracts" company="{q(name)}" field="{field}" '
                    f'expected="derived label inside the value row" actual="{q(row)}" '
                    "- a computed value must show the derived label"
                )
            if derived:
                problems = derived_note_problems(note)
                if problems:
                    issues.append(
                        f'view="Thesis contracts" company="{q(name)}" field="{field}.note" '
                        f'expected="derived note carries numeric inputs and a source reference" '
                        f'actual="{q(note)}" - missing {" and ".join(problems)}; a label alone is not enough'
                    )
    return issues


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
        return "missing", 'expected="one of the seven existing data files" actual="path does not exist or is not allowed"', "an allowed data file", file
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


def validate(prov, runner_data, require_expected_bindings=True):
    """Return (failures, summary_counts). Each failure is (class, line)."""
    failures = []
    counts = {"figures": 0, "stamped": 0, "records": 0, "derived": 0, "date_only_datetimes": 0, "string_bindings": 0}

    def fail(cls, msg):
        failures.append((cls, msg))

    for issue in precision_declaration_issues():
        fail("precision declaration", issue)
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
    counts["derived"] = len(derived)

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
            fail("missing file", f'figure="{q(fid)}" file="{q(file)}" expected="one of the seven existing data files"')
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
        if str(field).endswith(".datetime") and file in docs and re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
            raw_dt = resolve_path(docs[file], str(field))
            if isinstance(raw_dt, str) and len(raw_dt) > 10 and raw_dt[:10] == value:
                counts["date_only_datetimes"] += 1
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
        "freshness": "Freshness",
        "changed": "What changed", "dec-Enter": "Decision view: Enter", "dec-Hold": "Decision view: Hold",
        "dec-Add": "Decision view: Add", "dec-Trim": "Decision view: Trim", "dec-Exit": "Decision view: Exit",
        "ledger": "Evidence Ledger", "ledger-filtered-Enter": "Evidence Ledger (filtered Enter)",
        "contracts": "Thesis contracts", "monday": "Monday pack",
        "exceptions": "Daily exceptions", "physical": "Physical Reality",
        "ipo-pipeline": "IPO pipeline",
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
                f'{base} file="{q(prov_file)}" expected="one of the seven existing data files" actual="path does not exist or is not allowed"',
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

    # Full ordered numeric token binding for every stamped string field.
    bindings = runner_data.get("stringBindings")
    if not isinstance(bindings, list):
        fail("string binding", 'runner output has no stringBindings array; every stamped string field must be checked as a full ordered number list')
        bindings = []
    if require_expected_bindings:
        for issue in expected_binding_issues(bindings, "browser runner"):
            fail("string binding", issue)
    valid_bindings = []
    covered_string_tokens = set()
    for i, b in enumerate(bindings):
        if not isinstance(b, dict):
            fail("string binding", f'binding[{i}] expected="a binding object" actual="{q(type(b).__name__)}"')
            continue
        vw = b.get("view")
        file = b.get("file")
        field = b.get("field")
        tokens = b.get("tokens")
        if file not in docs:
            fail("string binding", f'view="{q(view_names.get(vw, vw))}" file="{q(file)}" field="{q(field)}" expected="an allowed data file" actual="not allowed"')
            continue
        if field in derived:
            continue
        val = resolve_path(docs[file], str(field))
        if val is MISSING:
            fail("string binding", f'view="{q(view_names.get(vw, vw))}" file="{q(file)}" field="{q(field)}" expected="field present in data" actual="not found"')
            continue
        if not isinstance(val, str):
            continue
        expected_tokens = expected_string_tokens(str(field), val)
        actual_tokens = tokens if isinstance(tokens, list) else []
        if actual_tokens != expected_tokens:
            fail(
                "string binding",
                f'view="{q(view_names.get(vw, vw))}" file="{q(file)}" field="{q(field)}" '
                f'expected="full ordered number tokens {" ".join(expected_tokens)}" '
                f'actual="{" ".join(str(x) for x in actual_tokens)}" '
                '- rendered numbers differ from the stored string value',
            )
            continue
        text_problem = binding_text_problem(str(field), val, b.get("text"))
        if text_problem:
            fail(
                "string binding",
                f'view="{q(view_names.get(vw, vw))}" file="{q(file)}" field="{q(field)}" {text_problem}',
            )
            continue
        valid_bindings.append((vw, file, str(field), actual_tokens))
        for tok in actual_tokens:
            covered_string_tokens.add((vw, file, str(field), str(tok)))
    counts["string_bindings"] = len(valid_bindings)
    seen_missing_bindings = set()
    for t in figure_tokens:
        vw = t.get("view")
        pf = t.get("provFile")
        pfd = t.get("provField")
        tok = str(t.get("token") or "")
        if pf not in docs or pfd in derived or not pfd:
            continue
        if str(pfd) == "method":
            # method prose is validated as a full ordered binding where it is stamped as a field;
            # standalone radius/window constants in other prose are validated as numeric constants.
            continue
        val = resolve_path(docs[pf], str(pfd))
        if not isinstance(val, str):
            continue
        key = (vw, pf, str(pfd), tok)
        if key not in covered_string_tokens and key not in seen_missing_bindings:
            seen_missing_bindings.add(key)
            fail(
                "string binding",
                f'view="{q(view_names.get(vw, vw))}" file="{q(pf)}" field="{q(pfd)}" token="{q(tok)}" '
                'expected="a validated full ordered binding for this string field in this view" actual="no validated binding"',
            )

    # Every filtered ledger state: the count must be a real derived record for the shown state.
    filter_states = runner_data.get("filteredStates")
    if not isinstance(filter_states, list) or not filter_states:
        fail("filtered ledger", 'runner did not drive filtered ledger states; expected decision-only, country-only, text and combined counts')
        filter_states = []
    checked_states = 0
    for st in filter_states:
        if not isinstance(st, dict):
            fail("filtered ledger", f'expected="a filtered state object" actual="{q(type(st).__name__)}"')
            continue
        checked_states += 1
        filters = st.get("filters") if isinstance(st.get("filters"), dict) else {}
        decision = filters.get("decision") or "All"
        country = filters.get("country") or "All"
        text = filters.get("text") or ""
        label = st.get("name") or st.get("view") or f"state-{checked_states}"
        expected_rows = pder.ledger_rows(docs, decision, country, text)
        expected_ids = sorted(str(r.get("id")) for r in expected_rows)
        expected_val = str(len(expected_ids))
        expected_field = pder.filter_field_path(decision, country, text, expected_ids)
        shown = str(st.get("shown") or "")
        actual_ids = st.get("visibleRowIds") if isinstance(st.get("visibleRowIds"), list) else []
        if sorted(str(x) for x in actual_ids) != expected_ids:
            fail("filtered ledger", f'state="{q(label)}" visible row ids expected="{" ".join(expected_ids)}" actual="{" ".join(str(x) for x in actual_ids)}" - rendered rows differ from the committed data filter state')
        if not st.get("hasStamp"):
            fail("filtered ledger", f'state="{q(label)}" count="{q(shown)}" expected="a provenance stamp on the filtered ledger count" actual="no stamp"')
        if shown != expected_val:
            fail("filtered ledger", f'state="{q(label)}" filtered count expected="{expected_val}" actual="{q(shown)}" - shown count differs from the committed data filter state')
        actual_field = str(st.get("field") or "")
        if actual_field != expected_field:
            fail("filtered ledger", f'state="{q(label)}" count="{q(shown)}" expected="{expected_field}" actual="{q(actual_field)}" - filtered count field path does not name the filter state')
        der = derived.get(expected_field)
        if not isinstance(der, dict):
            fail("filtered ledger", f'state="{q(label)}" field="{expected_field}" expected="a derived record in data/provenance.json" actual="not found"')
        elif str(der.get("value")) != expected_val:
            fail("filtered ledger", f'state="{q(label)}" field="{expected_field}" expected="{expected_val}" actual="{q(der.get("value"))}" - derived record value differs from the committed data filter state')
        if st.get("modalHidden") is not False or not str(st.get("modalText") or "").strip():
            fail("filtered ledger", f'state="{q(label)}" count="{q(shown)}" expected="clicking the filtered count opens a provenance note" actual="modal hidden or empty"')
        else:
            modal_text = str(st.get("modalText") or "")
            pid = str(st.get("provId") or "")
            for need, what in [(expected_field, "derived field"), (pid, "record id")]:
                if need and need not in modal_text:
                    fail("filtered ledger", f'state="{q(label)}" count="{q(shown)}" expected="modal note names {what} {q(need)}" actual="{q(modal_text, 220)}"')
            rec = figures.get(pid) if pid else None
            if not isinstance(rec, dict):
                fail("filtered ledger", f'state="{q(label)}" count="{q(shown)}" id="{q(pid)}" expected="a matching record in data/provenance.json figures" actual="not found"')
            elif rec.get("field") != expected_field or str(rec.get("value")) != shown:
                fail("filtered ledger", f'state="{q(label)}" count="{q(shown)}" id="{q(pid)}" expected="record field={expected_field} value={shown}" actual="field={q(rec.get("field"))} value={q(rec.get("value"))}"')
    counts["filtered_states"] = checked_states
    for issue in contract_derived_issues(runner_data.get("contractCards"), docs):
        fail("derived note" if "derived note carries" in issue else "derived label", issue)
    return failures, counts


STATIC_FIXTURE = "tests/fixtures/dom_snapshot.json"
EXPECTED_BINDINGS = "tests/fixtures/dom_snapshot_expected.json"


def expected_binding_issues(bindings, label):
    """Compare a binding list with the stored expected per-view key set."""
    issues = []
    path = ROOT / EXPECTED_BINDINGS
    try:
        manifest = json.loads(path.read_text(encoding="utf-8"))
    except Exception as e:  # noqa: BLE001
        return [f'{label} expected="stored expected binding set {EXPECTED_BINDINGS}" actual="cannot read: {e}" - required to catch deleted bindings']
    if not isinstance(manifest, dict) or not isinstance(manifest.get("views"), dict):
        return [f'{label} expected="expected binding manifest with views" actual="malformed {EXPECTED_BINDINGS}"']
    actual_views = {}
    for b in bindings if isinstance(bindings, list) else []:
        if not isinstance(b, dict):
            continue
        vw = str(b.get("view") or "")
        actual_views.setdefault(vw, []).append(f"{b.get('file', '')}::{b.get('field', '')}")
    expected_views = manifest.get("views") or {}
    expected_total = manifest.get("total_bindings")
    actual_total = sum(len(v) for v in actual_views.values())
    if expected_total != actual_total:
        issues.append(
            f'{label} expected="expected binding count {expected_total} from {EXPECTED_BINDINGS}" '
            f'actual="{actual_total}" - saved bindings differ from the stored expected set'
        )
    for vw in sorted(set(actual_views) | set(expected_views)):
        exp_entry = expected_views.get(vw)
        exp_keys = list(exp_entry.get("keys") or []) if isinstance(exp_entry, dict) else []
        act_keys = sorted(actual_views.get(vw) or [])
        if act_keys != sorted(exp_keys):
            missing = sorted(set(exp_keys) - set(act_keys))
            extra = sorted(set(act_keys) - set(exp_keys))
            issues.append(
                f'{label} view="{q(vw)}" expected="binding set and count {len(exp_keys)} from {EXPECTED_BINDINGS}" '
                f'actual="count {len(act_keys)}" missing="{" | ".join(missing[:8]) or "none"}" '
                f'extra="{" | ".join(extra[:8]) or "none"}" - saved bindings differ from the stored expected set'
            )
    return issues


def validate_static(prov, docs, fixture):
    """Browser-free check using committed data/*.json and the saved DOM snapshot fixture."""
    failures = []

    def fail(cls, line):
        failures.append((cls, line))

    derived, derived_failures = validate_derived(prov, docs)
    failures.extend(derived_failures)
    for issue in precision_declaration_issues():
        fail("precision declaration", issue)
    counts = {"figures": 0, "stamped": 0, "derived": len(derived), "string_bindings": 0, "filtered_states": 0}
    try:
        current = file_meta()
    except Exception as e:  # noqa: BLE001
        fail("file", f"cannot read committed source files: {e}")
        current = {}
    files = prov.get("files") if isinstance(prov.get("files"), dict) else {}
    for rel in sorted(files):
        if rel not in ALLOWED_FILES:
            fail("file", f'data/provenance.json files has disallowed path "{q(rel)}"')
    for rel in ALLOWED_FILES:
        if not current:
            break
        meta = files.get(rel, {}) if isinstance(files.get(rel), dict) else {}
        if rel not in files:
            fail("missing file", f'data/provenance.json files is missing "{rel}"')
            continue
        sha = meta.get("sha256")
        fetched = meta.get("fetched")
        if sha != current[rel]["sha256"]:
            fail(
                "wrong hash",
                f'file="{rel}" field="files.sha256" expected="{current[rel]["sha256"]}" actual="{q(sha)}" (static provenance.json does not match committed file)',
            )
        if not fetched:
            fail("wrong fetched date", f'file="{rel}" field="files.fetched" expected="a fetched date" actual="empty"')
        elif fetched != current[rel]["fetched"]:
            fail(
                "wrong fetched date",
                f'file="{rel}" field="files.fetched" expected="{current[rel]["fetched"]}" actual="{q(fetched)}"',
            )
    figures = prov.get("figures") if isinstance(prov.get("figures"), dict) else {}
    counts["figures"] = len(figures)
    counts["stamped"] = len(figures)
    for fid, rec in sorted(figures.items()):
        if not isinstance(rec, dict):
            fail("schema", f'figure="{q(fid)}" record is not an object')
            continue
        file = rec.get("file")
        if current and file in current:
            if rec.get("sha256") != current[file]["sha256"]:
                fail(
                    "wrong hash",
                    f'figure="{q(fid)}" file="{file}" field="sha256" expected="{current[file]["sha256"]}" actual="{q(rec.get("sha256"))}" (static figure record hash differs from committed file)',
                )
            if rec.get("fetched") != current[file]["fetched"]:
                fail(
                    "wrong fetched date",
                    f'figure="{q(fid)}" file="{file}" field="fetched" expected="{current[file]["fetched"]}" actual="{q(rec.get("fetched"))}"',
                )
        elif current:
            fail("missing file", f'figure="{q(fid)}" file="{q(file)}" expected="one of the seven existing data files"')
    if not isinstance(fixture, dict):
        fail("static fixture", 'expected="a saved DOM snapshot object in tests/fixtures/dom_snapshot.json" actual="not an object"')
        return failures, counts
    fixture_app = fixture.get("app_sha256")
    actual_app = sha256_file("app.js")
    if fixture_app != actual_app:
        fail("static fixture", f'app.js snapshot hash expected="sha256 {fixture_app}" actual="sha256 {actual_app}" - saved DOM snapshot is stale; regenerate it in browser mode')
    fixture_styles = fixture.get("styles_sha256")
    actual_styles = sha256_file("styles.css")
    if fixture_styles != actual_styles:
        fail("static fixture", f'styles.css snapshot hash expected="sha256 {fixture_styles}" actual="sha256 {actual_styles}" - saved DOM snapshot is stale; regenerate it in browser mode')

    bindings = fixture.get("stringBindings")
    if not isinstance(bindings, list) or not bindings:
        fail("string binding", 'saved DOM snapshot expected="a nonempty stringBindings array" actual="missing or empty"')
        bindings = []
    for issue in expected_binding_issues(bindings, "saved DOM snapshot"):
        fail("string binding", issue)
    valid_bindings = 0
    for i, b in enumerate(bindings):
        if not isinstance(b, dict):
            fail("string binding", f'binding[{i}] expected="a binding object" actual="{q(type(b).__name__)}"')
            continue
        vw = b.get("view")
        file = b.get("file")
        field = b.get("field")
        tokens = b.get("tokens")
        if file not in docs:
            fail("string binding", f'snapshot view="{q(vw)}" file="{q(file)}" field="{q(field)}" expected="an allowed data file" actual="not allowed"')
            continue
        if field in derived:
            continue
        val = resolve_path(docs[file], str(field))
        if val is MISSING:
            fail("string binding", f'snapshot view="{q(vw)}" file="{q(file)}" field="{q(field)}" expected="field present in data" actual="not found"')
            continue
        if not isinstance(val, str):
            continue
        expected_tokens = expected_string_tokens(str(field), val)
        actual_tokens = tokens if isinstance(tokens, list) else []
        if actual_tokens != expected_tokens:
            fail(
                "string binding",
                f'snapshot view="{q(vw)}" file="{q(file)}" field="{q(field)}" '
                f'expected="full ordered number tokens {" ".join(expected_tokens)}" '
                f'actual="{" ".join(str(x) for x in actual_tokens)}" '
                '- rendered numbers differ from the stored string value',
            )
            continue
        text_problem = binding_text_problem(str(field), val, b.get("text"))
        if text_problem:
            fail(
                "string binding",
                f'snapshot view="{q(vw)}" file="{q(file)}" field="{q(field)}" {text_problem}',
            )
            continue
        valid_bindings += 1
    counts["string_bindings"] = valid_bindings

    states = fixture.get("filteredStates")
    if not isinstance(states, list) or not states:
        fail("filtered ledger", 'saved DOM snapshot expected="a nonempty filteredStates array" actual="missing or empty"')
        states = []
    checked = 0
    for st in states:
        if not isinstance(st, dict):
            fail("filtered ledger", f'snapshot expected="a filtered state object" actual="{q(type(st).__name__)}"')
            continue
        checked += 1
        filters = st.get("filters") if isinstance(st.get("filters"), dict) else {}
        decision = filters.get("decision") or "All"
        country = filters.get("country") or "All"
        text = filters.get("text") or ""
        label = st.get("name") or st.get("view") or f"state-{checked}"
        expected_rows = pder.ledger_rows(docs, decision, country, text)
        expected_ids = sorted(str(r.get("id")) for r in expected_rows)
        expected_val = str(len(expected_ids))
        expected_field = pder.filter_field_path(decision, country, text, expected_ids)
        expected_pid = figure_id("data/evidence.json", expected_field, expected_val)
        shown = str(st.get("shown") or "")
        actual_ids = st.get("visibleRowIds") if isinstance(st.get("visibleRowIds"), list) else []
        if sorted(str(x) for x in actual_ids) != expected_ids:
            fail("filtered ledger", f'snapshot state="{q(label)}" visible row ids expected="{" ".join(expected_ids)}" actual="{" ".join(str(x) for x in actual_ids)}" - saved rows differ from the committed data filter state')
        if st.get("hasStamp") is False or not str(st.get("field") or "") or not str(st.get("provId") or ""):
            fail("filtered ledger", f'snapshot state="{q(label)}" count="{q(shown)}" expected="a provenance stamp on the filtered ledger count" actual="no stamp"')
        if shown != expected_val:
            fail("filtered ledger", f'snapshot state="{q(label)}" filtered count expected="{expected_val}" actual="{q(shown)}" - shown count differs from the committed data filter state')
        actual_field = str(st.get("field") or "")
        if actual_field != expected_field:
            fail("filtered ledger", f'snapshot state="{q(label)}" count="{q(shown)}" expected="{expected_field}" actual="{q(actual_field)}" - filtered count field path does not name the filter state')
        der = derived.get(expected_field)
        if not isinstance(der, dict):
            fail("filtered ledger", f'snapshot state="{q(label)}" field="{expected_field}" expected="a derived record in data/provenance.json" actual="not found"')
        elif str(der.get("value")) != expected_val:
            fail("filtered ledger", f'snapshot state="{q(label)}" field="{expected_field}" expected="{expected_val}" actual="{q(der.get("value"))}" - derived record value differs from the committed data filter state')
        actual_pid = str(st.get("provId") or "")
        if actual_pid != expected_pid:
            fail("filtered ledger", f'snapshot state="{q(label)}" count="{q(shown)}" expected="record id {expected_pid}" actual="{q(actual_pid)}" - filtered count stamp names a different record')
        modal = str(st.get("modalText") or "")
        if not modal.strip() or expected_field not in modal or (actual_pid and actual_pid not in modal) or not re.search(r"derived value", modal, re.I):
            fail("filtered ledger", f'snapshot state="{q(label)}" count="{q(shown)}" expected="modal note names derived field {expected_field} and record id {expected_pid}" actual="{q(modal, 220) or "modal missing"}"')
        rec = figures.get(expected_pid)
        if not isinstance(rec, dict):
            fail("filtered ledger", f'snapshot state="{q(label)}" id="{expected_pid}" expected="a matching record in data/provenance.json figures" actual="not found"')
        elif rec.get("field") != expected_field or str(rec.get("value")) != expected_val:
            fail("filtered ledger", f'snapshot state="{q(label)}" id="{expected_pid}" expected="record field={expected_field} value={expected_val}" actual="field={q(rec.get("field"))} value={q(rec.get("value"))}"')
    counts["filtered_states"] = checked
    for issue in contract_derived_issues(fixture.get("contractCards"), docs):
        fail("derived note" if "derived note carries" in issue else "derived label", issue)
    return failures, counts


def print_failures(failures, counts):
    order = [
        "missing figures", "empty figures", "precision declaration",
        "missing stamp", "wrong hash", "missing field", "container field", "not scalar",
        "string binding", "value mismatch", "derived spec", "derived formula",
        "derived mismatch", "bad derived", "derived label", "wrong id", "missing provenance record",
        "stamp mismatch", "filtered ledger", "derived note", "static fixture",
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
    if "--derived-only" in sys.argv[1:]:
        if not prov_path.is_file():
            print("check_provenance.py: FAIL (data/provenance.json not found; run scripts/build_provenance.py)")
            return 1
        try:
            prov = json.loads(prov_path.read_text(encoding="utf-8"))
            docs = {rel: load_data(rel) for rel in ALLOWED_FILES}
        except Exception as e:  # noqa: BLE001
            print(f"check_provenance.py: FAIL ({e})")
            return 1
        derived, failures = validate_derived(prov, docs)
        if failures:
            for cls, line in failures:
                print(f"check_provenance.py: FAIL [{cls}] {line}")
            print(f"check_provenance.py: FAIL derived-only ({len(failures)} derived failure(s))")
            return 1
        print(
            f"check_provenance.py: PASS derived-only ({len(derived)} derived values match "
            "scripts/provenance_derived.py specs, formulas and committed data)"
        )
        return 0
    if not prov_path.is_file():
        print("check_provenance.py: FAIL (data/provenance.json not found; run scripts/build_provenance.py)")
        return 1
    try:
        prov = json.loads(prov_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        print(f"check_provenance.py: FAIL (cannot parse data/provenance.json: {e})")
        return 1
    if "--static" in sys.argv[1:]:
        fixture_path = ROOT / STATIC_FIXTURE
        try:
            docs = {rel: load_data(rel) for rel in ALLOWED_FILES}
            fixture = json.loads(fixture_path.read_text(encoding="utf-8"))
        except Exception as e:  # noqa: BLE001
            print(f"check_provenance.py: FAIL [static fixture] expected=\"{STATIC_FIXTURE}\" actual=\"{e}\"")
            return 1
        failures, counts = validate_static(prov, docs, fixture)
        if failures:
            order = [
                "schema", "file", "missing file", "wrong hash", "wrong fetched date",
                "precision declaration", "missing figures", "empty figures", "derived spec", "derived formula",
                "derived mismatch", "bad derived", "derived label", "derived note", "string binding", "filtered ledger", "static fixture",
            ]
            for cls in order:
                for fcls, line in failures:
                    if fcls == cls:
                        print(f"check_provenance.py: FAIL [{cls}] {line}")
            for fcls, line in failures:
                if fcls not in order:
                    print(f"check_provenance.py: FAIL [{fcls}] {line}")
            print(
                f"check_provenance.py: FAIL static ({counts['string_bindings']} saved string bindings, "
                f"{counts['filtered_states']} saved filtered states, {len(failures)} failure(s)); "
                "no browser launched"
            )
            return 1
        print(
            f"check_provenance.py: PASS static ({counts['derived']} derived values, "
            f"{counts['string_bindings']} saved string bindings, {counts['filtered_states']} saved filtered states; "
            "saved DOM snapshot tests/fixtures/dom_snapshot.json; no browser launched)"
        )
        return 0
    # Precision declaration runs before any browser launch.
    pre_issues = precision_declaration_issues()
    if pre_issues:
        for issue in pre_issues:
            print(f"check_provenance.py: FAIL [precision declaration] {issue}")
        print(f"check_provenance.py: FAIL ({len(pre_issues)} precision declaration problem(s); no browser launched)")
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
        f"fetched dates recorded per file, separate from build time; "
        f"{counts['date_only_datetimes']} figure record(s) use the declared date-only rule "
        f"{DATETIME_DATE_ONLY_RULE}; {counts['string_bindings']} string-field ordered bindings checked; "
        f"{counts.get('filtered_states', 0)} filtered ledger states checked)"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
