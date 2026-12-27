#!/usr/bin/env python3
"""Run the fast gate set. The same command is used by people and by GitHub Actions.

Gates, in order:
  * scripts/validate_data.py
  * scripts/check_doc_numbers.py
  * scripts/check_universe.py
  * scripts/check_ipo_pipeline.py
  * scripts/check_physical_layer.py
  * scripts/check_product_surface.py
  * scripts/check_freshness.py
  * scripts/check_site.py
  * scripts/check_provenance.py --static
  * every scripts/check_slice*_values.py (sorted)
  * scripts/check_links.py --blocking

Every gate runs and every gate blocks: there is no continue-on-error and no gate
is skipped when an earlier one fails. Each gate's own output is printed in full.
At the end a summary lists each gate's exit code and repeats the failing gate's
own FAIL line. When GITHUB_STEP_SUMMARY is set, the same summary is written there
as markdown. The slow network lane (scripts/check_links.py --slow) is not part
of this set.

Exit 0 = every gate exited 0. Exit 1 = at least one gate failed.
"""
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def gate_commands():
    py = sys.executable
    gates = [
        ("validate_data.py", [py, "scripts/validate_data.py"]),
        ("check_doc_numbers.py", [py, "scripts/check_doc_numbers.py"]),
        ("check_universe.py", [py, "scripts/check_universe.py"]),
        ("check_ipo_pipeline.py", [py, "scripts/check_ipo_pipeline.py"]),
        ("check_physical_layer.py", [py, "scripts/check_physical_layer.py"]),
        ("check_product_surface.py", [py, "scripts/check_product_surface.py"]),
        ("check_freshness.py", [py, "scripts/check_freshness.py"]),
        ("check_site.py", [py, "scripts/check_site.py"]),
        ("check_provenance.py --static", [py, "scripts/check_provenance.py", "--static"]),
    ]
    slices = sorted((ROOT / "scripts").glob("check_slice*_values.py"), key=lambda p: p.name)
    if not slices:
        raise RuntimeError("no scripts/check_slice*_values.py files found")
    for path in slices:
        gates.append((path.name, [py, f"scripts/{path.name}"]))
    gates.append(("check_links.py --blocking", [py, "scripts/check_links.py", "--blocking"]))
    return gates


def failing_line(output):
    """Return the gate's own failing line, or a clear fallback if it printed none."""
    lines = [ln.strip() for ln in output.splitlines() if ln.strip()]
    hits = [ln for ln in lines if re.search(r"(^|\s)FAIL(\s|:|$)|FAIL \[", ln)]
    if hits:
        return hits[0]
    if lines:
        return lines[-1]
    return "(gate printed no output)"


def main():
    try:
        gates = gate_commands()
    except Exception as e:  # noqa: BLE001
        print(f"run_fast_gates.py: FAIL (cannot build gate list: {e})")
        return 1
    env = os.environ.copy()
    env.setdefault("PYTHONIOENCODING", "utf-8")
    results = []
    for name, cmd in gates:
        print(f"=== GATE {name} ===", flush=True)
        p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, env=env)
        output = (p.stdout or "") + (p.stderr or "")
        if output:
            sys.stdout.write(output)
            if not output.endswith("\n"):
                sys.stdout.write("\n")
        sys.stdout.flush()
        line = failing_line(output) if p.returncode != 0 else ""
        results.append({"name": name, "code": p.returncode, "line": line})
        print(f"=== EXIT {p.returncode} {name} ===", flush=True)
    failed = [r for r in results if r["code"] != 0]
    summary = []
    summary.append("Fast gates summary")
    for r in results:
        summary.append(f"  {'PASS' if r['code'] == 0 else 'FAIL'}  exit={r['code']}  {r['name']}")
    if failed:
        summary.append(f"Failing gate: {failed[0]['name']} (exit {failed[0]['code']})")
        summary.append(f"Failing line: {failed[0]['line']}")
        for r in failed[1:]:
            summary.append(f"Failing gate: {r['name']} (exit {r['code']})")
            summary.append(f"Failing line: {r['line']}")
    print("")
    print("\n".join(summary))
    if failed:
        print(f"run_fast_gates.py: FAIL ({len(failed)} of {len(results)} gates failed)")
    else:
        print(f"run_fast_gates.py: PASS (all {len(results)} gates passed)")
    md = ["## Fast gates", "", "| Gate | Exit | Result |", "| --- | --- | --- |"]
    for r in results:
        md.append(f"| `{r['name']}` | {r['code']} | {'PASS' if r['code'] == 0 else 'FAIL'} |")
    md.append("")
    if failed:
        md.append(f"**Result: FAIL** ({len(failed)} of {len(results)} gates failed)")
        md.append("")
        for r in failed:
            md.append(f"Failing gate: `{r['name']}` (exit {r['code']})")
            md.append("")
            md.append("```text")
            md.append(r["line"])
            md.append("```")
            md.append("")
    else:
        md.append(f"**Result: PASS** (all {len(results)} gates passed)")
        md.append("")
    step_summary = env.get("GITHUB_STEP_SUMMARY")
    if step_summary:
        try:
            with open(step_summary, "a", encoding="utf-8") as f:
                f.write("\n".join(md) + "\n")
        except Exception as e:  # noqa: BLE001
            print(f"run_fast_gates.py: WARN could not write GITHUB_STEP_SUMMARY: {e}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
