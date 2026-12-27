"""Class 9: NON_PLANT_PHRASES exempts expanded ... under a plan."""
import sys
import check_audit_pass6 as p6


def static():
    dst, _td = p6.copy_repo()
    path = dst / "data" / "companies.json"
    doc = p6.load_json(path)
    for c in doc["companies"]:
        if c["id"] == "young-poong":
            c["thesis"] = str(c.get("thesis") or "") + " Seokpo Refinery expanded capacity under a plan."
    p6.save_json(path, doc)
    code, text = p6.run([sys.executable, "scripts/validate_data.py"], dst, env=p6.NO_BROWSER_ENV, timeout=180)
    return [p6.record(
        "expanded capacity under a plan is wrongly exempted",
        "validate_data.py with 'Seokpo Refinery expanded capacity under a plan.' appended to young-poong thesis",
        code, text, "physical state claim",
    )]
