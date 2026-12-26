"""F2: formula condition words hidden in the shared base vocabulary pass.

Two attacks: a rows.length formula that claims to be filtered, and a
rows.new_since_last_review.length formula that adds 'shown in the ledger'
after its real date condition. Each updates the generated formula string and
the stored provenance formula, then runs check_provenance.py --derived-only.
"""
import sys
import check_audit_pass6 as p6


def _attack(label, old_literal, new_formula, key):
    dst, _td = p6.copy_repo()
    p6.mutate(
        dst / "scripts" / "provenance_derived.py",
        old_literal,
        f'        "{new_formula}")',
    )
    prov_path = dst / "data" / "provenance.json"
    prov = p6.load_json(prov_path)
    prov["derived"][key]["formula"] = new_formula
    p6.save_json(prov_path, prov)
    code, text = p6.run(
        [sys.executable, "scripts/check_provenance.py", "--derived-only"],
        dst, env=p6.NO_BROWSER_ENV, timeout=60,
    )
    return p6.record(
        label,
        f"check_provenance.py --derived-only with {key} formula '{new_formula}'",
        code, text, ["[bad derived]", "condition word(s)"],
    )


def static():
    return [
        _attack(
            "rows.length formula adds shown with the active filters",
            '        "count of entries in evidence rows")',
            "count of entries in evidence rows shown with the active filters",
            "rows.length",
        ),
        _attack(
            "rows.new_since_last_review.length formula adds shown in the ledger",
            '        "count of evidence rows with date after last_review_date")',
            "count of evidence rows with date after last_review_date and shown in the ledger",
            "rows.new_since_last_review.length",
        ),
    ]
