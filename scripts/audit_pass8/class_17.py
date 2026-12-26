"""Class 17: the layout check reads only the Daily exceptions header."""
import sys
import check_audit_pass6 as p6


def static():
    dst, _td = p6.copy_repo()
    app_path = dst / "app.js"
    src = app_path.read_text(encoding="utf-8")
    start = src.find("function rankCard(")
    end = src.find("function viewChanged(", start)
    if start < 0 or end <= start:
        raise RuntimeError("rankCard segment not found")
    seg = src[start:end]
    score_pos = seg.find('<span class="score"')
    if score_pos < 0:
        raise RuntimeError("rankCard score span not found")
    score_end = seg.find("</span>", score_pos)
    if score_end < 0:
        raise RuntimeError("rankCard score span end not found")
    seg2 = seg[:score_pos] + seg[score_end + len("</span>"):]
    seg2 = seg2.replace("${signalBars(r._score)}", "", 1)
    app_path.write_text(src[:start] + seg2 + src[end:], encoding="utf-8", newline="\n")
    code, text = p6.run([sys.executable, "scripts/check_ui_states.py", "--static"], dst, timeout=60)
    return [p6.record(
        "shared rankCard loses score and signal bars while exceptions header stays",
        "check_ui_states.py --static after removing the score span and signalBars from app.js rankCard",
        code, text, "narrow layout",
    )]
