"""Class 4: word numbers bypass the prose constant check."""
import sys
import check_audit_pass6 as p6


def static():
    out = []
    for label, phrase in (
        ("method text says cloud cover under twenty percent", " Cloud cover under twenty percent."),
        ("method text says revisit every ten days", " Revisit every ten days."),
    ):
        dst, _td = p6.copy_repo()
        path = dst / "data" / "physical_checks.json"
        checks = p6.load_json(path)
        checks["method"] = str(checks.get("method") or "") + phrase
        p6.save_json(path, checks)
        code, text = p6.run([sys.executable, "scripts/check_physical_constants.py"], dst, env=p6.NO_BROWSER_ENV, timeout=60)
        out.append(p6.record(
            label,
            "check_physical_constants.py with " + phrase.strip(),
            code, text, "[physical constants]",
        ))
    return out
