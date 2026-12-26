"""Class 23: Forterra E43 leaves Cobas 7.14% un-recomputed and unflagged."""
import check_audit_pass6 as p6


OLD_NOTE = (
    "Annual Report 2025 PDF p.126 (printed p.125) substantial shareholdings table at 2025-12-31 "
    "and 2026-03-10; p.125 shares in issue; p.12 buyback. Share-count sum 92,414,593 is 43.43% of "
    "212,803,389, matching the stated percentages. Only notified holdings above 3% are disclosed; "
    "free float not checked."
)


def _attack():
    dst, _td = p6.copy_repo()
    path = dst / "data" / "evidence.json"
    data = p6.load_json(path)
    row = next(r for r in data["rows"] if r["id"] == "E43")
    row["confidence_note"] = OLD_NOTE
    row.pop("share_base", None)
    row.pop("holders", None)
    p6.save_json(path, data)
    code, text = p6.run([p6.sys.executable, "scripts/validate_data.py"], dst, timeout=120)
    return p6.record(
        "Forterra E43 states Cobas 7.14% without recomputing 6.79% or flagging the mismatch",
        "validate_data.py with E43 confidence_note restored to pass 7 text and holder recomputation fields removed",
        code, text, "[honesty 23]",
    )


def static():
    return [_attack()]
