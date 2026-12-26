"""Class 13: styles.css is not hashed in the fixture and hidden labels or notes are counted."""
import sys
import check_audit_pass6 as p6

CSS_LABEL = "\n.kv .derived-label{display:none !important}\n"
CSS_NOTE = '\n.kv span[data-pd$=".note"]{display:none !important}\n'


def static():
    dst, _td = p6.copy_repo()
    css_path = dst / "styles.css"
    css_path.write_text(css_path.read_text(encoding="utf-8") + CSS_LABEL, encoding="utf-8", newline="\n")
    code, text = p6.run([sys.executable, "scripts/check_provenance.py", "--static"], dst, env=p6.NO_BROWSER_ENV, timeout=60)
    return [p6.record(
        "styles.css display:none change bypasses the fixture hash",
        "check_provenance.py --static after appending .kv .derived-label{display:none !important} to styles.css",
        code, text, "static fixture",
    )]


def browser():
    out = []
    for css, label in (
        (CSS_LABEL, "hidden derived label"),
        (CSS_NOTE, "hidden derived note"),
    ):
        dst, _td = p6.copy_repo()
        css_path = dst / "styles.css"
        css_path.write_text(css_path.read_text(encoding="utf-8") + css, encoding="utf-8", newline="\n")
        code, text = p6.run([sys.executable, "scripts/check_provenance.py"], dst, timeout=300)
        out.append(p6.record(
            f"browser computed visibility: {label}",
            f"check_provenance.py browser with {css.strip()} appended to styles.css",
            code, text, "derived label",
        ))
    return out
