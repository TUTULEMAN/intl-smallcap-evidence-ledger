"""F7: E43 prose states Cobas 7.14% without qualification and note says 212.71m.

Revert summary_en, magnitude_text and confidence_note to the pass 8 wording.
validate_data.py must fail with [honesty 23], naming the unqualified 7.14%
and the 212.71m low end that should be 212.70m.
"""
import sys
import check_audit_pass6 as p6


def static():
    dst, _td = p6.copy_repo()
    ev_path = dst / "data" / "evidence.json"
    ev = p6.load_json(ev_path)
    row = next(r for r in ev["rows"] if r.get("id") == "E43")
    summary = str(row.get("summary_en") or "")
    summary = summary.replace(
        "7.14% as stated in the filing by 10 March 2026; 6.79% recomputed from 212,803,389 shares",
        "7.14% by 10 March 2026",
    )
    row["summary_en"] = summary
    mag = str(row.get("magnitude_text") or "")
    mag = mag.replace(
        "7.14% as stated in the filing; 6.79% recomputed from 212,803,389 shares",
        "7.14%, stated",
    )
    row["magnitude_text"] = mag
    note = str(row.get("confidence_note") or "")
    note = note.replace(
        "from 212.70m (MFS Investment Management) to 213.00m shares",
        "from 212.71m to 213.00m shares",
    )
    row["confidence_note"] = note
    p6.save_json(ev_path, ev)
    code, text = p6.run([sys.executable, "scripts/validate_data.py"], dst, env=p6.NO_BROWSER_ENV, timeout=120)
    return [p6.record(
        "E43 states Cobas 7.14% unqualified and note says implied base low end 212.71m",
        "validate_data.py with E43 summary_en, magnitude_text and confidence_note restored to pass 8 wording",
        code, text, ["[honesty 23]", "7.14% as stated in the filing", "212.71m", "212.70m"],
    )]
