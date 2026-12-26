"""F4: a wrong number in E43 row prose passes every honesty check.

The attack is the auditor's edited state: change E43 summary_en 7.14% to
9.14%, refresh the DOM binding, provenance hashes and figure records, then run
validate_data.py. The refresh adds no reviewed binding for 9.14, so
validate_data.py must fail and name 9.14 as unbound.
"""
import hashlib
import re
import sys
import check_audit_pass6 as p6
import check_provenance as cp


def _attack():
    dst, _td = p6.copy_repo()
    ev_path = dst / "data" / "evidence.json"
    ev = p6.load_json(ev_path)
    rows = ev["rows"]
    idx = next(i for i, r in enumerate(rows) if r.get("id") == "E43")
    old_text = rows[idx]["summary_en"]
    new_text = old_text.replace("7.14%", "9.14%", 1)
    if old_text == new_text:
        raise RuntimeError("E43 summary 7.14% target not found")
    rows[idx]["summary_en"] = new_text
    p6.save_json(ev_path, ev)

    # Refresh the text binding in the saved DOM snapshot.
    snap_path = dst / "tests" / "fixtures" / "dom_snapshot.json"
    snap = p6.load_json(snap_path)
    changed = 0
    for b in snap.get("stringBindings", []):
        if b.get("file") == "data/evidence.json" and b.get("field") == f"rows[{idx}].summary_en":
            b["text"] = new_text
            b["tokens"] = re.findall(r"\d[\d,]*(?:\.\d+)?%?", new_text)
            changed += 1
    if changed == 0:
        raise RuntimeError("E43 summary DOM binding not found")
    p6.save_json(snap_path, snap)

    # Refresh the file hash and figure records in provenance.
    prov_path = dst / "data" / "provenance.json"
    prov = p6.load_json(prov_path)
    ev_sha = hashlib.sha256(ev_path.read_bytes()).hexdigest()
    prov.setdefault("files", {}).setdefault("data/evidence.json", {})["sha256"] = ev_sha
    figs = prov.setdefault("figures", {})
    field = f"rows[{idx}].summary_en"
    new_figs = {}
    for fid, rec in figs.items():
        if not isinstance(rec, dict):
            new_figs[fid] = rec
            continue
        if rec.get("field") == field and str(rec.get("value")) == "7.14%":
            new_fid = "fig-" + cp.fnv1a64("data/evidence.json\n" + field + "\n9.14%")
            new_figs[new_fid] = dict(rec, id=new_fid, value="9.14%", sha256=ev_sha)
        elif rec.get("field") == field:
            new_figs[fid] = dict(rec, sha256=ev_sha)
        elif rec.get("file") == "data/evidence.json":
            new_figs[fid] = dict(rec, sha256=ev_sha)
        else:
            new_figs[fid] = rec
    prov["figures"] = new_figs
    p6.save_json(prov_path, prov)

    code, text = p6.run([sys.executable, "scripts/validate_data.py"], dst, timeout=120)
    return p6.record(
        "E43 summary_en 7.14% changed to 9.14% with DOM binding, hashes and figure records refreshed",
        "validate_data.py after editing E43 summary_en 7.14% -> 9.14% and refreshing DOM binding, file hash and figure records",
        code, text, ["[honesty 25]", "unbound", "9.14"],
    )


def static():
    return [_attack()]
