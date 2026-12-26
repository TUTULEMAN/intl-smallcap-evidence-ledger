"""Class 22: Ibstock E40 leaves the share-base difference unexplained."""
import check_audit_pass6 as p6


OLD_NOTE = (
    "Annual Report 2025 PDF p.114 (printed p.112) substantial shareholdings; p.160 share capital; "
    "p.175 total dividend and stated market capitalisation. Disclosed share counts do not reconcile "
    "with the stated percentages or with the stated £544.8m closing market cap (409,631,594 shares "
    "x 140p = £573.5m derived). Free float not checked."
)


def _attack():
    dst, _td = p6.copy_repo()
    path = dst / "data" / "evidence.json"
    data = p6.load_json(path)
    row = next(r for r in data["rows"] if r["id"] == "E40")
    row["confidence_note"] = OLD_NOTE
    row.pop("share_base", None)
    row.pop("holders", None)
    p6.save_json(path, data)
    code, text = p6.run([p6.sys.executable, "scripts/validate_data.py"], dst, timeout=120)
    return p6.record(
        "Ibstock E40 omits the source share base and unexplained market cap gap",
        "validate_data.py with E40 confidence_note restored to pass 7 text and share base fields removed",
        code, text, "[honesty 22]",
    )


def static():
    return [_attack()]
