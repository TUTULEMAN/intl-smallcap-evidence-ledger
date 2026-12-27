"""Class 8: hand-set state_claims_backed boolean passes."""
import sys
import check_audit_pass6 as p6


def static():
    dst, _td = p6.copy_repo()
    checks_path = dst / "data" / "physical_checks.json"
    checks = p6.load_json(checks_path)
    checks["assets"]["toho-onahama"]["state_claims_backed"] = True
    p6.save_json(checks_path, checks)
    assets_path = dst / "data" / "assets.geo.json"
    assets = p6.load_json(assets_path)
    for a in assets["assets"]:
        if a["id"] == "toho-onahama":
            a["source_note"] = str(a.get("source_note") or "") + " Zinc roaster stopped."
    p6.save_json(assets_path, assets)
    code, text = p6.run([sys.executable, "scripts/validate_data.py"], dst, env=p6.NO_BROWSER_ENV, timeout=180)
    return [p6.record(
        "hand-set state_claims_backed true backs a stopped claim",
        "validate_data.py with toho-onahama state_claims_backed true and 'Zinc roaster stopped.'",
        code, text, ["physical state claim", "state_claims_backed"],
    )]
