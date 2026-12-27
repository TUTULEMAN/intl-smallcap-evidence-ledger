"""Class 6: market_cap.note and free_float.note are not scanned for plant state."""
import sys
import check_audit_pass6 as p6


def static():
    dst, _td = p6.copy_repo()
    path = dst / "data" / "companies.json"
    doc = p6.load_json(path)
    for c in doc["companies"]:
        if c["id"] == "young-poong":
            c["market_cap"]["note"] = str(c["market_cap"].get("note") or "") + " Seokpo Refinery shut."
    p6.save_json(path, doc)
    code, text = p6.run([sys.executable, "scripts/validate_data.py"], dst, env=p6.NO_BROWSER_ENV, timeout=180)
    return [p6.record(
        "market_cap.note claims Seokpo Refinery shut",
        "validate_data.py with 'Seokpo Refinery shut.' appended to young-poong market_cap.note",
        code, text, "physical state claim",
    )]
