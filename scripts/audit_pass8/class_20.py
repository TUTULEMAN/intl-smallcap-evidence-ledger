"""Class 20: refresh/build does not print derived moves or reject unlisted derived value moves."""
import json
import subprocess
import sys
import check_audit_pass6 as p6


def _attack_build_unlisted():
    dst, _td = p6.copy_repo()
    site_path = dst / "data" / "site.json"
    site = p6.load_json(site_path)
    site["as_of"] = "2026-12-25"
    p6.save_json(site_path, site)
    # copy_repo() excludes .git; build_provenance.py needs a git history for the
    # footer build commit, so give this proof copy a minimal repository.
    served = [
        "index.html", "styles.css", "app.js", "data/site.json",
        "data/companies.json", "data/evidence.json", "data/assets.geo.json",
        "data/physical_checks.json", "data/ipo_pipeline.json",
    ]
    for cmd in (["git", "init", "-q"], ["git", "add", *served],
                ["git", "-c", "user.name=Proof Copy", "-c", "user.email=proof@example.invalid",
                 "commit", "-qm", "proof setup"]):
        rc, out = p6.run(cmd, dst, timeout=60)
        if rc != 0:
            raise RuntimeError(f"proof git setup failed: {cmd}: {out[:200]}")
    code, text = p6.run([sys.executable, "scripts/build_provenance.py"], dst, timeout=300)
    return p6.record(
        "refresh changes derived rank scores without naming them or failing unlisted move",
        "build_provenance.py after changing data/site.json as_of 2026-12-26 to 2026-12-25 (same move as f647b61)",
        code, text, "[derived diff]",
    )


def _attack_diff_names():
    dst, _td = p6.copy_repo()
    old = subprocess.run(
        ["git", "show", "f647b61^:data/provenance.json"], cwd=str(p6.ROOT),
        capture_output=True, text=True, timeout=30,
    )
    new = subprocess.run(
        ["git", "show", "f647b61:data/provenance.json"], cwd=str(p6.ROOT),
        capture_output=True, text=True, timeout=30,
    )
    if old.returncode != 0 or new.returncode != 0:
        raise RuntimeError("cannot read f647b61 provenance snapshots from git")
    old_doc = json.loads(old.stdout)
    new_doc = json.loads(new.stdout)
    # Unlisted move: rows[30].rank_score moves 0.58 -> 0.56 instead of the reviewed 0.57.
    new_doc["derived"]["rows[30].rank_score"]["value"] = "0.56"
    old_path = dst / "tmp_old_prov.json"
    new_path = dst / "tmp_new_prov.json"
    p6.save_json(old_path, old_doc)
    p6.save_json(new_path, new_doc)
    code, text = p6.run(
        [sys.executable, "scripts/check_derived_diff.py", "--old", str(old_path), "--new", str(new_path)],
        dst, timeout=60,
    )
    if code == 1:
        for need in (
            "rows[30].rank_score", "rows[34].rank_score", "rows[38].rank_score",
            "rows[39].rank_score", "rows[43].rank_score", "figure field changed:",
        ):
            if need not in str(text):
                raise RuntimeError(f"diff output missing required line or name: {need}")
    return p6.record(
        "unlisted derived move printed with f647b61 five rank moves and changed figure fields",
        "check_derived_diff.py on f647b61^ -> f647b61 provenance with rows[30].rank_score new value changed 0.57 to 0.56",
        code, text, ["[derived diff]", "rows[30].rank_score", "figure field changed", "rows[43].rank_score"],
    )


def static():
    # Browser-free sub-proofs only: check_derived_diff.py reads saved
    # provenance snapshots and needs no Chromium or Node package.
    return [_attack_diff_names()]


def browser():
    # build_provenance.py runs the headless browser runner, so it belongs to
    # the browser group and is skipped with an explicit line in static mode.
    return [_attack_build_unlisted()]
