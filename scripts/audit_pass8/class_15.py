"""Class 15: a wrapped narrow rank header with max-height:12px passes the static layout check."""
import sys
import check_audit_pass6 as p6

CSS = "\n@media(max-width:600px){.rank-head{max-height:12px}}\n"


def static():
    dst, _td = p6.copy_repo()
    css_path = dst / "styles.css"
    css_path.write_text(css_path.read_text(encoding="utf-8") + CSS, encoding="utf-8", newline="\n")
    code, text = p6.run([sys.executable, "scripts/check_ui_states.py", "--static"], dst, timeout=60)
    return [p6.record(
        "narrow rank header max-height:12px passes the static layout check",
        "check_ui_states.py --static after appending @media(max-width:600px){.rank-head{max-height:12px}} to styles.css",
        code, text, "narrow layout",
    )]


def browser():
    dst, _td = p6.copy_repo()
    css_path = dst / "styles.css"
    css_path.write_text(css_path.read_text(encoding="utf-8") + CSS, encoding="utf-8", newline="\n")
    code_b, text_b = p6.run([sys.executable, "scripts/make_offline_bundle.py"], dst, timeout=120)
    if code_b != 0:
        raise RuntimeError(f"make_offline_bundle.py failed: {text_b[:300]}")
    code, text = p6.run([sys.executable, "scripts/check_ui_states.py"], dst, timeout=300)
    return [p6.record(
        "browser 390 px geometry: narrow rank header max-height:12px",
        "check_ui_states.py browser after appending @media(max-width:600px){.rank-head{max-height:12px}} to styles.css",
        code, text, "390 px narrow layout",
    )]
