"""Class 2: rank formula prose weights are not compared with compute()."""
import sys
import check_audit_pass6 as p6


def static():
    dst, _td = p6.copy_repo()
    p6.mutate(
        dst / "scripts" / "provenance_derived.py",
        "\n\ndef resolve_path(doc, path):",
        "\nRANK_FORMULA = RANK_FORMULA.replace('0.45 x recency', '0.35 x recency')\n\n\ndef resolve_path(doc, path):",
    )
    prov_path = dst / "data" / "provenance.json"
    prov = p6.load_json(prov_path)
    for entry in prov["derived"].values():
        if entry.get("rounding") == "2dp" and "rank score =" in str(entry.get("formula")):
            entry["formula"] = entry["formula"].replace("0.45 x recency", "0.35 x recency")
    p6.save_json(prov_path, prov)
    code, text = p6.run([sys.executable, "scripts/check_provenance.py", "--derived-only"], dst, env=p6.NO_BROWSER_ENV, timeout=60)
    return [p6.record(
        "rank formula prose weight changed 0.45 to 0.35 and stored formulas patched",
        "check_provenance.py --derived-only with RANK_FORMULA 0.45 x recency changed to 0.35 x recency",
        code, text, ["[bad derived]", "[derived formula]"],
    )]
