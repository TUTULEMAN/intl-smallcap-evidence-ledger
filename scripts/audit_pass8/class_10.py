"""Class 10: word-only string bindings use containment and accept negation or extra words."""
import sys
import check_audit_pass6 as p6


def _attack(prefix, suffix, label, desc):
    dst, _td = p6.copy_repo()
    fixture_path = dst / "tests" / "fixtures" / "dom_snapshot.json"
    fixture = p6.load_json(fixture_path)
    changed = False
    for b in fixture.get("stringBindings", []):
        if b.get("field") == "rows[0].event_type" and b.get("tokens") == []:
            b["text"] = prefix + str(b.get("text") or "") + suffix
            changed = True
            break
    if not changed:
        raise RuntimeError("fixture has no word-only binding for rows[0].event_type")
    p6.save_json(fixture_path, fixture)
    code, text = p6.run([sys.executable, "scripts/check_provenance.py", "--static"], dst, env=p6.NO_BROWSER_ENV, timeout=60)
    return p6.record(label, desc, code, text, "string binding")


def static():
    return [
        _attack(
            "No ", "", "leading negation passes word-only containment",
            "check_provenance.py --static with rendered rows[0].event_type text 'No Buyback resolution and cancellation' and tokens []",
        ),
        _attack(
            "", " cancelled", "extra words pass word-only containment",
            "check_provenance.py --static with rendered rows[0].event_type text 'Buyback resolution and cancellation cancelled' and tokens []",
        ),
    ]
