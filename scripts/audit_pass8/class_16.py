"""Class 16: a trailing narrow flex-flow override beats the wrap declarations."""
import sys
import check_audit_pass6 as p6

CSS = "\n@media(max-width:600px){.rank-head{flex-flow:row nowrap}}\n"


def static():
    dst, _td = p6.copy_repo()
    css_path = dst / "styles.css"
    css_path.write_text(css_path.read_text(encoding="utf-8") + CSS, encoding="utf-8", newline="\n")
    code, text = p6.run([sys.executable, "scripts/check_ui_states.py", "--static"], dst, timeout=60)
    return [p6.record(
        "trailing narrow flex-flow row nowrap override passes static layout",
        "check_ui_states.py --static after appending @media(max-width:600px){.rank-head{flex-flow:row nowrap}} to styles.css",
        code, text, "narrow layout",
    )]
