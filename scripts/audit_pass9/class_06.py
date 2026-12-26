"""F6: E39 note omits the p.32 PBT 6.9m line and claims PBT reconciles.

Restore the pass 8 note, which has no p.32 PBT 6.9m line and says the p.126
set reconciles with the p.32 segment sum. validate_data.py must fail with
[honesty 21] and name the missing p.32 PBT line and the corrected claim.
"""
import sys
import check_audit_pass6 as p6

OLD_NOTE = (
    "Annual Report 2025 PDF fetched from ibstockplc.com and checked. Contradictory lines: "
    "PDF p.126 (printed p.124) audited consolidated income statement reports PBT £896k, "
    "exceptional cost £19,478k and basic EPS 0.8p; PDF p.31 narrative reports PBT £0.9m and "
    "exceptional charge £19.5m; PDF p.3 highlights report PBT £1m and basic EPS 0.8p; "
    "PDF p.32 prints total revenue 371.1 beside segments 260.0 + 112.1 = 372.1 and narrative "
    "revenue £372.1m; PDF p.33 narrative reports PBT £6.9m, exceptional charge £13.5m and basic "
    "EPS 1.9p. The row uses the p.126 audited consolidated income statement set because the "
    "audited primary financial statement is authoritative and reconciles with the p.32 segment "
    "sum; the other lines are recorded as contradictions. Shares in issue PDF p.160 (printed "
    "p.158). Premium listing on the London Stock Exchange PDF p.131; the coverage doc lists no "
    "ticker trap for Ibstock."
)


def static():
    dst, _td = p6.copy_repo()
    ev_path = dst / "data" / "evidence.json"
    ev = p6.load_json(ev_path)
    row = next(r for r in ev["rows"] if r.get("id") == "E39")
    row["confidence_note"] = OLD_NOTE
    p6.save_json(ev_path, ev)
    code, text = p6.run([sys.executable, "scripts/validate_data.py"], dst, env=p6.NO_BROWSER_ENV, timeout=120)
    return [p6.record(
        "E39 note omits p.32 PBT 6.9m line and says the p.126 set reconciles with the p.32 segment sum",
        "validate_data.py with E39 confidence_note restored to the pass 8 note",
        code, text, ["[honesty 21]", "p.32", "PBT 6.9m", "PBT does not"],
    )]
