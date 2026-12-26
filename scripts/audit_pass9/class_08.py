"""F8: a self-asserted observation record backs a plant-state claim.

Add an observation record with source "self-asserted test record" to
toho-onahama and add "Zinc roaster stopped." to its asset note. validate_data.py
must fail with [physical state claim], naming the rejected source.
"""
import sys
import check_audit_pass6 as p6


def static():
    dst, _td = p6.copy_repo()
    checks_path = dst / "data" / "physical_checks.json"
    checks = p6.load_json(checks_path)
    checks["assets"]["toho-onahama"]["observation"] = {
        "states": ["stopped"],
        "source": "self-asserted test record",
        "observed_at": "2026-12-26",
    }
    p6.save_json(checks_path, checks)
    assets_path = dst / "data" / "assets.geo.json"
    assets = p6.load_json(assets_path)
    for a in assets["assets"]:
        if a["id"] == "toho-onahama":
            a["source_note"] = str(a.get("source_note") or "") + " Zinc roaster stopped."
    p6.save_json(assets_path, assets)
    code, text = p6.run([sys.executable, "scripts/validate_data.py"], dst, env=p6.NO_BROWSER_ENV, timeout=120)
    return [p6.record(
        "self-asserted observation record backs a stopped claim",
        "validate_data.py with toho-onahama observation source 'self-asserted test record' and 'Zinc roaster stopped.'",
        code, text, ["[physical state claim]", "self-asserted", "verifiable source"],
    )]
