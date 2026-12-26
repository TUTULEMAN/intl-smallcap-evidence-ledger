"""F3: duplicate prose coefficient passes and compute() weights can drift from app.js.

Attack 1 adds a duplicate recency coefficient: the old checker kept only the
last match per term. Attack 2 changes compute() materiality by +0.10 through
the shared RANK_WEIGHTS table and refreshes every stored derived and rank
figure record so the old derived-only check stays green.
"""
import sys
import check_audit_pass6 as p6


def _attack_duplicate():
    dst, _td = p6.copy_repo()
    mutate_js = (
        "\n\nRANK_FORMULA = RANK_FORMULA.replace('0.45 x recency +', "
        "'0.10 x recency + 0.45 x recency +')\n\n\ndef resolve_path(doc, path):"
    )
    p6.mutate(dst / "scripts" / "provenance_derived.py", "\n\ndef resolve_path(doc, path):", mutate_js)
    prov_path = dst / "data" / "provenance.json"
    prov = p6.load_json(prov_path)
    for entry in prov["derived"].values():
        if entry.get("kind") == "rank_score" or (
            entry.get("rounding") == "2dp" and "rank score =" in str(entry.get("formula"))
        ):
            entry["formula"] = entry["formula"].replace(
                "0.45 x recency +", "0.10 x recency + 0.45 x recency +"
            )
    p6.save_json(prov_path, prov)
    code, text = p6.run(
        [sys.executable, "scripts/check_provenance.py", "--derived-only"],
        dst, env=p6.NO_BROWSER_ENV, timeout=60,
    )
    return p6.record(
        "rank formula repeats recency with 0.10 and 0.45",
        "check_provenance.py --derived-only with RANK_FORMULA 0.10 x recency + 0.45 x recency + rest",
        code, text, ["[bad derived]", "appears 2 times", "0.10", "0.45"],
    )


def _attack_compute_drift():
    dst, _td = p6.copy_repo()
    p6.mutate(
        dst / "scripts" / "provenance_derived.py",
        'RANK_WEIGHTS = {"recency": 0.45, "materiality": 0.35, "confidence": 0.10, "thesis_effect": 0.10}',
        'RANK_WEIGHTS = {"recency": 0.45, "materiality": 0.45, "confidence": 0.10, "thesis_effect": 0.10}',
    )
    refresh = r'''
import json, re, sys
sys.path.insert(0, "scripts")
import provenance_derived as pder
import check_provenance as cp
docs = {f: json.load(open(f, encoding="utf-8")) for f in cp.ALLOWED_FILES}
generated = pder.build_derived(docs)
path = "data/provenance.json"
prov = json.load(open(path, encoding="utf-8"))
prov["derived"] = generated
figs = prov.get("figures", {})
new_figs = {}
for fid, rec in figs.items():
    if isinstance(rec, dict) and rec.get("field") in generated and rec.get("field", "").endswith(".rank_score"):
        field = rec["field"]
        value = generated[field]["value"]
        new_id = "fig-" + cp.fnv1a64(f"{rec.get('file')}\n{field}\n{value}")
        rec = dict(rec, id=new_id, value=value)
        new_figs[new_id] = rec
    else:
        new_figs[fid] = rec
prov["figures"] = new_figs
open(path, "w", encoding="utf-8", newline="\n").write(json.dumps(prov, indent=2, ensure_ascii=False) + "\n")
'''
    code_r, out_r = p6.run_py(dst, refresh, env=p6.NO_BROWSER_ENV, timeout=120)
    if code_r != 0:
        raise RuntimeError(f"cannot refresh edited derived and figure records: {out_r[:300]}")
    code, text = p6.run(
        [sys.executable, "scripts/check_provenance.py", "--derived-only"],
        dst, env=p6.NO_BROWSER_ENV, timeout=60,
    )
    return p6.record(
        "compute() materiality weight +0.10 with stored derived and rank figures refreshed",
        "check_provenance.py --derived-only after RANK_WEIGHTS materiality 0.35 -> 0.45 and stored derived and rank figure records refreshed",
        code, text, ["[rank weights]", "materiality", "0.35", "0.45"],
    )


def static():
    return [_attack_duplicate(), _attack_compute_drift()]
