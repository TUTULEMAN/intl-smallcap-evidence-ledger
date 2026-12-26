"""Class 5: <= fetch filter while page says under 30%."""
import sys
import check_audit_pass6 as p6


def static():
    dst, _td = p6.copy_repo()
    p6.mutate(
        dst / "scripts" / "fetch_physical_checks.py",
        's["cloud_cover"] < CLOUD_COVER_THRESHOLD_PCT',
        's["cloud_cover"] <= CLOUD_COVER_THRESHOLD_PCT',
    )
    code, text = p6.run([sys.executable, "scripts/check_physical_constants.py"], dst, env=p6.NO_BROWSER_ENV, timeout=60)
    return [p6.record(
        "fetch filter uses <= while page and method wording say under 30%",
        "check_physical_constants.py with cloud_cover <= CLOUD_COVER_THRESHOLD_PCT and under wording",
        code, text, "[physical constants]",
    )]
