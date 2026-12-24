#!/usr/bin/env python3
"""Online link check for every cited source in the published data.

Fetches each URL in data/evidence.json, data/companies.json and data/assets.geo.json
with a browser-like user agent. Hosts known to block command-line clients with HTTP 403
(but which opened in a browser during research) are listed in BOT_BLOCKED and reported
as 'blocked' rather than failures.

Run:  python3 scripts/check_links.py
Exit code 0 = every non-allowlisted URL returned HTTP 200.
"""
import json
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent.parent
BOT_BLOCKED = {"www.emarketstorage.it", "www.ft.com", "web.fisco.jp", "www.marketscreener.com"}
UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36"


def urls():
    out = []
    ev = json.loads((ROOT / "data" / "evidence.json").read_text(encoding="utf-8"))
    for r in ev["rows"]:
        out.append((r["id"] + " " + r["company_id"], r["source_url"]))
    comp = json.loads((ROOT / "data" / "companies.json").read_text(encoding="utf-8"))
    for c in comp["companies"]:
        mc = c.get("market_cap") or {}
        if mc.get("source"):
            out.append((c["id"] + " market_cap", mc["source"]))
        ff = c.get("free_float") or {}
        if ff.get("source"):
            out.append((c["id"] + " free_float", ff["source"]))
    assets = json.loads((ROOT / "data" / "assets.geo.json").read_text(encoding="utf-8"))
    for a in assets["assets"]:
        out.append((a["id"] + " asset", a["source"]))
    seen, uniq = set(), []
    for label, u in out:
        if u not in seen:
            seen.add(u)
            uniq.append((label, u))
    return uniq


def fetch(url):
    try:
        r = subprocess.run(
            ["curl", "-s", "-L", "-m", "30", "-o", "/dev/null", "-w", "%{http_code}", "-A", UA, url],
            capture_output=True, text=True, timeout=40,
        )
        return r.stdout.strip() or "000"
    except Exception:  # noqa: BLE001
        return "000"


def main():
    items = urls()
    fails, blocked, good = [], [], []
    for label, u in items:
        code = fetch(u)
        host = urlparse(u).netloc
        if code == "200":
            good.append((label, u))
        elif code in ("403", "429") and host in BOT_BLOCKED:
            blocked.append((label, u, code))
        else:
            fails.append((label, u, code))
        print(f"{code}  {label:<42} {u}")
    print()
    print(f"check_links.py: {len(good)} OK, {len(blocked)} known bot-blocked, {len(fails)} FAILED, total {len(items)}")
    for label, u, code in blocked:
        print(f"  BLOCKED (browser-opened during research): {label} -> {u} [{code}]")
    for label, u, code in fails:
        print(f"  FAIL: {label} -> {u} [{code}]")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
