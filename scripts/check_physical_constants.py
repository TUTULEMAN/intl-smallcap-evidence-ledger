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


def _cloud_comparisons(nodes, module):
    """Resolve every cloud_cover comparison in the given AST nodes."""
    found, unresolved = [], []
    for root in nodes:
        for node in ast.walk(root):
            if not isinstance(node, ast.Compare):
                continue
            texts = [ast.unparse(node.left)] + [ast.unparse(c) for c in node.comparators]
            if not any("cloud_cover" in t for t in texts):
                continue
            expr = ast.unparse(node)
            for op, comparator in zip(node.ops, node.comparators):
                if isinstance(op, (ast.Is, ast.IsNot)) and isinstance(comparator, ast.Constant) and comparator.value is None:
                    continue
                if not isinstance(op, (ast.Lt, ast.LtE, ast.Gt, ast.GtE)):
                    unresolved.append((expr, f"unsupported operator {type(op).__name__}"))
                    continue
                try:
                    val = ast_value(comparator, module)
                except Exception as e:  # noqa: BLE001
                    unresolved.append((expr, f"cannot resolve comparator {ast.unparse(comparator)!r}: {e}"))
                    continue
                if isinstance(val, bool) or not isinstance(val, (int, float)):
                    unresolved.append((expr, f"comparator {ast.unparse(comparator)!r} is not numeric: {val!r}"))
                    continue
                found.append((type(op).__name__, val, expr))
    return found, unresolved


def cloud_cover_filters(fetch_src, module):
    """Return resolved filters and unresolved problems for every cloud_cover comparison."""
    tree = ast.parse(fetch_src)
    return _cloud_comparisons([tree], module)


def module_constant_analysis(fetch_src, name="CLOUD_COVER_THRESHOLD_PCT"):
    """Return (value, problems) for exactly one module-level numeric constant.

    A module-level assignment is an Assign or AnnAssign directly in Module.body.
    Any other binding of the same name (local assignment, parameter, loop target,
    walrus, augmented assignment or import alias) is a rebind and fails.
    """
    tree = ast.parse(fetch_src)
    problems = []
    module_nodes = []
    for stmt in tree.body:
        if isinstance(stmt, ast.Assign):
            for target in stmt.targets:
                if isinstance(target, ast.Name) and target.id == name:
                    module_nodes.append(stmt)
        elif isinstance(stmt, ast.AnnAssign):
            if isinstance(stmt.target, ast.Name) and stmt.target.id == name and stmt.value is not None:
                module_nodes.append(stmt)
    if len(module_nodes) == 0:
        problems.append(f'module-level {name} expected="exactly one module-level constant" actual="missing"')
    elif len(module_nodes) > 1:
        problems.append(
            f'module-level {name} expected="exactly one module-level constant" actual="{len(module_nodes)} assignments"'
        )
    value = None
    if module_nodes:
        stmt = module_nodes[0]
        try:
            value = ast_value(stmt.value, None)
        except Exception as e:  # noqa: BLE001
            problems.append(f'module-level {name} expected="a literal numeric constant" actual="cannot resolve {ast.unparse(stmt.value)!r}: {e}"')
    module_ids = {id(node) for node in module_nodes}

    def names_in_target(target):
        if isinstance(target, ast.Name):
            return [target.id]
        if isinstance(target, (ast.Tuple, ast.List)):
            out = []
            for elt in target.elts:
                out.extend(names_in_target(elt))
            return out
        if isinstance(target, ast.Starred):
            return names_in_target(target.value)
        return []

    for node in ast.walk(tree):
        if isinstance(node, (ast.Assign, ast.AnnAssign)):
            if id(node) in module_ids:
                continue
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            for target in targets:
                if name in names_in_target(target):
                    problems.append(
                        f'shadowed threshold {name} expected="no local rebinding of the module constant" '
                        f'actual="local {name} at line {getattr(node, "lineno", "?")}"'
                    )
        elif isinstance(node, ast.AugAssign):
            if name in names_in_target(node.target):
                problems.append(
                    f'shadowed threshold {name} expected="no augmented rebinding of the module constant" '
                    f'actual="augmented {name} at line {getattr(node, "lineno", "?")}"'
                )
        elif isinstance(node, ast.NamedExpr):
            if isinstance(node.target, ast.Name) and node.target.id == name:
                problems.append(
                    f'shadowed threshold {name} expected="no walrus rebinding of the module constant" '
                    f'actual="walrus {name} at line {getattr(node, "lineno", "?")}"'
                )
        elif isinstance(node, (ast.For, ast.AsyncFor, ast.comprehension)):
            if name in names_in_target(node.target):
                problems.append(
                    f'shadowed threshold {name} expected="no loop target rebinding of the module constant" '
                    f'actual="loop target {name} at line {getattr(node, "lineno", "?")}"'
                )
        elif isinstance(node, ast.withitem) and node.optional_vars is not None:
            if name in names_in_target(node.optional_vars):
                problems.append(
                    f'shadowed threshold {name} expected="no with-target rebinding of the module constant" '
                    f'actual="with target {name} at line {getattr(node, "lineno", "?")}"'
                )
        elif isinstance(node, ast.arg) and node.arg == name:
            problems.append(
                f'shadowed threshold {name} expected="no parameter rebinding of the module constant" '
                f'actual="parameter {name} at line {getattr(node, "lineno", "?")}"'
            )
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            for alias in node.names:
                bound = alias.asname or alias.name.split(".")[0]
                if bound == name:
                    problems.append(
                        f'shadowed threshold {name} expected="no import rebinding of the module constant" '
                        f'actual="import binds {name} at line {getattr(node, "lineno", "?")}"'
                    )
    return value, problems


def strict_expression_value(node, module_values):
    """Resolve a comparison expression using only declared module-level constants."""
    if isinstance(node, ast.Constant):
        return node.value
    if isinstance(node, ast.Name):
        if node.id in module_values:
            return module_values[node.id]
        raise ValueError(f"name {node.id!r} is not a module-level constant")
    if isinstance(node, ast.UnaryOp):
        val = strict_expression_value(node.operand, module_values)
        if isinstance(node.op, ast.USub):
            return -val
        if isinstance(node.op, ast.UAdd):
            return +val
        raise ValueError("unsupported unary operator")
    if isinstance(node, ast.BinOp):
        left = strict_expression_value(node.left, module_values)
        right = strict_expression_value(node.right, module_values)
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
    raise ValueError(f"unsupported expression {type(node).__name__}")


def local_comparison_failures(fetch_src, name="CLOUD_COVER_THRESHOLD_PCT"):
    """Fail any local name that feeds a cloud_cover comparison.

    This catches an alias such as key = 20; cap = key; ... s['cloud_cover'] < cap,
    including when a module-level decoy with the same name exists so the old
    getattr(module, name) lookup returned the decoy value.
    """
    tree = ast.parse(fetch_src)
    failures = []
    module_values = {}
    for stmt in tree.body:
        if isinstance(stmt, ast.Assign) and len(stmt.targets) == 1 and isinstance(stmt.targets[0], ast.Name):
            try:
                module_values[stmt.targets[0].id] = ast_value(stmt.value, None)
            except Exception:  # noqa: BLE001
                pass
        elif isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name) and stmt.value is not None:
            try:
                module_values[stmt.target.id] = ast_value(stmt.value, None)
            except Exception:  # noqa: BLE001
                pass
    for fn in [n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]:
        params = {a.arg for a in fn.args.args + fn.args.kwonlyargs}
        if fn.args.vararg:
            params.add(fn.args.vararg.arg)
        if fn.args.kwarg:
            params.add(fn.args.kwarg.arg)
        local_nodes = {}
        for node in ast.walk(fn):
            if isinstance(node, (ast.Assign, ast.AnnAssign)):
                targets = node.targets if isinstance(node, ast.Assign) else [node.target]
                val = node.value
                for target in targets:
                    if isinstance(target, ast.Name):
                        local_nodes[target.id] = val
            elif isinstance(node, (ast.For, ast.AsyncFor)):
                if isinstance(node.target, ast.Name):
                    local_nodes[node.target.id] = None
            elif isinstance(node, ast.NamedExpr) and isinstance(node.target, ast.Name):
                local_nodes[node.target.id] = node.value
        local_values = {}

        def resolve_local(key, seen=None):
            seen = seen or set()
            if key in seen:
                return None
            if key in local_values:
                return local_values[key]
            seen.add(key)
            val_node = local_nodes.get(key)
            val = None
            if val_node is not None:
                try:
                    val = ast_value(val_node, None)
                except Exception:  # noqa: BLE001
                    try:
                        if isinstance(val_node, ast.Name) and val_node.id in local_nodes:
                            val = resolve_local(val_node.id, seen)
                        elif isinstance(val_node, ast.BinOp):
                            left = resolve_local(val_node.left.id, seen) if isinstance(val_node.left, ast.Name) else ast_value(val_node.left, None)
                            right = resolve_local(val_node.right.id, seen) if isinstance(val_node.right, ast.Name) else ast_value(val_node.right, None)
                            if left is not None and right is not None:
                                if isinstance(val_node.op, ast.Add):
                                    val = left + right
                                elif isinstance(val_node.op, ast.Sub):
                                    val = left - right
                                elif isinstance(val_node.op, ast.Mult):
                                    val = left * right
                                elif isinstance(val_node.op, ast.Div):
                                    val = left / right
                    except Exception:  # noqa: BLE001
                        val = None
            local_values[key] = val
            return val

        for key in local_nodes:
            resolve_local(key)
        for node in ast.walk(fn):
            if not isinstance(node, ast.Compare):
                continue
            texts = [ast.unparse(node.left)] + [ast.unparse(c) for c in node.comparators]
            if not any("cloud_cover" in t for t in texts):
                continue
            for expr_node in [node.left] + list(node.comparators):
                if "cloud_cover" in ast.unparse(expr_node):
                    continue
                for nm in [x for x in ast.walk(expr_node) if isinstance(x, ast.Name)]:
                    if nm.id in local_nodes or nm.id in params:
                        val = local_values.get(nm.id)
                        how = ast.unparse(local_nodes.get(nm.id)) if local_nodes.get(nm.id) is not None else ("parameter" if nm.id in params else "local")
                        failures.append(
                            f'aliased threshold local {nm.id}={fmt_num(val) if val is not None else "unknown"} '
                            f'feeds comparator {ast.unparse(expr_node)!r} (from {how}) at line {getattr(node, "lineno", "?")} '
                            f'in {fn.name}; expected="only module-level {name}"'
                        )
    return failures


def probe_live_filter(module):
    """Run the live stac_check filter on one 25 percent cloud probe scene."""
    original = module.http_json
    calls = []
    probe = {
        "features": [{
            "id": "probe-cloud-25",
            "properties": {"datetime": "2026-01-01T00:00:00Z", "eo:cloud_cover": 25, "platform": "probe"},
        }],
        "numberMatched": 1,
        "links": [],
    }

    def fake_http_json(url, body=None):
        calls.append(url)
        return probe

    module.http_json = fake_http_json
    try:
        result = module.stac_check(0.0, 0.0, "2026-01-01", "2026-01-31")
    finally:
        module.http_json = original
    total = result.get("scenes_in_window") if isinstance(result, dict) else None
    clear = result.get("scenes_under_30pct_cloud") if isinstance(result, dict) else None
    lowest = result.get("lowest_cloud_scene") if isinstance(result, dict) else None
    if total != 1 or clear != 1 or not isinstance(lowest, dict) or lowest.get("id") != "probe-cloud-25":
        return (
            f'live filter probe expected="one 25 percent cloud probe scene accepted under the 30 percent threshold with 1 clear scene; '
            f'a shadowed 20 percent filter rejects it" '
            f'actual="scenes_in_window={total}, scenes_under_30pct_cloud={clear}, lowest_cloud_scene={lowest!r}" '
            f'probe scenes=1'
        )
    return None


def live_cloud_count_filter(fetch_src, module):
    """Return (found, unresolved, where) for the cloud filter in stac_check's clear list."""
    tree = ast.parse(fetch_src)
    stac = next((n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == "stac_check"), None)
    if stac is None:
        return [], [("stac_check", "function stac_check not found")], "stac_check"
    clear_comp = None
    for node in ast.walk(stac):
        if not isinstance(node, ast.Assign):
            continue
        if any(isinstance(t, ast.Name) and t.id == "clear" for t in node.targets):
            if isinstance(node.value, ast.ListComp):
                clear_comp = node.value
                break
    if clear_comp is None:
        return [], [("clear = [...]", "live count list comprehension 'clear' not found in stac_check")], "stac_check.clear"
    nodes = []
    for gen in clear_comp.generators:
        for cond in gen.ifs:
            nodes.extend(n for n in ast.walk(cond) if isinstance(n, ast.Compare))
    if not nodes:
        return [], [("clear = [...]", "clear list comprehension has no comparison condition")], "stac_check.clear"
    found, unresolved = _cloud_comparisons(nodes, module)
    if not found and not unresolved:
        unresolved.append(("clear = [...]", "clear list comprehension has no cloud_cover comparison"))
    return found, unresolved, "stac_check.clear"


NUMBER_WORDS = {
    "zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
    "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12,
    "thirteen": 13, "fourteen": 14, "fifteen": 15, "sixteen": 16,
    "seventeen": 17, "eighteen": 18, "nineteen": 19, "twenty": 20,
    "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70,
    "eighty": 80, "ninety": 90, "hundred": 100,
}
NUMBER_WORD_RE = re.compile(r"\b(" + "|".join(NUMBER_WORDS) + r")\b", re.I)


def normalize_number_words(text):
    """Replace number words with digits before matching prose constants."""
    return NUMBER_WORD_RE.sub(lambda m: str(NUMBER_WORDS[m.group(1).lower()]), str(text or ""))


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

    text = normalize_number_words(text)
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
    try:
        mod_value, mod_problems = module_constant_analysis(fetch_src)
    except SyntaxError as e:
        mod_value, mod_problems = None, [f'fetch script expected="valid Python" actual="syntax error: {e}"']
    failures.extend(f"fetch filter threshold {p}" for p in mod_problems)
    if mod_value is not None and isinstance(mod_value, (int, float)) and not isinstance(mod_value, bool):
        if mod_value != fpc.CLOUD_COVER_THRESHOLD_PCT:
            failures.append(
                f'fetch filter threshold expected="module-level CLOUD_COVER_THRESHOLD_PCT={fmt_num(fpc.CLOUD_COVER_THRESHOLD_PCT)}" '
                f'actual="module-level constant {fmt_num(mod_value)}"'
            )
        if mod_value != expected["cloud_cover_threshold_pct"]:
            failures.append(
                f'fetch filter threshold expected="data/physical_checks.json cloud_cover_threshold_pct={fmt_num(expected["cloud_cover_threshold_pct"])}" '
                f'actual="module-level constant {fmt_num(mod_value)}"'
            )
    try:
        failures.extend(local_comparison_failures(fetch_src))
    except SyntaxError as e:
        failures.append(f'fetch filter local analysis expected="valid Python" actual="syntax error: {e}"')
    probe_fail = probe_live_filter(fpc)
    if probe_fail:
        failures.append(probe_fail)
    filters, unresolved = cloud_cover_filters(fetch_src, fpc)
    if not filters and not unresolved:
        failures.append(
            'fetch filter expected="a cloud_cover comparison with CLOUD_COVER_THRESHOLD_PCT" actual="no cloud_cover threshold comparison found"'
        )
    for expr, why in unresolved:
        failures.append(
            f'fetch filter comparison value expected="a resolvable cloud_cover comparator" actual="unresolved {why} (comparison {expr})"'
        )
    app_src = (ROOT / "app.js").read_text(encoding="utf-8")
    method_early = str(checks.get("method") or "")
    under_wording = bool(re.search(r"cloud\s+cover\s+under\b", app_src + "\n" + method_early, re.I))
    op_expect = "strict Lt because display wording says cloud cover under the threshold" if under_wording else "Lt"
    for op_name, value, expr in filters:
        if value != fpc.CLOUD_COVER_THRESHOLD_PCT:
            failures.append(
                f'fetch filter comparison value expected={fpc.CLOUD_COVER_THRESHOLD_PCT} actual={fmt_num(value)} '
                f'(comparison {expr})'
            )
        if op_name != "Lt":
            failures.append(
                f'fetch filter operator expected="{op_expect}" actual="{expr}"'
            )
    live_found, live_unresolved, live_where = live_cloud_count_filter(fetch_src, fpc)
    if not live_found:
        for expr, why in live_unresolved:
            failures.append(
                f'live count expression expected="cloud_cover comparison using the resolved threshold" actual="unresolved {why} (at {live_where}, {expr})"'
            )
    for op_name, value, expr in live_found:
        if value != fpc.CLOUD_COVER_THRESHOLD_PCT:
            failures.append(
                f'live count expression expected="resolved cloud cover threshold {fpc.CLOUD_COVER_THRESHOLD_PCT}" '
                f'actual={fmt_num(value)} (at {live_where}, comparison {expr})'
            )
        if op_name != "Lt":
            failures.append(
                f'live count expression expected="strict Lt because threshold is excluded at the boundary" actual="{expr}" (at {live_where})'
            )
    method_text = str(checks.get("method") or "")
    for kind, exp, act, snippet in contradictory_numbers(
        method_text, fpc.CLOUD_COVER_THRESHOLD_PCT, fpc.NOMINAL_REVISIT_DAYS
    ):
        failures.append(
            f'data/physical_checks.json method expected="{kind} {fmt_num(exp)}" '
            f'actual="{fmt_num(act)} in {snippet!r}"'
        )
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
        "fetch script, data/physical_checks.json method and app.js wording agree; live filter probe scenes=1 (25% cloud accepted at 30%, rejected at shadowed 20%))"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
