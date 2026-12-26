"""Class 1: formula condition hidden in method text."""
import sys
import check_audit_pass6 as p6

ATTACK = "count of entries in evidence rows; method excludes rows filed after 2026-11-01"


def static():
    dst, _td = p6.copy_repo()
    p6.mutate(
        dst / "scripts" / "provenance_derived.py",
        '"count of entries in evidence rows")',
        f'"{ATTACK}")',
    )
    prov_path = dst / "data" / "provenance.json"
    prov = p6.load_json(prov_path)
    prov["derived"]["rows.length"]["formula"] = ATTACK
    p6.save_json(prov_path, prov)
    code, text = p6.run([sys.executable, "scripts/check_provenance.py", "--derived-only"], dst, env=p6.NO_BROWSER_ENV, timeout=60)
    return [p6.record(
        "formula hides an extra condition and date in method text",
        "check_provenance.py --derived-only with formula 'count of entries in evidence rows; method excludes rows filed after 2026-11-01'",
        code, text, ["[bad derived]", "[derived formula]"],
    )]
