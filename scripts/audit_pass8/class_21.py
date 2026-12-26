"""Class 21: Ibstock E39 confidence note omits contradictory annual report lines."""
import check_audit_pass6 as p6


OLD_NOTE = (
    "Annual Report 2025 PDF fetched from ibstockplc.com and checked; audited income statement "
    "PDF p.126 (printed p.124) reports PBT £0.896m and basic EPS 0.8p, while narrative PDF p.33 "
    "shows £6.9m and highlights PDF p.3 shows £1m with EPS 0.8p; the row uses the audited income "
    "statement. Shares in issue PDF p.160 (printed p.158). Premium listing on the London Stock "
    "Exchange PDF p.131; the coverage doc lists no ticker trap for Ibstock."
)


def _attack():
    dst, _td = p6.copy_repo()
    path = dst / "data" / "evidence.json"
    data = p6.load_json(path)
    row = next(r for r in data["rows"] if r["id"] == "E39")
    row["confidence_note"] = OLD_NOTE
    p6.save_json(path, data)
    code, text = p6.run([p6.sys.executable, "scripts/validate_data.py"], dst, timeout=120)
    return p6.record(
        "Ibstock E39 omits p.31, p.32 and p.33 contradiction lines and exact audited figure set",
        "validate_data.py with E39 confidence_note restored to the pass 7 text",
        code, text, "[honesty 21]",
    )


def static():
    return [_attack()]
