#!/usr/bin/env python3
"""Prove refresh.py reaches every fast gate and check_physical_ui.py.

The 16 blocking gates live in scripts/run_fast_gates.py gate_commands().
refresh.py runs them through scripts/run_fast_gates.py as one step and also
runs check_physical_ui.py, which is not in the fast gate set. This check reads
refresh.check_commands() and fails when a fast gate or check_physical_ui.py is
not reachable from refresh.py's command list, naming each missing check.

Run: python3 scripts/check_refresh_gate_coverage.py
Exit 0 = every required check is reachable. Exit 1 = at least one is missing.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS))
import refresh  # noqa: E402
import run_fast_gates  # noqa: E402

PHYSICAL_UI = ("check_physical_ui.py", [sys.executable, "scripts/check_physical_ui.py"])


def command_key(cmd):
    """Return (script name, extra args) for a Python or Node command."""
    parts = [str(p) for p in cmd]
    for i, part in enumerate(parts):
        name = Path(part).name
        if name.endswith(".py") or name.endswith(".js"):
            return name, tuple(parts[i + 1:])
    return None, ()


def required_gates():
    """Return the required checks: every fast gate plus check_physical_ui.py."""
    gates = list(run_fast_gates.gate_commands())
    gates.append(PHYSICAL_UI)
    return gates


def coverage():
    gates = run_fast_gates.gate_commands()
    fast_keys = {command_key(cmd) for _name, cmd in gates}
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
    return missing, len(gates) + 1, len(fast_keys), wrapper


def main():
    missing, total, fast_count, wrapper = coverage()
    if missing:
        for name, key in missing:
            script, args = key
            arg_text = (" " + " ".join(args)) if args else ""
            print(f"FAIL: refresh.py does not run required check {name} (scripts/{script}{arg_text})")
        print(
            f"check_refresh_gate_coverage.py: FAIL ({len(missing)} of {total} required checks "
            "not reachable from refresh.py's command list)"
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
