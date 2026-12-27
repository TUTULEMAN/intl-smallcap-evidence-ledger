#!/usr/bin/env python3
"""Check the real Evidence Ledger search filter and the named lifecycle views.

The check loads index.html and app.js from a local server in headless Chromium,
types each query into the real #f-text search input, and compares the rendered
table rows with rows derived from data/evidence.json and data/companies.json:

  * "South Africa" returns the rows of companies whose country is South Africa,
  * "SIX" returns the rows on the SIX Swiss Exchange (and any rows already
    matched by the other searchable fields),
  * "BME" returns the rows on BME Madrid,
  * a nonsense query returns 0 rows and the no-match message.

It then opens the named Universe, Pipeline and Exited views from their URL hash
(#universe, #pipeline, #exited) and by tab click, and checks the heading, active
tab, row count, heading count and footer counts against the data. It also serves
a temporary fixture with one listed pipeline row and checks that the listed row
stays in the Pipeline view with a listed label and its ledger link, and that the
same company appears in Universe naming the pipeline row it came from.

It calls the real filter through the page input, not a copy of the filter.
Exit 1 names each query, expected row ids and actual row ids. Browser mode
needs Node with Playwright and Chromium (same setup as check_ui_states.py).
Run:  python3 scripts/check_search_fields.py
"""
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS))
import check_live_figures as clf  # noqa: E402

QUERIES = [
    {"query": "South Africa", "kind": "country", "label": "country search"},
    {"query": "SIX", "kind": "exchange", "label": "exchange search"},
    {"query": "BME", "kind": "exchange", "label": "exchange search"},
    {"query": "zzzz-no-such-company-or-exchange", "kind": "nonsense", "label": "nonsense query"},
]


def field_hits(docs, query):
    """Return (expected ids, country ids, exchange ids) for one query."""
    q = str(query).strip().lower()
    companies = {c["id"]: c for c in docs["companies"]["companies"]}
    expected, country_ids, exchange_ids = [], [], []
    for r in docs["evidence"]["rows"]:
        c = companies.get(r["company_id"], {})
        fields = [
            c.get("name"), c.get("ticker"), c.get("sector"),
            r.get("event_type"), r.get("category"), r.get("summary_en"), r.get("magnitude_text"),
            c.get("country"), c.get("exchange"),
        ]
        hay = " ".join("" if x is None else str(x) for x in fields).lower()
        if q and q in hay:
            expected.append(r["id"])
        if q and q in str(c.get("country") or "").lower():
            country_ids.append(r["id"])
        if q and q in str(c.get("exchange") or "").lower():
            exchange_ids.append(r["id"])
    return sorted(expected), sorted(country_ids), sorted(exchange_ids)


def ids_text(ids):
    return f"{len(ids)} row(s): " + (" ".join(ids) if ids else "none")


def main():
    runner = SCRIPTS / "search_fields_runner.js"
    if not runner.is_file():
        print(f"check_search_fields.py: FAIL (missing runner {runner})")
        return 1
    pw, acorn = clf.ensure_modules()
    if not pw or not acorn:
        print("check_search_fields.py: FAIL (Node packages playwright and acorn are not available)")
        return 1
    env = clf.build_env(pw, acorn)
    docs = {
        "companies": json.loads((ROOT / "data" / "companies.json").read_text(encoding="utf-8")),
        "evidence": json.loads((ROOT / "data" / "evidence.json").read_text(encoding="utf-8")),
        "ipo": json.loads((ROOT / "data" / "ipo_pipeline.json").read_text(encoding="utf-8")),
    }
    payload = json.dumps([q["query"] for q in QUERIES])
    ipo_rows = docs["ipo"]["rows"]
    companies = docs["companies"]["companies"]
    listed_pipeline = next((r for r in ipo_rows if not r.get("became_company_id")), ipo_rows[0])
    listed_company = next((c for c in companies if not c.get("from_pipeline_id") and c.get("lifecycle_state") == "in-universe"), companies[0])
    listed_arg = json.dumps({"companyId": listed_company["id"], "pipelineId": listed_pipeline["id"]})
    try:
        r = subprocess.run(
            ["node", str(runner), str(ROOT), payload, listed_arg],
            capture_output=True, text=True, env=env, timeout=180,
        )
    except FileNotFoundError:
        print("check_search_fields.py: FAIL (node not found on PATH)")
        return 1
    except subprocess.TimeoutExpired:
        print("check_search_fields.py: FAIL (headless Chromium search check timed out after 180 seconds)")
        return 1
    if r.returncode != 0 or not (r.stdout or "").strip():
        tail = ((r.stderr or "") + "\n" + (r.stdout or "")).strip().splitlines()
        msg = tail[-1] if tail else "no output"
        print(f"check_search_fields.py: FAIL (runner exit {r.returncode}: {msg[:500]})")
        return 1
    try:
        data = json.loads(r.stdout)
    except json.JSONDecodeError as e:
        print(f"check_search_fields.py: FAIL (cannot parse runner output: {e})")
        return 1
    by_query = {str(x.get("query")): x for x in data.get("results", []) if isinstance(x, dict)}
    failures = []
    passes = []
    for item in QUERIES:
        q = item["query"]
        kind = item["kind"]
        label = item["label"]
        res = by_query.get(q)
        expected, country_ids, exchange_ids = field_hits(docs, q)
        if kind == "nonsense":
            expected = []
        if not res:
            failures.append(f'[{label}] query="{q}" expected="{ids_text(expected)}" actual="no result from the page" - query was not run in the ledger search input')
            continue
        actual = sorted(str(x) for x in res.get("ids") or [])
        shown = str(res.get("shown") or "")
        input_value = str(res.get("input") or "")
        low = q.lower()
        if input_value != q:
            failures.append(f'[{label}] query="{q}" expected="search input value {q}" actual="{input_value}" - input value did not stick')
            continue
        if kind == "country":
            if not country_ids:
                failures.append(f'[{label}] query="{q}" expected="at least one South African row in data" actual="no country match in data" - check fixture')
                continue
            if actual != expected:
                missing = [x for x in expected if x not in actual]
                extra = [x for x in actual if x not in expected]
                detail = []
                if missing:
                    detail.append("missing " + " ".join(missing))
                if extra:
                    detail.append("extra " + " ".join(extra))
                failures.append(
                    f'[{label}] query="{q}" expected="{ids_text(expected)}" actual="{ids_text(actual)}" '
                    f'- query did not return the South African rows ({"; ".join(detail)})'
                )
                continue
        elif kind == "exchange":
            if not exchange_ids:
                failures.append(f'[{label}] query="{q}" expected="at least one row on an exchange matching {q}" actual="no exchange match in data" - check fixture')
                continue
            missing_exchange = [x for x in exchange_ids if x not in actual]
            missing = [x for x in expected if x not in actual]
            extra = [x for x in actual if x not in expected]
            if missing_exchange or actual != expected:
                detail = []
                if missing_exchange:
                    detail.append("missing exchange rows " + " ".join(missing_exchange))
                if missing:
                    detail.append("missing " + " ".join(missing))
                if extra:
                    detail.append("extra " + " ".join(extra))
                failures.append(
                    f'[{label}] query="{q}" expected="{ids_text(expected)}" actual="{ids_text(actual)}" '
                    f'- query did not return the rows on that exchange ({"; ".join(detail)})'
                )
                continue
        else:
            if actual or shown != "0" or not res.get("empty"):
                failures.append(
                    f'[{label}] query="{q}" expected="0 rows and the no-match message" '
                    f'actual="{ids_text(actual)}; shown={shown!r}; empty_message={bool(res.get("empty"))}" '
                    f'- a nonsense query must return 0 rows'
                )
                continue
        if shown != str(len(actual)):
            failures.append(
                f'[{label}] query="{q}" expected="shown count {len(actual)}" actual="{shown}" '
                f'- displayed count differs from the rendered rows'
            )
            continue
        extra_note = ""
        if kind == "country":
            extra_note = f"; all {len(country_ids)} South African row(s) shown"
        if kind == "exchange":
            extra_note = f"; all {len(exchange_ids)} row(s) on an exchange matching {q} shown"
        passes.append(f'[{label}] query="{q}" -> {ids_text(actual)}{extra_note}')
    counts = {
        "universe": sum(1 for c in companies if c.get("lifecycle_state") == "in-universe"),
        "pipeline": len(ipo_rows),
        "exited": sum(1 for c in companies if c.get("lifecycle_state") == "exited"),
    }
    labels = {"universe": "Universe", "pipeline": "Pipeline", "exited": "Exited"}
    noun = {"universe": "companies", "pipeline": "pipeline rows", "exited": "companies"}
    empty_sentence = {
        "universe": "No company has lifecycle state in-universe.",
        "pipeline": "No pipeline row is recorded.",
        "exited": "No company is marked exited.",
    }
    footer_want = f"Universe: {counts['universe']} · Pipeline: {counts['pipeline']} · Exited: {counts['exited']}"
    named = {str(x.get("view")): x for x in data.get("namedViews", []) if isinstance(x, dict)}
    for v in ("universe", "pipeline", "exited"):
        label = f"named view {v}"
        res = named.get(v)
        want_h1 = labels[v]
        want_rows = counts[v]
        want_count = f"{want_rows} {noun[v]}"
        if not res:
            failures.append(f'[{label}] expected="view {v} opened from #{v} and by tab click" actual="no result from the page"')
            continue
        deep_actual = f'hash={res.get("hash")!r} h1={res.get("h1")!r} active={res.get("activeTab")!r} rows={res.get("rows")!r} count={res.get("h2Count")!r}'
        deep_ok = (
            res.get("hash") == "#" + v
            and res.get("h1") == want_h1
            and res.get("activeTab") == v
            and res.get("rows") == want_rows
            and res.get("h2Count") == want_count
            and footer_want in str(res.get("footer") or "")
        )
        if not deep_ok:
            failures.append(
                f'[{label}] expected="#{v} -> H1 {want_h1!r}, active tab {v!r}, {want_rows} row(s), count {want_count!r}, footer contains {footer_want!r}" '
                f'actual="{deep_actual} footer={res.get("footer")!r}" - named view URL did not render from data'
            )
            continue
        if want_rows == 0 and empty_sentence[v] not in str(res.get("text") or ""):
            failures.append(
                f'[{label}] expected="empty view states {empty_sentence[v]!r}" actual="{str(res.get("text"))[:160]!r}" - empty view copy missing'
            )
            continue
        tab = res.get("viaTab") if isinstance(res.get("viaTab"), dict) else {}
        tab_ok = tab.get("hash") == "#" + v and tab.get("h1") == want_h1 and tab.get("activeTab") == v
        if not tab_ok:
            failures.append(
                f'[{label}] expected="tab click writes #{v} and shows H1 {want_h1!r}" '
                f'actual="hash={tab.get("hash")!r} h1={tab.get("h1")!r} active={tab.get("activeTab")!r}" - named view tab did not update the URL'
            )
            continue
        passes.append(
            f'[named view] #{v} and tab -> H1 "{want_h1}", {want_rows} row(s), count "{want_count}", footer contains "{footer_want}"'
        )
    lp = data.get("listedProof") if isinstance(data.get("listedProof"), dict) else None
    if not lp:
        failures.append('[listed proof] expected="one listed pipeline row in a temporary fixture" actual="no listed proof result from the page" - listed row proof did not run')
    else:
        pipe = lp.get("pipeline") if isinstance(lp.get("pipeline"), dict) else {}
        uni = lp.get("universe") if isinstance(lp.get("universe"), dict) else {}
        p_links = pipe.get("links") if isinstance(pipe.get("links"), list) else []
        u_links = uni.get("links") if isinstance(uni.get("links"), list) else []
        has_ledger_link = any(l.get("href") == "#universe" and l.get("text") == lp.get("companyId") for l in p_links)
        has_pipeline_link = any(l.get("href") == "#pipeline" and l.get("text") == lp.get("pipelineId") for l in u_links)
        listed_text = str(pipe.get("rowText") or "").lower()
        pipe_ok = (
            pipe.get("rows") == len(ipo_rows)
            and pipe.get("rowId") == listed_pipeline["id"]
            and "listed" in listed_text
            and "in-universe" in listed_text
            and has_ledger_link
        )
        uni_ok = (
            uni.get("rows") == counts["universe"]
            and lp.get("pipelineId") in str(uni.get("rowText") or "")
            and has_pipeline_link
        )
        if pipe_ok and uni_ok:
            passes.append(
                f'[listed proof] listed row {lp.get("pipelineId")} stays in Pipeline with a listed label and lifecycle_state in-universe, '
                f'ledger link #universe -> {lp.get("companyId")}; same company in Universe names {lp.get("pipelineId")}'
            )
        else:
            failures.append(
                f'[listed proof] expected="listed row {lp.get("pipelineId")} stays in Pipeline ({len(ipo_rows)} rows) with a listed label, in-universe and ledger link {lp.get("companyId")}; '
                f'same company in Universe names {lp.get("pipelineId")}" '
                f'actual="pipeline rows={pipe.get("rows")} rowId={pipe.get("rowId")!r} rowText={str(pipe.get("rowText"))[:180]!r} links={p_links!r}; universe rows={uni.get("rows")} rowText={str(uni.get("rowText"))[:180]!r} links={u_links!r}" '
                f'- a listed row must keep its pipeline history and ledger link'
            )
    errors = data.get("errors") or []
    for e in errors[:10]:
        failures.append(f'[page] expected="no console or page error" actual="{str(e)[:240]}" - browser reported an error')
    for line in passes:
        print(f"check_search_fields.py: PASS {line}")
    for line in failures:
        print(f"check_search_fields.py: FAIL {line}")
    if failures:
        print(f"check_search_fields.py: FAIL ({len(passes)} passed, {len(failures)} failed, {len(errors)} browser error(s))")
        return 1
    summary = ", ".join(f"{q['query']} -> {by_query[q['query']]['shown']}" for q in QUERIES)
    print(
        f"check_search_fields.py: PASS ({len(QUERIES)} queries typed into the real ledger search input in headless Chromium; "
        f"{summary}; named views Universe, Pipeline and Exited opened from #universe, #pipeline and #exited and by tab click with data counts and footer counts; "
        f"listed row {listed_pipeline['id']} stays in Pipeline with a listed label and ledger link and the same company in Universe names it; 0 browser errors)"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
