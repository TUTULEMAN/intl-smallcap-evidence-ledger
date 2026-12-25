#!/usr/bin/env python3
"""Check that physical method constants have one declared source.

The fetch script defines CLOUD_COVER_THRESHOLD_PCT and NOMINAL_REVISIT_DAYS,
filters scenes with the cloud constant, and writes both values into
data/physical_checks.json under "constants". app.js renders both values from
D.checks.constants for the page text. This check fails when:
  * the fetch script and data/physical_checks.json disagree,
  * the fetch filter's actual comparison value differs from
    CLOUD_COVER_THRESHOLD_PCT (for example a literal < 20 with constant 30),
  * data/physical_checks.json method text names a cloud cover threshold or
    revisit interval that differs from the declared constants,
  * app.js does not read the stored constants, hard-codes the phrases again,
    or its wording names a contradictory cloud cover or revisit number.

Run: python3 scripts/check_physical_constants.py
"""
import ast
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS))
import fetch_physical_checks as fpc  # noqa: E402


def fmt_num(value):
    try:
        f = float(value)
    except (TypeError, ValueError):
        return str(value)
    return str(int(f)) if f.is_integer() else str(f)


def ast_value(node, module):
    """Resolve a small Python expression used as a comparison value."""
    if isinstance(node, ast.Constant):
        return node.value
    if isinstance(node, ast.Name):
        if hasattr(module, node.id):
            return getattr(module, node.id)
        raise ValueError(f"unknown name {node.id}")
    if isinstance(node, ast.UnaryOp):
        val = ast_value(node.operand, module)
        if isinstance(node.op, ast.USub):
            return -val
        if isinstance(node.op, ast.UAdd):
            return +val
        raise ValueError("unsupported unary operator")
    if isinstance(node, ast.BinOp):
        left = ast_value(node.left, module)
        right = ast_value(node.right, module)
        if isinstance(node.op, ast.Add):
            return left + right
        if isinstance(node.op, ast.Sub):
            return left - right
        if isinstance(node.op, ast.Mult):
            return left * right
        if isinstance(node.op, ast.Div):
            return left / right
        if isinstance(node.op, ast.FloorDiv):
            return left // right
        if isinstance(node.op, ast.Mod):
            return left % right
        raise ValueError("unsupported binary operator")
    raise ValueError(f"unsupported comparison value {type(node).__name__}")


def cloud_cover_filters(fetch_src, module):
    """Return (operator, value, expression) for every cloud_cover threshold comparison."""
    tree = ast.parse(fetch_src)
    found = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Compare):
            continue
        left_txt = ast.unparse(node.left)
        if "cloud_cover" not in left_txt:
            continue
        for op, comparator in zip(node.ops, node.comparators):
            if not isinstance(op, (ast.Lt, ast.LtE, ast.Gt, ast.GtE)):
                continue
            try:
                val = ast_value(comparator, module)
            except Exception:  # noqa: BLE001
                continue
            if isinstance(val, bool) or not isinstance(val, (int, float)):
                continue
            found.append((type(op).__name__, val, ast.unparse(node)))
    return found


def contradictory_numbers(text, cloud_threshold, revisit_days):
    """Find cloud threshold or revisit numbers in prose that differ from the constants."""
    out = []
    seen = set()

    def add(kind, expected, actual, snippet):
        try:
            same = float(actual) == float(expected)
        except (TypeError, ValueError):
            same = False
        if same:
            return
        key = (kind, fmt_num(actual))
        if key in seen:
            return
        seen.add(key)
        out.append((kind, expected, actual, snippet.strip()))

    text = str(text or "")
    patterns = [
        ("cloud cover threshold", cloud_threshold,
         r"cloud\s+cover[^.;]{0,90}?(\d+(?:\.\d+)?)\s*(?:%|pct\b|percent\b)"),
        ("cloud cover threshold", cloud_threshold,
         r"(\d+(?:\.\d+)?)\s*(?:%|pct\b|percent\b)\s*(?:or\s+(?:less|lower)\s+)?cloud"),
        ("cloud cover threshold", cloud_threshold,
         r"(?:under|below|less\s+than|<)\s*(\d+(?:\.\d+)?)\s*(?:%|pct\b|percent\b)[^.;]{0,40}cloud"),
        ("revisit days", revisit_days,
         r"revisit[^.;]{0,90}?(\d+(?:\.\d+)?)\s*[- ]?days?\b"),
        ("revisit days", revisit_days,
         r"(\d+(?:\.\d+)?)\s*[- ]?days?\b[^.;]{0,40}revisit"),
    ]
    for kind, expected, rx in patterns:
        for m in re.finditer(rx, text, re.I):
            add(kind, expected, m.group(1), m.group(0))
    return out


def main():
    failures = []
    expected = {
        "cloud_cover_threshold_pct": fpc.CLOUD_COVER_THRESHOLD_PCT,
        "nominal_revisit_days": fpc.NOMINAL_REVISIT_DAYS,
    }
    try:
        checks = json.loads((ROOT / "data" / "physical_checks.json").read_text(encoding="utf-8"))
    except Exception as e:  # noqa: BLE001
        print(f"check_physical_constants.py: FAIL [physical constants] cannot read data/physical_checks.json: {e}")
        return 1
    actual = checks.get("constants")
    if actual != expected:
        failures.append(f"data/physical_checks.json constants expected={expected} actual={actual}")
    fetch_src = (ROOT / "scripts" / "fetch_physical_checks.py").read_text(encoding="utf-8")
    if "CLOUD_COVER_THRESHOLD_PCT" not in fetch_src:
        failures.append('fetch_physical_checks.py expected="uses CLOUD_COVER_THRESHOLD_PCT" actual="constant name missing"')
    filters = cloud_cover_filters(fetch_src, fpc)
    if not filters:
        failures.append(
            'fetch filter expected="a cloud_cover comparison with CLOUD_COVER_THRESHOLD_PCT" actual="no cloud_cover threshold comparison found"'
        )
    for op_name, value, expr in filters:
        if value != fpc.CLOUD_COVER_THRESHOLD_PCT:
            failures.append(
                f'fetch filter comparison value expected={fpc.CLOUD_COVER_THRESHOLD_PCT} actual={fmt_num(value)} '
                f'(comparison {expr})'
            )
        if op_name not in ("Lt", "LtE"):
            failures.append(
                f'fetch filter operator expected="cloud_cover < CLOUD_COVER_THRESHOLD_PCT" actual="{expr}"'
            )
    method_text = str(checks.get("method") or "")
    for kind, exp, act, snippet in contradictory_numbers(
        method_text, fpc.CLOUD_COVER_THRESHOLD_PCT, fpc.NOMINAL_REVISIT_DAYS
    ):
        failures.append(
            f'data/physical_checks.json method expected="{kind} {fmt_num(exp)}" '
            f'actual="{fmt_num(act)} in {snippet!r}"'
        )
    app_src = (ROOT / "app.js").read_text(encoding="utf-8")
    if "D.checks.constants.cloud_cover_threshold_pct" not in app_src:
        failures.append('app.js expected="reads D.checks.constants.cloud_cover_threshold_pct" actual="constant read missing"')
    if "D.checks.constants.nominal_revisit_days" not in app_src:
        failures.append('app.js expected="reads D.checks.constants.nominal_revisit_days" actual="constant read missing"')
    m = re.search(r"cloud\s+cover\s+under\s+(\d+\s*%)", app_src, re.I)
    if m:
        lit = m.group(1) if m else "cloud cover %"
        failures.append(f'app.js expected="renders cloud cover threshold from constants" actual="hard-coded literal {lit}"')
    m = re.search(r"about\s+(\d+\s+days)", app_src, re.I)
    if m:
        lit = m.group(1) if m else "day count"
        failures.append(f'app.js expected="renders nominal revisit days from constants" actual="hard-coded literal {lit}"')
    for kind, exp, act, snippet in contradictory_numbers(
        app_src, fpc.CLOUD_COVER_THRESHOLD_PCT, fpc.NOMINAL_REVISIT_DAYS
    ):
        failures.append(
            f'app.js wording expected="{kind} {fmt_num(exp)}" actual="{fmt_num(act)} in {snippet!r}"'
        )
    if failures:
        for f in failures:
            print(f"check_physical_constants.py: FAIL [physical constants] {f}")
        print(f"check_physical_constants.py: FAIL [physical constants] ({len(failures)} problem(s))")
        return 1
    filter_desc = ", ".join(f"{expr} => {fmt_num(val)}" for _op, val, expr in filters)
    print(
        f"check_physical_constants.py: PASS (cloud_cover_threshold_pct={expected['cloud_cover_threshold_pct']}, "
        f"nominal_revisit_days={expected['nominal_revisit_days']}; fetch filter {filter_desc}; "
        "fetch script, data/physical_checks.json method and app.js wording agree)"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
