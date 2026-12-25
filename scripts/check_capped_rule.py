#!/usr/bin/env python3
"""Run the capped-count checks every time.

1. Stored display fixture: render app.js with tests/fixtures/capped_count_sample.json
   in jsdom and check the "at least N" rule in Physical Reality and Thesis contracts,
   plus the uncapped control that must render the exact count.
2. Fetch guard fixture: stub the STAC HTTP response with a full page that has no
   next link and no cap flag, and require stac_check to raise AmbiguousPageError
   (never return an exact count).

Exit 1 prints a label and both expected and actual values.
Run: python3 scripts/check_capped_rule.py
"""
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FIXTURE = ROOT / "tests" / "fixtures" / "capped_count_sample.json"
sys.path.insert(0, str(ROOT / "scripts"))


def fail(label, expected, actual):
    print(f'FAIL check_capped_rule.py: label="{label}" expected="{expected}" actual="{actual}"')
    return 1


def find_jsdom_dir():
    candidates = [p for p in os.environ.get("NODE_PATH", "").split(os.pathsep) if p]
    candidates += [str(ROOT / "node_modules"), str(Path.home() / ".cache" / "smallcap-codex-node" / "node_modules")]
    for c in candidates:
        if (Path(c) / "jsdom" / "package.json").is_file():
            return c
    return None


def main():
    if not FIXTURE.is_file():
        return fail("fixture file", str(FIXTURE), "not found")
    try:
        fixture = json.loads(FIXTURE.read_text(encoding="utf-8"))
    except Exception as e:  # noqa: BLE001
        return fail("fixture file", "valid JSON", str(e))

    jsdom_dir = find_jsdom_dir()
    if not jsdom_dir:
        return fail("jsdom", "jsdom in node_modules or ~/.cache/smallcap-codex-node", "not found")
    env = os.environ.copy()
    env["NODE_PATH"] = os.pathsep.join([jsdom_dir] + ([env["NODE_PATH"]] if env.get("NODE_PATH") else []))
    r = subprocess.run(
        ["node", str(ROOT / "scripts" / "check_capped_display.js"), str(FIXTURE)],
        capture_output=True, text=True, env=env, timeout=60,
    )
    out = ((r.stdout or "") + (r.stderr or "")).strip()
    if out:
        print(out)
    if r.returncode != 0:
        return 1

    import fetch_physical_checks as fpc  # noqa: E402

    guard = fixture.get("fetch_guard") or {}
    limit = int(guard.get("page_limit", 0))
    returned = int(guard.get("features_returned", 0))
    if limit != fpc.STAC_PAGE_LIMIT:
        return fail("STAC page limit fixture", f"fixture page_limit={limit} matches STAC_PAGE_LIMIT={fpc.STAC_PAGE_LIMIT}", f"fixture={limit} code={fpc.STAC_PAGE_LIMIT}")
    if returned != fpc.STAC_PAGE_LIMIT:
        return fail("STAC full-page fixture", f"features_returned={fpc.STAC_PAGE_LIMIT}", f"fixture={returned}")

    def fake_http_json(url, body=None):
        page = {
            "features": [
                {"id": f"fixture-scene-{i:03d}", "properties": {"datetime": "2026-12-25T00:00:00Z", "eo:cloud_cover": 0.0, "platform": "S2A"}}
                for i in range(returned)
            ],
            "links": [],
        }
        if guard.get("number_matched") is not None:
            page["numberMatched"] = guard["number_matched"]
        return page

    original = fpc.http_json
    fpc.http_json = fake_http_json
    try:
        result = fpc.stac_check(0.0, 0.0, "2026-09-26", "2026-12-25")
    except fpc.AmbiguousPageError as e:
        print(f"check_capped_rule.py: PASS fetch guard rejected full page with no next link and no cap flag ({e})")
    except Exception as e:  # noqa: BLE001
        return fail("STAC full-page guard", "AmbiguousPageError for exactly 100 features, no next link, count_capped false", f"{type(e).__name__}: {e}")
    else:
        return fail(
            "STAC full-page guard",
            "AmbiguousPageError for exactly 100 features, no next link, count_capped false",
            f"returned scenes_in_window={result.get('scenes_in_window')} count_capped={result.get('count_capped')} pages_fetched={result.get('pages_fetched')}",
        )
    finally:
        fpc.http_json = original
    print("check_capped_rule.py: PASS (capped display fixture and fetch full-page guard)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
