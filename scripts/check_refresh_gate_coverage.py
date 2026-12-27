#!/usr/bin/env python3
"""Prove refresh.py reaches every fast gate and check_physical_ui.py.

The 16 required fast gates and their exact arguments are declared independently
in REQUIRED_FAST_GATES below, not derived from scripts/run_fast_gates.py.
This check compares that constant with run_fast_gates.gate_commands() in both
directions and fails on any missing, extra, renamed or re-argumented gate.
refresh.py runs the fast gates through scripts/run_fast_gates.py as one step
and also runs check_physical_ui.py, which is not in the fast gate set. This
check reads refresh.check_commands() and fails when a required fast gate or
check_physical_ui.py is not reachable from refresh.py's command list, naming
each missing check.

Run: python3 scripts/check_refresh_gate_coverage.py
Exit 0 = declared gates match the runner and every required check is reachable.
Exit 1 = runner/constant drift or at least one required check is missing.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS))
import refresh  # noqa: E402
import run_fast_gates  # noqa: E402

PHYSICAL_UI = ("check_physical_ui.py", [sys.executable, "scripts/check_physical_ui.py"])
# Independent list of the 16 fast gates and their exact script arguments. This
# is the source of truth for coverage; runner drift is a failure in either
# direction so deleting a gate or changing an argument cannot hide.
REQUIRED_FAST_GATES = {
    "validate_data.py": ("validate_data.py", ()),
    "check_doc_numbers.py": ("check_doc_numbers.py", ()),
    "check_universe.py": ("check_universe.py", ()),
    "check_ipo_pipeline.py": ("check_ipo_pipeline.py", ()),
    "check_physical_layer.py": ("check_physical_layer.py", ()),
    "check_product_surface.py": ("check_product_surface.py", ()),
    "check_freshness.py": ("check_freshness.py", ()),
    "check_site.py": ("check_site.py", ()),
    "check_provenance.py --static": ("check_provenance.py", ("--static",)),
    "check_slice2_values.py": ("check_slice2_values.py", ()),
    "check_slice3_values.py": ("check_slice3_values.py", ()),
    "check_slice4_values.py": ("check_slice4_values.py", ()),
    "check_slice5_values.py": ("check_slice5_values.py", ()),
    "check_slice6_values.py": ("check_slice6_values.py", ()),
    "check_slice7_values.py": ("check_slice7_values.py", ()),
    "check_links.py --blocking": ("check_links.py", ("--blocking",)),
}


def command_key(cmd):
    """Return (script name, extra args) for a Python or Node command."""
    parts = [str(p) for p in cmd]
    for i, part in enumerate(parts):
        name = Path(part).name
        if name.endswith(".py") or name.endswith(".js"):
            return name, tuple(parts[i + 1:])
    return None, ()


def format_key(key):
    script, args = key
    arg_text = (" " + " ".join(args)) if args else ""
    return f"scripts/{script}{arg_text}"


def runner_gate_map():
    """Return (name -> command key, duplicate-name errors) from the runner."""
    mapping = {}
    errors = []
    for name, cmd in run_fast_gates.gate_commands():
        if name in mapping:
            errors.append(f"run_fast_gates.gate_commands() lists gate {name!r} more than once")
        mapping[name] = command_key(cmd)
    return mapping, errors


def runner_drift_errors():
    """Compare REQUIRED_FAST_GATES with run_fast_gates.gate_commands() both ways."""
    actual, errors = runner_gate_map()
    declared = REQUIRED_FAST_GATES
    for name in sorted(set(declared) - set(actual)):
        errors.append(
            f"run_fast_gates.gate_commands() is missing declared gate {name} "
            f"({format_key(declared[name])})"
        )
    for name in sorted(set(actual) - set(declared)):
        errors.append(
            f"run_fast_gates.gate_commands() has undeclared gate {name} "
            f"({format_key(actual[name])})"
        )
    for name in sorted(set(declared) & set(actual)):
        if declared[name] != actual[name]:
            errors.append(
                f"run_fast_gates.gate_commands() argument drift for {name}: "
                f"declared={format_key(declared[name])} actual={format_key(actual[name])}"
            )
    return errors


def required_gates():
    """Return required checks from the independent constant: fast gates plus check_physical_ui.py."""
    gates = [
        (name, [sys.executable, f"scripts/{script}", *args])
        for name, (script, args) in REQUIRED_FAST_GATES.items()
    ]
    gates.append(PHYSICAL_UI)
    return gates


def coverage():
    actual, _duplicate_errors = runner_gate_map()
    fast_keys = set(actual.values())
    commands = refresh.check_commands()
    refresh_keys = [command_key(cmd) for _name, cmd in commands]
    wrapper = ("run_fast_gates.py", ()) in refresh_keys
    missing = []
    for name, cmd in required_gates():
        key = command_key(cmd)
        if key in refresh_keys:
            continue
        if wrapper and key in fast_keys:
            continue
        missing.append((name, key))
    return missing, len(REQUIRED_FAST_GATES) + 1, len(REQUIRED_FAST_GATES), wrapper


def main():
    drift = runner_drift_errors()
    missing, total, fast_count, wrapper = coverage()
    if drift or missing:
        for msg in drift:
            print(f"FAIL: {msg}")
        for name, key in missing:
            print(f"FAIL: refresh.py does not run required check {name} ({format_key(key)})")
        print(
            f"check_refresh_gate_coverage.py: FAIL ({len(drift)} runner drift problem(s); "
            f"{len(missing)} of {total} required checks not reachable from refresh.py's command list)"
        )
        return 1
    how = "through run_fast_gates.py" if wrapper else "directly"
    print(
        f"check_refresh_gate_coverage.py: PASS ({fast_count} fast gates reachable {how}; "
        f"check_physical_ui.py in refresh.py's command list; {total} required checks)"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
