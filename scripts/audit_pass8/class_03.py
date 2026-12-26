"""Class 3: unresolved cloud_cover comparator is silently skipped."""
import sys
import check_audit_pass6 as p6


def static():
    dst, _td = p6.copy_repo()
    fetch = dst / "scripts" / "fetch_physical_checks.py"
    p6.mutate(
        fetch,
        "def stac_check(lat, lon, start, end):",
        "def _dead_filter(s):\n    return s[\"cloud_cover\"] < CLOUD_COVER_THRESHOLD_PCT\n\n\n"
        "def stac_check(lat, lon, start, end):",
    )
    p6.mutate(
        fetch,
        '    clear = [s for s in scenes if s["cloud_cover"] is not None and s["cloud_cover"] < CLOUD_COVER_THRESHOLD_PCT]',
        '    limit = 20\n    clear = [s for s in scenes if s["cloud_cover"] is not None and s["cloud_cover"] < limit]',
    )
    code, text = p6.run([sys.executable, "scripts/check_physical_constants.py"], dst, env=p6.NO_BROWSER_ENV, timeout=60)
    return [p6.record(
        "dead valid cloud comparison hides live cloud_cover < limit (limit = 20)",
        "check_physical_constants.py with dead cloud_cover comparison and live filter limit = 20",
        code, text, "[physical constants]",
    )]
