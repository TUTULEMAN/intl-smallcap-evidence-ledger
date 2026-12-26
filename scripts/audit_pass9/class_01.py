"""F1: a local cloud threshold shadow or module-level alias decoy passes check_physical_constants.py."""
import sys
import check_audit_pass6 as p6


def _attack_shadow():
    dst, _td = p6.copy_repo()
    fetch = dst / "scripts" / "fetch_physical_checks.py"
    p6.mutate(
        fetch,
        '    clear = [s for s in scenes if s["cloud_cover"] is not None and s["cloud_cover"] < CLOUD_COVER_THRESHOLD_PCT]',
        '    CLOUD_COVER_THRESHOLD_PCT = 20\n'
        '    clear = [s for s in scenes if s["cloud_cover"] is not None and s["cloud_cover"] < CLOUD_COVER_THRESHOLD_PCT]',
    )
    code, text = p6.run([sys.executable, "scripts/check_physical_constants.py"], dst, env=p6.NO_BROWSER_ENV, timeout=60)
    return p6.record(
        "cloud threshold local shadow CLOUD_COVER_THRESHOLD_PCT = 20 inside stac_check",
        "check_physical_constants.py with CLOUD_COVER_THRESHOLD_PCT = 20 assigned as a local before the live clear filter",
        code, text, ["shadowed threshold", "CLOUD_COVER_THRESHOLD_PCT", "20"],
    )


def _attack_alias():
    dst, _td = p6.copy_repo()
    fetch = dst / "scripts" / "fetch_physical_checks.py"
    src = fetch.read_text(encoding="utf-8")
    # Module-level decoy names make the old getattr(module, name) lookup see 30.
    src = src.replace(
        "CLOUD_COVER_THRESHOLD_PCT = 30\n",
        "CLOUD_COVER_THRESHOLD_PCT = 30\nkey = CLOUD_COVER_THRESHOLD_PCT\ncap = key\n",
        1,
    )
    src = src.replace(
        '    clear = [s for s in scenes if s["cloud_cover"] is not None and s["cloud_cover"] < CLOUD_COVER_THRESHOLD_PCT]',
        '    key = 20\n'
        '    cap = key\n'
        '    decoy = [s for s in scenes if s["cloud_cover"] < CLOUD_COVER_THRESHOLD_PCT]\n'
        '    clear = [s for s in scenes if s["cloud_cover"] is not None and s["cloud_cover"] < cap]',
        1,
    )
    fetch.write_text(src, encoding="utf-8", newline="\n")
    code, text = p6.run([sys.executable, "scripts/check_physical_constants.py"], dst, env=p6.NO_BROWSER_ENV, timeout=60)
    return p6.record(
        "cloud threshold alias key/cap = 20 with decoy comparison and module-level decoy names",
        "check_physical_constants.py with key = 20; cap = key; decoy comparison; live clear filter uses cap",
        code, text, ["aliased threshold", "cap", "20"],
    )


def static():
    return [_attack_shadow(), _attack_alias()]
