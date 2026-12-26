"""Class 18: parseHash reads params.get('dec') instead of 'decision' and shape checks pass."""
import sys
import check_audit_pass6 as p6


def static():
    dst, _td = p6.copy_repo()
    app_path = dst / "app.js"
    p6.mutate(app_path, 'params.get("decision")', 'params.get("dec")')
    code, text = p6.run([sys.executable, "scripts/check_ui_states.py", "--static"], dst, timeout=60)
    return [p6.record(
        "parseHash uses params.get('dec') instead of 'decision'",
        "check_ui_states.py --static after changing params.get(\"decision\") to params.get(\"dec\") in app.js parseHash",
        code, text, "deep link",
    )]
