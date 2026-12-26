"""Class 11: deleting one saved string binding still passes static provenance."""
import sys
import check_audit_pass6 as p6


def static():
    dst, _td = p6.copy_repo()
    fixture_path = dst / "tests" / "fixtures" / "dom_snapshot.json"
    fixture = p6.load_json(fixture_path)
    bindings = fixture.get("stringBindings", [])
    kept = [b for b in bindings if b.get("field") != "rows[0].event_type"]
    if len(kept) == len(bindings):
        raise RuntimeError("fixture has no rows[0].event_type binding to delete")
    fixture["stringBindings"] = kept
    p6.save_json(fixture_path, fixture)
    code, text = p6.run([sys.executable, "scripts/check_provenance.py", "--static"], dst, env=p6.NO_BROWSER_ENV, timeout=60)
    return [p6.record(
        "deleting rows[0].event_type binding still passes",
        f"check_provenance.py --static with rows[0].event_type deleted from the DOM snapshot ({len(kept)} bindings left)",
        code, text, "string binding",
    )]
