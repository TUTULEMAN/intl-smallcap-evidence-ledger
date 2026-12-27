#!/usr/bin/env python3
"""Rebuild data/freshness.json from committed source data.

Every evidence row, physical check and IPO row gets its age in whole days from
its own as-of date to the single --today value passed here. No clock is read.
The script writes data/freshness.json with one entry per company and per asset,
totals per status, the window table and a pinned no-stale scenario used by the
Freshness view and browser proof.

Run:  python3 scripts/build_freshness.py --today 2026-12-27 [--pinned-today 2024-05-22]
"""
import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS_DIR))
import freshness_logic as fl  # noqa: E402


def main():
    parser = argparse.ArgumentParser(description="Rebuild data/freshness.json for an explicit today.")
    parser.add_argument("--today", required=True, help="today date (YYYY-MM-DD) used for every age")
    parser.add_argument("--pinned-today", default=fl.PINNED_TODAY,
                        help=f"pinned no-stale scenario date (default {fl.PINNED_TODAY})")
    args = parser.parse_args()
    try:
        today = fl.parse_day(args.today)
        fl.parse_day(args.pinned_today)
    except ValueError as exc:
        print(f"build_freshness.py: FAIL invalid date: {exc}")
        return 1
    docs = fl.load_sources(ROOT)
    document = fl.build_document(docs, today, args.pinned_today)
    out = ROOT / "data" / "freshness.json"
    tmp = out.with_name(out.name + ".tmp")
    tmp.write_text(fl.encode_json(document), encoding="utf-8", newline="\n")
    tmp.replace(out)
    summary = document["summary"]
    print(
        f"build_freshness.py: wrote data/freshness.json for today={document['today']} "
        f"bands={summary['bands']} status={summary['status']} "
        f"companies={len(document['companies'])} assets={len(document['assets'])} "
        f"rows={len(document['rows'])} pinned={document['pinned']['today']} "
        f"pinned_stale={document['pinned']['summary']['status']['stale']}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
