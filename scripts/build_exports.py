#!/usr/bin/env python3
"""Build the machine-readable product exports from committed source data.

Outputs:
  * data/companies/<id>.json for every company, holding exactly that company's
    slice: company record, evidence rows, assets with check records, pipeline rows.
  * data/index.json listing every served data/*.json file (except index.json
    itself) with sha256, byte count and as_of.

Deterministic: running the script twice gives byte-identical output.
Run: python3 scripts/build_exports.py
"""
import hashlib
import json
import sys
from pathlib import Path
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
COMPANIES_DIR = DATA / "companies"

SCHEMA_COMPANY = "smallcap-codex-company-v1"
SCHEMA_INDEX = "smallcap-codex-data-index-v1"
BASE_URL = "https://tutuleman.github.io/intl-smallcap-evidence-ledger/"


def load(name):
    return json.loads((DATA / name).read_text(encoding="utf-8"))


def encode(doc):
    return (json.dumps(doc, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def build_company_slices(site, companies_doc, evidence_doc, assets_doc, checks_doc, ipo_doc):
    companies = companies_doc.get("companies", [])
    evidence_rows = evidence_doc.get("rows", [])
    asset_by_id = {a["id"]: a for a in assets_doc.get("assets", []) if isinstance(a, dict) and "id" in a}
    checks = checks_doc.get("assets", {}) if isinstance(checks_doc.get("assets"), dict) else {}
    ipo_rows = ipo_doc.get("rows", []) if isinstance(ipo_doc, dict) and isinstance(ipo_doc.get("rows"), list) else []
    as_of = site.get("as_of", "")

    slices = {}
    for company in companies:
        cid = company["id"]
        company_assets = []
        for aid in company.get("assets", []) or []:
            asset = asset_by_id.get(aid)
            if asset is not None:
                company_assets.append({"asset": asset, "check": checks.get(aid)})
        linked_pipeline = []
        for row in ipo_rows:
            if not isinstance(row, dict):
                continue
            if row.get("became_company_id") == cid or (company.get("from_pipeline_id") and row.get("id") == company.get("from_pipeline_id")):
                linked_pipeline.append(row)
        slices[cid] = {
            "schema": SCHEMA_COMPANY,
            "id": cid,
            "as_of": as_of,
            "company": company,
            "evidence_rows": [r for r in evidence_rows if isinstance(r, dict) and r.get("company_id") == cid],
            "assets": company_assets,
            "pipeline_rows": linked_pipeline,
        }
    return slices


def build_index(site):
    as_of = site.get("as_of", "")
    files = []
    for path in sorted(DATA.rglob("*.json"), key=lambda p: p.relative_to(ROOT).as_posix()):
        rel = path.relative_to(ROOT).as_posix()
        if rel == "data/index.json":
            continue
        raw = path.read_bytes()
        files.append({
            "path": rel,
            "sha256": hashlib.sha256(raw).hexdigest(),
            "bytes": len(raw),
            "as_of": as_of,
        })
    return {
        "schema": SCHEMA_INDEX,
        "as_of": as_of,
        "excluded": ["data/index.json"],
        "files": files,
    }


def company_url(cid):
    return f"{BASE_URL}#company/{cid}"


def build_sitemap(companies, site):
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">',
        f"  <url><loc>{escape(BASE_URL)}</loc><lastmod>{escape(str(site.get('as_of', '')))}</lastmod></url>",
    ]
    for company in companies:
        lines.append(
            f"  <url><loc>{escape(company_url(company['id']))}</loc>"
            f"<lastmod>{escape(str(site.get('as_of', '')))}</lastmod></url>"
        )
    lines.append("</urlset>")
    return "\n".join(lines) + "\n"


def build_robots(companies, site):
    lines = [
        "# Smallcap Codex robots.txt",
        "User-agent: *",
        "Allow: /",
        "",
        f"Sitemap: {BASE_URL}sitemap.xml",
        "",
        "# Company page URLs:",
        f"# {BASE_URL}",
    ]
    for company in companies:
        lines.append(f"# {company_url(company['id'])}")
    return "\n".join(lines) + "\n"


def main():
    site = load("site.json")
    companies_doc = load("companies.json")
    evidence_doc = load("evidence.json")
    assets_doc = load("assets.geo.json")
    checks_doc = load("physical_checks.json")
    ipo_doc = load("ipo_pipeline.json")
    if not isinstance(companies_doc.get("companies"), list):
        print("build_exports.py: FAIL companies.json companies is not a list", file=sys.stderr)
        return 1

    slices = build_company_slices(site, companies_doc, evidence_doc, assets_doc, checks_doc, ipo_doc)
    COMPANIES_DIR.mkdir(parents=True, exist_ok=True)
    # Remove stale company exports so index and served files stay in lockstep.
    for old in COMPANIES_DIR.glob("*.json"):
        if old.stem not in slices:
            old.unlink()
    for cid, doc in slices.items():
        (COMPANIES_DIR / (cid + ".json")).write_bytes(encode(doc))

    index = build_index(site)
    (DATA / "index.json").write_bytes(encode(index))
    companies = companies_doc.get("companies", [])
    sitemap = build_sitemap(companies, site)
    robots = build_robots(companies, site)
    (ROOT / "sitemap.xml").write_text(sitemap, encoding="utf-8")
    (ROOT / "robots.txt").write_text(robots, encoding="utf-8")
    url_count = sitemap.count("<loc>")
    print(
        f"build_exports.py: wrote {len(slices)} company exports and data/index.json "
        f"listing {len(index['files'])} served data files as of {index['as_of']}; "
        f"sitemap.xml has {url_count} URLs; robots.txt lists {len(companies)} company URLs"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
