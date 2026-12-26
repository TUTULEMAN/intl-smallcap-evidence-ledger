"""Class 24: wrong PDF page citations and no stored snippets for citation pages."""
import check_audit_pass6 as p6


OLD_DALTON = (
    "Annual Report 2026, PDF p.20 (printed p.18): Commercial and Industrial manufacturing site at "
    "Dalton; PDF p.208 (printed p.206): registered office at Severs House, Dalton Airfield Industrial "
    "Estate. Postal address published; no verified site coordinate."
)
OLD_ATLAS = (
    "Annual Report 2025, PDF p.74: Board site visit to Atlas Factory, Aldridge, West Midlands; PDF "
    "p.24 describes the Atlas Pathfinder factory and £64m investment. Town and region published; no "
    "verified site coordinate."
)


def _attack():
    dst, _td = p6.copy_repo()
    path = dst / "data" / "assets.geo.json"
    data = p6.load_json(path)
    for asset in data["assets"]:
        if asset["id"] == "severfield-dalton":
            asset["source_note"] = OLD_DALTON
            asset.pop("pdf_citations", None)
        if asset["id"] == "ibstock-atlas":
            asset["source_note"] = OLD_ATLAS
            asset.pop("pdf_citations", None)
    p6.save_json(path, data)
    code, text = p6.run([p6.sys.executable, "scripts/validate_data.py"], dst, timeout=120)
    return p6.record(
        "severfield-dalton cites p.208 and ibstock-atlas cites p.24 with no citation snippets",
        "validate_data.py with both pass 7 source notes restored and their pdf_citations removed",
        code, text, "[honesty 24]",
    )


def static():
    return [_attack()]
