#!/usr/bin/env python3
"""Fast gate for the Smallcap Codex product surface.

Checks:
  * Overview fields in data/site.json: one-sentence tool sentence and one
    honest limits line, each 40 words or fewer.
  * Real company route resolution in Node: every one of the 46 company ids in
    data/companies.json resolves to the company route with itself as id, and
    no valid id resolves to the not-found route. This executes app.js's
    parseHash/resolveRoute, not a string match on app.js.
  * Search top hit in Node through app.js companySearch: "Nittetsu" lands on
    nittetsu-mining, "MOIL" lands on moil, an unknown query returns no hit.
  * One data/companies/<id>.json per company, byte-equal to the exact company
    slice rebuilt from the served source data.
  * data/index.json lists every served data/*.json file (except index.json
    itself) with matching sha256, byte count and as_of.
  * sitemap.xml lists the root and all 46 company URLs (47 URLs total) and
    robots.txt lists the sitemap plus all company URLs.

Normal mode also runs five mutation proofs (red, then byte-equal restore):
  * delete one older company export
  * delete one new company export (Vicat)
  * corrupt one sha256 in data/index.json
  * break one sitemap URL
  * remove the limits line from data/site.json
Every failure names the file and field.

Run: python3 scripts/check_product_surface.py
     python3 scripts/check_product_surface.py --check-only
"""
import argparse
import hashlib
import json
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
BASE_URL = "https://tutuleman.github.io/intl-smallcap-evidence-ledger/"
SCHEMA_COMPANY = "smallcap-codex-company-v1"
SCHEMA_INDEX = "smallcap-codex-data-index-v1"


def fail(failures, rel, field, msg):
    failures.append(f"FAIL: {rel} field {field}: {msg}")


def encode(doc):
    return (json.dumps(doc, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def extract_function(src, name):
    start = src.find("function " + name + "(")
    if start < 0:
        return None
    brace = src.find("{", start)
    if brace < 0:
        return None
    depth = 0
    in_str = None
    esc = False
    i = brace
    while i < len(src):
        ch = src[i]
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == in_str:
                in_str = None
        else:
            if ch in ('"', "'", "`"):
                in_str = ch
            elif ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    return src[start:i + 1]
        i += 1
    return None


def node_checks(companies, failures, passes):
    app_src = (ROOT / "app.js").read_text(encoding="utf-8")
    ids = [c["id"] for c in companies]
    parse_src = extract_function(app_src, "parseHash")
    resolve_src = extract_function(app_src, "resolveRoute")
    search_src = extract_function(app_src, "companySearch")
    if not parse_src or not resolve_src:
        fail(failures, "app.js", "resolveRoute", "could not extract parseHash and resolveRoute functions")
        return
    if not search_src:
        fail(failures, "app.js", "companySearch", "could not extract companySearch function")
        return
    script = (
        "const input = JSON.parse(require('fs').readFileSync(0, 'utf8'));\n"
        "const ids = input.ids;\n"
        "const companies = input.companies;\n"
        + parse_src + "\n" + resolve_src + "\n" + search_src + "\n"
        + "const routes = ids.map((id) => Object.assign({ id: id }, resolveRoute('#company/' + encodeURIComponent(id), ids)));\n"
        + "const bad = resolveRoute('#company/not-a-real-company', ids);\n"
        + "const overview = resolveRoute('', ids);\n"
        + "const overviewHash = resolveRoute('#overview', ids);\n"
        + "const searchNittetsu = companySearch('Nittetsu', companies).map((c) => c.id);\n"
        + "const searchMoil = companySearch('MOIL', companies).map((c) => c.id);\n"
        + "const searchNone = companySearch('zzzz-no-company', companies).map((c) => c.id);\n"
        + "process.stdout.write(JSON.stringify({ routes: routes, bad: bad, overview: overview, overviewHash: overviewHash, searchNittetsu: searchNittetsu, searchMoil: searchMoil, searchNone: searchNone }));\n"
    )
    try:
        proc = subprocess.run(["node", "-e", script], cwd=ROOT, input=json.dumps({"ids": ids, "companies": companies}, ensure_ascii=False), capture_output=True, text=True, timeout=30)
    except FileNotFoundError:
        fail(failures, "app.js", "resolveRoute", "node runtime not found; cannot prove real route resolution")
        return
    except subprocess.TimeoutExpired:
        fail(failures, "app.js", "resolveRoute", "node route resolution timed out after 30s")
        return
    if proc.returncode != 0:
        fail(failures, "app.js", "resolveRoute", f"node route test exited {proc.returncode}: {(proc.stderr or proc.stdout).strip()[:300]}")
        return
    try:
        out = json.loads(proc.stdout)
    except Exception as e:  # noqa: BLE001
        fail(failures, "app.js", "resolveRoute", f"node route test output was not JSON: {e}")
        return

    routes = out.get("routes", [])
    if len(routes) != len(ids) or len(ids) != 46:
        fail(failures, "app.js", "resolveRoute", f"expected 46 company routes from data/companies.json field companies, actual {len(routes)} routes for {len(ids)} ids")
    bad_routes = []
    for item in routes:
        cid = item.get("id")
        if item.get("view") != "company" or item.get("companyId") != cid or item.get("unknown"):
            bad_routes.append(f"{cid} -> view={item.get('view')!r}, companyId={item.get('companyId')!r}, unknown={item.get('unknown')!r}")
    if bad_routes:
        fail(failures, "app.js", "resolveRoute", f"valid company ids did not resolve to company view: {'; '.join(bad_routes[:4])}")
    else:
        passes.append(f"PASS product surface: Node route resolution returned company view for all {len(routes)} of {len(ids)} company ids from data/companies.json field companies; none fell back to company-not-found or changed")
    if out.get("bad", {}).get("view") != "company-not-found":
        fail(failures, "app.js", "resolveRoute", f"unknown company id expected view 'company-not-found', actual {out.get('bad', {}).get('view')!r}")
    else:
        passes.append("PASS product surface: unknown company id resolves to the named company-not-found route, not a silent fallback")
    for label, key in (("root", "overview"), ("#overview", "overviewHash")):
        if out.get(key, {}).get("view") != "overview":
            fail(failures, "app.js", "resolveRoute", f"{label} expected view 'overview', actual {out.get(key, {}).get('view')!r}")
    if out.get("overview", {}).get("view") == "overview" and out.get("overviewHash", {}).get("view") == "overview":
        passes.append("PASS product surface: empty hash and #overview both resolve to the overview route")

    if not out.get("searchNittetsu") or out["searchNittetsu"][0] != "nittetsu-mining":
        fail(failures, "app.js", "companySearch", f"query 'Nittetsu' top hit expected 'nittetsu-mining', actual {out.get('searchNittetsu', [])[:3]}")
    if not out.get("searchMoil") or out["searchMoil"][0] != "moil":
        fail(failures, "app.js", "companySearch", f"query 'MOIL' top hit expected 'moil', actual {out.get('searchMoil', [])[:3]}")
    if out.get("searchNone") != []:
        fail(failures, "app.js", "companySearch", f"query 'zzzz-no-company' expected no hits, actual {out.get('searchNone')[:3]}")
    if out.get("searchNittetsu", [None])[0] == "nittetsu-mining" and out.get("searchMoil", [None])[0] == "moil" and out.get("searchNone") == []:
        passes.append("PASS product surface: Node companySearch top hits are nittetsu-mining for 'Nittetsu' and moil for 'MOIL'; unknown query returns 0 hits")


def validate_exports(site, companies, evidence_doc, assets_doc, checks_doc, ipo_doc, failures, passes):
    evidence_rows = evidence_doc.get("rows", [])
    asset_by_id = {a["id"]: a for a in assets_doc.get("assets", []) if isinstance(a, dict) and "id" in a}
    checks = checks_doc.get("assets", {}) if isinstance(checks_doc.get("assets"), dict) else {}
    ipo_rows = ipo_doc.get("rows", []) if isinstance(ipo_doc, dict) and isinstance(ipo_doc.get("rows"), list) else []
    as_of = site.get("as_of", "")
    expected_ids = [c["id"] for c in companies]
    export_dir = DATA / "companies"
    actual_files = sorted(p.name for p in export_dir.glob("*.json")) if export_dir.exists() else []
    expected_files = sorted(cid + ".json" for cid in expected_ids)
    for name in sorted(set(expected_files) - set(actual_files)):
        cid = name[:-5]
        fail(failures, f"data/companies/{name}", "file", f"missing company export for company id {cid} from data/companies.json field id")
    for name in sorted(set(actual_files) - set(expected_files)):
        fail(failures, f"data/companies/{name}", "file", "extra company export not tied to an id in data/companies.json field id")

    matched = 0
    for company in companies:
        cid = company["id"]
        rel = f"data/companies/{cid}.json"
        path = ROOT / rel
        if not path.exists():
            continue
        raw = path.read_bytes()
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
        expected = {
            "schema": SCHEMA_COMPANY,
            "id": cid,
            "as_of": as_of,
            "company": company,
            "evidence_rows": [r for r in evidence_rows if isinstance(r, dict) and r.get("company_id") == cid],
            "assets": company_assets,
            "pipeline_rows": linked_pipeline,
        }
        expected_bytes = encode(expected)
        if raw != expected_bytes:
            fail(failures, rel, "export", "bytes do not match the exact company slice rebuilt from data/companies.json, data/evidence.json, data/assets.geo.json, data/physical_checks.json and data/ipo_pipeline.json")
            continue
        try:
            doc = json.loads(raw.decode("utf-8"))
        except Exception as e:  # noqa: BLE001
            fail(failures, rel, "json", f"cannot parse export: {e}")
            continue
        if doc.get("schema") != SCHEMA_COMPANY:
            fail(failures, rel, "schema", f"expected {SCHEMA_COMPANY!r}, actual {doc.get('schema')!r}")
            continue
        if doc.get("as_of") != as_of:
            fail(failures, rel, "as_of", f"expected {as_of!r} from data/site.json field as_of, actual {doc.get('as_of')!r}")
            continue
        matched += 1
    if matched == len(expected_ids) and len(expected_ids) == 46:
        passes.append(f"PASS product surface: {matched} data/companies/<id>.json exports byte-match the exact company slice rebuilt from source data; index expected {len(expected_ids)} exports")


def validate_index(site, failures, passes):
    rel = "data/index.json"
    path = ROOT / rel
    if not path.exists():
        fail(failures, rel, "file", "missing data/index.json")
        return
    raw = path.read_bytes()
    try:
        doc = json.loads(raw.decode("utf-8"))
    except Exception as e:  # noqa: BLE001
        fail(failures, rel, "json", f"cannot parse index: {e}")
        return
    if doc.get("schema") != SCHEMA_INDEX:
        fail(failures, rel, "schema", f"expected {SCHEMA_INDEX!r}, actual {doc.get('schema')!r}")
    if doc.get("as_of") != site.get("as_of"):
        fail(failures, rel, "as_of", f"expected {site.get('as_of')!r} from data/site.json field as_of, actual {doc.get('as_of')!r}")
    entries = doc.get("files")
    if not isinstance(entries, list):
        fail(failures, rel, "files", "expected a list of served data file entries")
        return
    served = sorted(p.relative_to(ROOT).as_posix() for p in DATA.rglob("*.json") if p.relative_to(ROOT).as_posix() != rel)
    seen = set()
    order_ok = True
    for i, entry in enumerate(entries):
        if not isinstance(entry, dict):
            fail(failures, rel, f"files[{i}]", "entry is not an object")
            continue
        fpath = entry.get("path")
        if not isinstance(fpath, str) or not fpath.startswith("data/") or ".." in fpath.split("/") or fpath == rel:
            fail(failures, rel, f"files[{i}].path", f"invalid served data path {fpath!r}")
            continue
        if fpath in seen:
            fail(failures, rel, f"files[path={fpath}].path", "duplicate path entry")
            continue
        seen.add(fpath)
        if i > 0 and entries[i - 1].get("path", "") > fpath:
            order_ok = False
        ffield = f"files[path={fpath}]"
        sha = entry.get("sha256")
        if not isinstance(sha, str) or not re.fullmatch(r"[0-9a-f]{64}", sha):
            fail(failures, rel, ffield + ".sha256", f"expected 64 lowercase hex characters, actual {sha!r}")
        size = entry.get("bytes")
        if not isinstance(size, int) or isinstance(size, bool) or size < 0:
            fail(failures, rel, ffield + ".bytes", f"expected non-negative integer byte count, actual {size!r}")
        if entry.get("as_of") != site.get("as_of"):
            fail(failures, rel, ffield + ".as_of", f"expected {site.get('as_of')!r} from data/site.json field as_of, actual {entry.get('as_of')!r}")
        fp = ROOT / fpath
        if not fp.exists():
            fail(failures, rel, ffield + ".path", f"listed file is missing on disk: {fpath}")
            continue
        actual_raw = fp.read_bytes()
        actual_sha = hashlib.sha256(actual_raw).hexdigest()
        if isinstance(sha, str) and sha != actual_sha:
            fail(failures, rel, ffield + ".sha256", f"index hash {sha} does not match file sha256 {actual_sha}")
        if isinstance(size, int) and size != len(actual_raw):
            fail(failures, rel, ffield + ".bytes", f"index byte count {size} does not match file bytes {len(actual_raw)}")
    missing = sorted(set(served) - seen)
    extra = sorted(seen - set(served))
    for fpath in missing:
        fail(failures, rel, "files", f"missing served data file {fpath} from index entries")
    for fpath in extra:
        fail(failures, rel, f"files[path={fpath}].path", "index entry is not a served data file")
    if not order_ok:
        fail(failures, rel, "files", "entries are not sorted by path")
    if not missing and not extra and not any(rel in f for f in failures):
        if not any(fpath in f for f in failures for fpath in served):
            passes.append(f"PASS product surface: data/index.json lists all {len(served)} served data files (excluding index.json itself) with matching sha256, byte count and as_of {site.get('as_of')}")


def validate_sitemap_and_robots(site, companies, failures, passes):
    expected_urls = [BASE_URL] + [f"{BASE_URL}#company/{c['id']}" for c in companies]
    rel = "sitemap.xml"
    path = ROOT / rel
    sitemap_urls = []
    if not path.exists():
        fail(failures, rel, "file", "missing sitemap.xml")
    else:
        try:
            root = ET.fromstring(path.read_text(encoding="utf-8"))
            ns = "{http://www.sitemaps.org/schemas/sitemap/0.9}"
            locs = []
            for url_el in root.findall(ns + "url"):
                loc_el = url_el.find(ns + "loc")
                last_el = url_el.find(ns + "lastmod")
                loc = (loc_el.text or "").strip() if loc_el is not None else ""
                locs.append(loc)
                if last_el is not None and (last_el.text or "").strip() != site.get("as_of"):
                    fail(failures, rel, f"lastmod[{loc}]", f"expected {site.get('as_of')!r} from data/site.json field as_of, actual {(last_el.text or '').strip()!r}")
            sitemap_urls = locs
            if len(locs) != len(expected_urls):
                fail(failures, rel, "loc", f"expected {len(expected_urls)} URLs (1 root + {len(companies)} company URLs), actual {len(locs)}")
            if len(set(locs)) != len(locs):
                fail(failures, rel, "loc", "sitemap contains duplicate URLs")
            expected_set = set(expected_urls)
            for loc in locs:
                if loc not in expected_set:
                    fail(failures, rel, "loc", f"unexpected or broken URL {loc!r}; expected only the root and valid #company/<id> URLs")
            missing = [u for u in expected_urls if u not in set(locs)]
            for u in missing:
                fail(failures, rel, "loc", f"missing URL {u!r}")
            if not missing and len(locs) == len(expected_urls) and len(set(locs)) == len(locs):
                passes.append(f"PASS product surface: sitemap.xml has {len(locs)} URLs (1 root + {len(companies)} company URLs), all matching data/companies.json ids and data/site.json field as_of")
        except ET.ParseError as e:
            fail(failures, rel, "xml", f"cannot parse sitemap.xml: {e}")

    rel_r = "robots.txt"
    rpath = ROOT / rel_r
    if not rpath.exists():
        fail(failures, rel_r, "file", "missing robots.txt")
    else:
        text = rpath.read_text(encoding="utf-8")
        if f"Sitemap: {BASE_URL}sitemap.xml" not in text:
            fail(failures, rel_r, "sitemap", f"missing 'Sitemap: {BASE_URL}sitemap.xml'")
        missing_b = [u for u in expected_urls if u not in text]
        for u in missing_b:
            fail(failures, rel_r, "company_urls", f"missing listed URL {u!r}")
        if not missing_b:
            passes.append(f"PASS product surface: robots.txt names the sitemap and lists all {len(expected_urls)} URLs (root + {len(companies)} company URLs)")


def validate_site(site, failures, passes):
    rel = "data/site.json"
    sentence = site.get("overview_sentence")
    if not isinstance(sentence, str) or not sentence.strip():
        fail(failures, rel, "overview_sentence", "missing or empty overview sentence")
    else:
        words = sentence.split()
        if len(words) > 40:
            fail(failures, rel, "overview_sentence", f"expected 40 words or fewer, actual {len(words)}")
        elif not sentence.strip().endswith((".", "!", "?")):
            fail(failures, rel, "overview_sentence", "expected one plain sentence ending with a period")
        else:
            passes.append(f"PASS product surface: data/site.json field overview_sentence has {len(words)} words in one sentence")
    limits = site.get("limits")
    if not isinstance(limits, str) or not limits.strip():
        fail(failures, rel, "limits", "missing or empty limits line")
    else:
        words = limits.split()
        if len(words) > 40:
            fail(failures, rel, "limits", f"expected 40 words or fewer, actual {len(words)}")
        elif not limits.strip().lower().startswith("limits:"):
            fail(failures, rel, "limits", "expected line to start with 'Limits:'")
        else:
            passes.append(f"PASS product surface: data/site.json field limits has {len(words)} words and names what the tool does not do")
    app_text = (ROOT / "app.js").read_text(encoding="utf-8")
    for needle, field in (('id="overview-limits"', "limits"), ('D.site.limits', "limits"), ('id="overview-sentence"', "overview_sentence"), ('D.site.overview_sentence', "overview_sentence")):
        if needle not in app_text:
            fail(failures, "app.js", f"overview_{field}", f"missing overview wiring token {needle!r}")


def load_json(rel, failures):
    path = ROOT / rel
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception as e:  # noqa: BLE001
        fail(failures, rel, "json", f"cannot parse file: {e}")
        return None


def validate():
    failures = []
    passes = []
    site = load_json("data/site.json", failures)
    companies_doc = load_json("data/companies.json", failures)
    evidence_doc = load_json("data/evidence.json", failures)
    assets_doc = load_json("data/assets.geo.json", failures)
    checks_doc = load_json("data/physical_checks.json", failures)
    ipo_doc = load_json("data/ipo_pipeline.json", failures)
    if not site or not companies_doc or not evidence_doc or not assets_doc or not checks_doc or not ipo_doc:
        return failures, passes
    companies = companies_doc.get("companies", [])
    if not isinstance(companies, list) or len(companies) != 46:
        fail(failures, "data/companies.json", "companies", f"expected 46 companies, actual {len(companies) if isinstance(companies, list) else 'not a list'}")
        return failures, passes
    validate_site(site, failures, passes)
    node_checks(companies, failures, passes)
    validate_exports(site, companies, evidence_doc, assets_doc, checks_doc, ipo_doc, failures, passes)
    validate_index(site, failures, passes)
    validate_sitemap_and_robots(site, companies, failures, passes)
    return failures, passes


def run_check_only():
    return subprocess.run(
        [sys.executable, str(Path(__file__).resolve()), "--check-only"],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )


def mutation_proof(name, target_rel, mutate, proofs):
    path = ROOT / target_rel
    original = path.read_bytes()
    before = hashlib.sha256(original).hexdigest()
    mutated = mutate(original)
    if mutated == original:
        raise RuntimeError(f"mutation {name} did not change bytes in {target_rel}")
    proc = None
    try:
        if mutated is None:
            path.unlink()
        else:
            path.write_bytes(mutated)
        proc = run_check_only()
    finally:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(original)
    after_raw = path.read_bytes()
    after = hashlib.sha256(after_raw).hexdigest()
    if after != before or after_raw != original:
        raise RuntimeError(f"mutation {name} restore is not byte-equal for {target_rel}: {before} != {after}")
    output = (proc.stdout or "") + (proc.stderr or "")
    lines = [ln for ln in output.splitlines() if ln.startswith("FAIL: ")]
    if proc.returncode != 1:
        raise RuntimeError(f"mutation {name} expected checker exit 1, actual {proc.returncode}; output={output[:500]}")
    expected_part = mutate.expected_part
    hits = [ln for ln in lines if expected_part in ln]
    if not hits:
        raise RuntimeError(f"mutation {name} expected failure containing {expected_part!r}, actual FAIL lines: {lines[:8]}")
    print(f"PROOF {name}: checker exit {proc.returncode}; red line: {hits[0]}")
    print(f"PROOF {name}: restored {target_rel} byte-equal sha256={after}")
    proofs.append(name)


def mutate_delete_company_export(raw):
    return None

mutate_delete_company_export.expected_part = "data/companies/nittetsu-mining.json field file"


def mutate_delete_new_company_export(raw):
    return None

mutate_delete_new_company_export.expected_part = "data/companies/vicat.json field file"


def mutate_corrupt_index_sha(raw):
    doc = json.loads(raw.decode("utf-8"))
    target = None
    for entry in doc.get("files", []):
        if entry.get("path") == "data/site.json":
            target = entry
            break
    if target is None:
        raise RuntimeError("data/index.json has no entry for data/site.json")
    target["sha256"] = "0" * 64
    return encode(doc)

mutate_corrupt_index_sha.expected_part = "data/index.json field files[path=data/site.json].sha256"


def mutate_break_sitemap_url(raw):
    text = raw.decode("utf-8")
    old = f"{BASE_URL}#company/nittetsu-mining"
    if old not in text:
        raise RuntimeError("sitemap target URL for nittetsu-mining not found")
    return text.replace(old, f"{BASE_URL}#company/nittetsu-minng", 1).encode("utf-8")

mutate_break_sitemap_url.expected_part = "sitemap.xml field loc"


def mutate_remove_limits_line(raw):
    doc = json.loads(raw.decode("utf-8"))
    if "limits" not in doc:
        raise RuntimeError("data/site.json has no limits field")
    doc.pop("limits")
    return encode(doc)

mutate_remove_limits_line.expected_part = "data/site.json field limits"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--check-only", action="store_true")
    args = parser.parse_args()
    failures, passes = validate()
    if failures:
        for line in failures:
            print(line)
        print(f"check_product_surface.py: FAIL ({len(failures)} problem(s))")
        return 1
    for line in passes:
        print(line)
    proofs = []
    if not args.check_only:
        try:
            mutation_proof("delete one company export", "data/companies/nittetsu-mining.json", mutate_delete_company_export, proofs)
            mutation_proof("delete one new company export", "data/companies/vicat.json", mutate_delete_new_company_export, proofs)
            mutation_proof("corrupt one index sha256", "data/index.json", mutate_corrupt_index_sha, proofs)
            mutation_proof("break one sitemap URL", "sitemap.xml", mutate_break_sitemap_url, proofs)
            mutation_proof("remove the limits line", "data/site.json", mutate_remove_limits_line, proofs)
        except Exception as e:  # noqa: BLE001
            print(f"FAIL: data/index.json field mutation_proof: {e}")
            print("check_product_surface.py: FAIL (mutation proof did not hold)")
            return 1
    proof_note = "" if args.check_only else f", {len(proofs)} mutation proofs with byte-equal restore"
    print(f"check_product_surface.py: PASS{proof_note}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
