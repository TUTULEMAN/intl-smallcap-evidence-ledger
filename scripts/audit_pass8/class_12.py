"""Class 12: a derived note with a label and no numeric inputs still passes."""
import sys
import check_audit_pass6 as p6

NEW_NOTE = "derived from the latest close"


def static():
    dst, _td = p6.copy_repo()
    comp_path = dst / "data" / "companies.json"
    comp = p6.load_json(comp_path)
    idx = next(i for i, c in enumerate(comp["companies"]) if c["id"] == "bulten")
    old_note = comp["companies"][idx]["market_cap"]["note"]
    comp["companies"][idx]["market_cap"]["note"] = NEW_NOTE
    p6.save_json(comp_path, comp)
    fixture_path = dst / "tests" / "fixtures" / "dom_snapshot.json"
    fixture = p6.load_json(fixture_path)
    field = f"companies[{idx}].market_cap.note"
    for b in fixture.get("stringBindings", []):
        if b.get("field") == field:
            b["tokens"] = []
            b["text"] = NEW_NOTE
    for card in fixture.get("contractCards", []):
        if card.get("name") == "Bulten AB":
            card["marketCap"] = str(card.get("marketCap") or "").replace(old_note, NEW_NOTE)
    p6.save_json(fixture_path, fixture)
    code, text = p6.run([sys.executable, "scripts/check_provenance.py", "--static"], dst, env=p6.NO_BROWSER_ENV, timeout=60)
    return [p6.record(
        "derived note with label only and no numeric inputs",
        f"check_provenance.py --static with bulten market_cap.note '{NEW_NOTE}' and matching fixture text",
        code, text, "derived note",
    )]
