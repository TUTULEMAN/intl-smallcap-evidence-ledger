"""Class 7: plant-state regex misses paused, idled, offline, restarted, demothballed."""
import sys
import check_audit_pass6 as p6

WORDS = ["paused", "idled", "offline", "restarted", "demothballed"]


def static():
    out = []
    for word in WORDS:
        dst, _td = p6.copy_repo()
        path = dst / "data" / "assets.geo.json"
        doc = p6.load_json(path)
        for a in doc["assets"]:
            if a["id"] == "youngpoong-seokpo":
                a["source_note"] = str(a.get("source_note") or "") + f" Seokpo Refinery {word}."
        p6.save_json(path, doc)
        code, text = p6.run([sys.executable, "scripts/validate_data.py"], dst, env=p6.NO_BROWSER_ENV, timeout=180)
        out.append(p6.record(
            f"plant-state word '{word}' is missed",
            f"validate_data.py with 'Seokpo Refinery {word}.' appended to youngpoong-seokpo source_note",
            code, text, "physical state claim",
        ))
    return out
