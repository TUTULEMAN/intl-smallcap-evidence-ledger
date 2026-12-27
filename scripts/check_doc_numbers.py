#!/usr/bin/env python3
"""Check every data figure in docs/WALKTHROUGH.md against the live data files.

Each fact maps a wording in the walkthrough to one or more values computed from
data/*.json. If a value in the doc differs from the data, or the wording is gone,
the check names the doc line, the expected value and the actual value.

The module is also imported by scripts/refresh.py to compare figures
and to rewrite only the changed figure substrings.

Run:  python3 scripts/check_doc_numbers.py
Exit 0 = one PASS line. Exit 1 = at least one mismatch.
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DOC = ROOT / "docs" / "WALKTHROUGH.md"


def load(name):
    return json.loads((ROOT / "data" / name).read_text(encoding="utf-8"))


def search(pattern, text, what):
    m = re.search(pattern, text)
    if not m:
        raise SystemExit(f"check_doc_numbers.py: FAIL data file changed, cannot read {what}")
    return m.group(1)


def publish_wording_issues(lines):
    """Check the refresh-and-publish wording in docs/WALKTHROUGH.md.

    Required: the doc says the refresh writes local files only, does not commit
    or push, and that the live URL shows the last published commit. Any sentence
    that says or implies the live URL shows the refresh fails.
    """
    issues = []
    flat = re.sub(r"\s+", " ", "\n".join(l.rstrip("\r\n") for l in lines))
    required = [
        ("refresh writes local files only", "The refresh writes local files only."),
        ("refresh does not commit or push", "It does not commit or push."),
        ("live URL shows last published commit", "The live URL shows the last published commit"),
        ("fresh offline copy is named", "dist/smallcap-codex-offline.html"),
    ]
    for label, phrase in required:
        if phrase not in flat:
            issues.append(
                f'docs/WALKTHROUGH.md: publish wording ({label}): expected "{phrase}", actual "not found"'
            )
    live_re = re.compile(r"\blive\s+(?:URL|site|page)\b", re.I)
    open_re = re.compile(r"\bopen\s+(?:the\s+)?live\s+(?:URL|site|page)\b", re.I)
    then_open_re = re.compile(r"\bthen\s+(?:open|reload|check|read|show|use)\b[^.]*\blive\s+(?:URL|site|page)\b", re.I)
    misleading_re = re.compile(r"\b(?:refresh(?:ed|es)?|fresh|new|latest|current|updated|up.to.date|synced)\b", re.I)
    section = ""
    for no, raw in enumerate(lines, 1):
        line = raw.rstrip("\r\n")
        heading = re.match(r"^#{1,6}\s+(.*)$", line)
        if heading:
            section = heading.group(1).strip().lower()
        for sentence in re.split(r"(?<=[.!?])\s+", line):
            sentence = sentence.strip()
            if not live_re.search(sentence):
                continue
            opens_live = bool(open_re.search(sentence))
            # Opening the live site is fine outside the publish
            # instructions. Inside the refresh section, opening the live
            # site implies it shows the fresh refresh, so that is rejected.
            opens_live_after_refresh = opens_live and (section == "refresh and publish" or bool(then_open_re.search(sentence)))
            implies_fresh = bool(misleading_re.search(sentence)) and not re.search(r"last published commit", sentence, re.I)
            if opens_live_after_refresh or implies_fresh:
                issues.append(
                    f'docs/WALKTHROUGH.md line {no}: publish wording: expected "no sentence says or implies the live URL shows the refresh (keep: The refresh writes local files only. It does not commit or push. The live URL shows the last published commit.)", actual "{sentence}"'
                )
    return issues


def build_facts():
    """Return (checks, data_fails) for the current data files."""
    site = load("site.json")
    comp = load("companies.json")["companies"]
    ev = load("evidence.json")
    rows = ev["rows"]
    assets = load("assets.geo.json")["assets"]
    checks = load("physical_checks.json")
    ipo = load("ipo_pipeline.json")
    ipo_rows = ipo["rows"]
    ipo_countries = sorted({r["country"] for r in ipo_rows})
    ipo_open_approvals = sum(1 for r in ipo_rows if r.get("approval_date") and r.get("staleness") == "open")
    ipo_lapsed_approvals = sum(1 for r in ipo_rows if r.get("approval_date") and r.get("staleness") == "lapsed")
    lifecycle_universe = sum(1 for c in comp if c.get("lifecycle_state") == "in-universe")
    lifecycle_pipeline = sum(1 for r in ipo_rows if r.get("lifecycle_state") == "pipeline")
    lifecycle_exited = sum(1 for c in comp if c.get("lifecycle_state") == "exited")

    countries = sorted({c["country"] for c in comp})
    region_order = [r for r in ("Japan", "Korea", "Europe", "India", "South Asia", "Taiwan", "Thailand", "Malaysia", "Philippines", "Brazil", "Peru", "South Africa", "Middle East", "Africa") if any(c["region"] == r for c in comp)]
    region_count = {r: sum(1 for c in comp if c["region"] == r) for r in region_order}
    new = [r for r in rows if r["date"] > ev["last_review_date"]]
    new_cos = {r["company_id"] for r in new}
    new_countries = sorted({c["country"] for c in comp if c["id"] in new_cos})
    dec_names = ["Enter", "Hold", "Add", "Trim", "Exit"]
    dec = {}
    for key in dec_names:
        rs = [r for r in rows if key in r["decisions"]]
        dec[key] = (
            len(rs),
            len({r["company_id"] for r in rs}),
            sum(1 for r in rs if r["date"] > ev["last_review_date"]),
            sum(1 for r in rs if r["thesis_effect"] == "breaks"),
        )
    assets_cos = {a["company_id"] for a in assets}
    status = {aid: (checks.get("assets", {}).get(aid) or {}).get("status") for aid in [a["id"] for a in assets]}
    checked = sum(1 for s in status.values() if s == "checked")
    unchecked = len(assets) - checked
    onahama = next((a for a in assets if a["id"] == "toho-onahama"), None)
    on = (checks.get("assets", {}).get("toho-onahama") or {})
    on_scenes = ((on.get("stac") or {}).get("scenes_in_window"))
    mc_unverified = [c["name"] for c in comp if not ((c.get("market_cap") or {}).get("value"))]
    method = checks.get("method", "")
    m650 = search(r"within ~(\d+) m", method, "650 m radius from physical_checks.method")
    d90 = search(r"last (\d+) days", method, "90 day window from physical_checks.method")
    exceptions = min(5, len(new))

    data_fails = []
    if not ("no change detection was run" in method.lower() and "no physical change is claimed" in method.lower()):
        data_fails.append("data/physical_checks.json method: expected 'No change detection was run and no physical change is claimed', actual wording does not state it")
    if "physical_changes_claimed" not in checks:
        data_fails.append("data/physical_checks.json: expected physical_changes_claimed field, actual missing")
    if not (len(mc_unverified) == 2 and all(n in " ".join(mc_unverified) for n in ("Ponsse", "Danieli"))):
        data_fails.append(f"data/companies.json: expected market cap not verified for Ponsse and Danieli (2 names), actual {mc_unverified}")
    if new_countries != ["Egypt", "Germany", "Greece", "India", "Italy", "Japan", "Kenya", "Nigeria", "Pakistan", "Peru", "Poland", "Romania", "Saudi Arabia", "South Africa", "Spain", "Switzerland", "Turkey", "United Kingdom"]:
        data_fails.append(f"data/evidence.json: expected new rows in Egypt, Germany, Greece, India, Italy, Japan, Kenya, Nigeria, Pakistan, Peru, Poland, Romania, Saudi Arabia, South Africa, Spain, Switzerland, Turkey and United Kingdom, actual {new_countries}")
    if onahama is None or onahama.get("lat") is None:
        data_fails.append("data/assets.geo.json: expected toho-onahama coordinates, actual missing")
    if on_scenes is None:
        data_fails.append("data/physical_checks.json: expected toho-onahama scenes_in_window, actual missing")
    if not ipo_rows or len({r.get("id") for r in ipo_rows}) != len(ipo_rows):
        data_fails.append("data/ipo_pipeline.json: expected non-empty rows with unique ids, actual missing rows or duplicate ids")

    chk = []

    def add(label, pattern, expected, fields=None):
        if isinstance(expected, (list, tuple)):
            expected = tuple(str(x) for x in expected)
            fields = fields or [str(i + 1) for i in range(len(expected))]
        else:
            expected = str(expected)
        chk.append({"label": label, "pattern": pattern, "expected": expected, "fields": fields})

    add("data as-of date", r"data as-of date is \*\*(\d{4}-\d{2}-\d{2})\*\*", site["as_of"])
    add("last review date", r"last review date is \*\*(\d{4}-\d{2}-\d{2})\*\*", ev["last_review_date"])
    add("next Monday pack date", r"next Monday pack date is \*\*(\d{4}-\d{2}-\d{2})\*\*", site["next_review_date"])
    add("new evidence rows", r"\*\*(\d+)\*\* new evidence rows since the last review", len(new))
    add("companies in starter universe", r"\*\*(\d+)\*\* companies in the starter universe", len(comp))
    add("countries covered", r"\*\*(\d+)\*\* countries \(", len(countries))
    region_pat = r"\(" + ", ".join(r"(\d+) " + re.escape(r) for r in region_order[:-1]) + (", " if len(region_order) > 1 else "") + r"(\d+) " + re.escape(region_order[-1]) + r"\)"
    add("companies by region", region_pat, tuple(region_count[r] for r in region_order), region_order)
    add("cited rows in total", r"\*\*(\d+)\*\* cited evidence rows in total", len(rows))
    add("assets with scenes / registered", r"\*\*(\d+)/(\d+)\*\* registered assets", (checked, len(assets)), ["with scenes", "registered"])
    add("point radius", r"within about (\d+) m of (?:a|the) (?:geocoded|recorded) point", m650)
    add("lookback days", r"in the last (\d+) days", d90)
    add("physical changes claimed", r"\*\*(\d+)\*\* physical changes claimed", checks.get("physical_changes_claimed"))
    add("ranked new rows", r"Below the cards, the (\d+) new rows are ranked", len(new))
    add("new rows touching companies", r"ranked\. They touch (\d+) companies", len(new_cos))
    for c in comp:
        if c["id"] in new_cos:
            add(f"new row company name {c['id']}", "(" + re.escape(c["name"]) + ")", c["name"])
    new_country_phrase = ", ".join(new_countries[:-1]) + " and " + new_countries[-1]
    add("new rows in countries", rf"in (\d+) countries, {re.escape(new_country_phrase)}", len(new_countries))
    for key in dec_names:
        add(
            f"decision view {key}",
            rf"- \*\*{key}\*\* asks: .*?The view has \*\*(\d+)\*\* rows, \*\*(\d+)\*\* companies, \*\*(\d+)\*\* new rows?, \*\*(\d+)\*\* break a thesis line",
            dec[key],
            ["rows", "companies", "new rows", "break rows"],
        )
    add("Evidence Ledger rows", r"\*\*Evidence Ledger\*\* \(\*\*(\d+)\*\* rows", len(rows))
    add("Thesis contract cards", r"\*\*Thesis contracts\*\* has \*\*(\d+)\*\* company cards", len(comp))
    add("Daily exception items", r"\*\*Daily exceptions\*\* shows \*\*(\d+)\*\* items today", exceptions)
    add("Monday review date", r"Review date \*\*(\d{4}-\d{2}-\d{2})\*\*", site["next_review_date"])
    add("Monday window start", r"window runs since \*\*(\d{4}-\d{2}-\d{2})\*\*", ev["last_review_date"])
    add("Monday pack physical-evidence cards", r"Section 07 shows \*\*(\d+)\*\* physical-evidence cards", min(3, checked))
    add(
        "Monday pack section 01",
        r"Section 01 states \*\*(\d+)\*\* companies across \*\*(\d+)\*\* countries and \*\*(\d+)\*\* cited evidence rows, with \*\*(\d+)\*\* new rows touching \*\*(\d+)\*\* companies and \*\*(\d+)\*\* countries",
        (len(comp), len(countries), len(rows), len(new), len(new_cos), len(new_countries)),
        ["companies", "countries", "rows", "new rows", "new companies", "new countries"],
    )
    add("Physical Reality assets and companies", r"\*\*(\d+)\*\* registered assets across \*\*(\d+)\*\* companies", (len(assets), len(assets_cos)), ["registered assets", "companies"])
    add("assets with scenes", r"\*\*(\d+)\*\* have free Sentinel-2 L2A scenes", checked)
    add("assets without image check", r'\*\*(\d+)\*\* are marked "asset registered, no free image check yet"', unchecked)
    add("physical check as-of wording", r"check ran as of \*\*(the timestamp shown on the page)\*\*", "the timestamp shown on the page")
    if onahama is not None and onahama.get("lat") is not None:
        add("Onahama point", r"\*\*(\d+\.\d{4}) N, (\d+\.\d{4}) E\*\*", (f"{onahama['lat']:.4f}", f"{onahama['lon']:.4f}"), ["lat", "lon"])
    if on_scenes is not None:
        add("Onahama scenes", r"shows \*\*(\d+)\*\* scenes in its 90-day window", on_scenes)
    add("market cap not verified", r"\*\*(\d+)\*\* names \(Ponsse and Danieli\) show market cap not verified", len(mc_unverified))
    add("IPO pipeline rows", r"\*\*IPO pipeline\*\*\. The watch lists \*\*(\d+)\*\* companies with a filed or approved IPO", len(ipo_rows))
    add(
        "IPO pipeline countries",
        r"filed or approved IPO in \*\*(\d+)\*\* countries: ([^.]+)\.",
        (len(ipo_countries), ", ".join(ipo_countries[:-1]) + " and " + ipo_countries[-1]),
        ["countries", "country list"],
    )
    add("IPO pipeline as-of date", r"watch as-of date is \*\*(\d{4}-\d{2}-\d{2})\*\*", ipo["as_of"])
    add(
        "IPO approval rows open and lapsed",
        r"At the watch date, \*\*(\d+)\*\* approval rows are open and \*\*(\d+)\*\* is lapsed",
        (ipo_open_approvals, ipo_lapsed_approvals),
        ["open", "lapsed"],
    )
    add(
        "lifecycle counts in footer and docs",
        r"The footer shows \*\*(\d+)\*\* companies in the Universe, \*\*(\d+)\*\* in the Pipeline and \*\*(\d+)\*\* in Exited",
        (lifecycle_universe, lifecycle_pipeline, lifecycle_exited),
        ["Universe", "Pipeline", "Exited"],
    )
    add("Universe view count", r"Open \*\*Universe\*\*[^\n]*?it lists \*\*(\d+)\*\* companies with lifecycle state", lifecycle_universe)
    add("Pipeline view count", r"Open \*\*Pipeline\*\*[^\n]*?it lists \*\*(\d+)\*\* pipeline rows with lifecycle state", lifecycle_pipeline)
    add("Exited view count", r"Open \*\*Exited\*\*[^\n]*?it lists \*\*(\d+)\*\* companies with lifecycle state", lifecycle_exited)
    return chk, data_fails


def mismatch_label(m):
    return m["label"] + (f" ({m['field']})" if m["field"] else "")


def mismatch_message(m):
    return f"docs/WALKTHROUGH.md line {m['line_no']}: {mismatch_label(m)}: expected {m['new']}, actual {m['old']}"


def evaluate(lines, checks):
    """Compare doc lines with fact checks.

    Returns (mismatches, missing, matched). Each mismatch is a dict with
    line_no, label, field, old, new, start, end and line (text without newline).
    """
    mismatches, missing = [], []
    matched = 0
    for no, raw in enumerate(lines, 1):
        line = raw.rstrip("\r\n")
        for m in re.finditer(r"\b\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z\b", line):
            missing.append(f"docs/WALKTHROUGH.md line {no}: moving physical-check timestamp: expected no hard-coded check timestamp, actual {m.group(0)}")
    for c in checks:
        hits = []
        for no, raw in enumerate(lines, 1):
            line = raw.rstrip("\r\n")
            for m in re.finditer(c["pattern"], line):
                hits.append((no, line, m))
        if not hits:
            exp = "/".join(c["expected"]) if isinstance(c["expected"], tuple) else c["expected"]
            missing.append(f"docs/WALKTHROUGH.md: {c['label']}: expected {exp}, actual not found on any line")
            continue
        for no, line, m in hits:
            groups = m.groups()
            exp = c["expected"]
            if isinstance(exp, tuple):
                for gi, (name, e) in enumerate(zip(c["fields"], exp)):
                    matched += 1
                    a = groups[gi]
                    if a != e:
                        s, en = m.span(gi + 1)
                        mismatches.append({
                            "line_no": no, "label": c["label"], "field": name,
                            "old": a, "new": e, "start": s, "end": en, "line": line,
                        })
            else:
                matched += 1
                a = groups[0]
                if a != exp:
                    s, en = m.span(1)
                    mismatches.append({
                        "line_no": no, "label": c["label"], "field": None,
                        "old": a, "new": exp, "start": s, "end": en, "line": line,
                    })
    missing.extend(publish_wording_issues(lines))
    return mismatches, missing, matched


def main():
    if not DOC.exists():
        print("check_doc_numbers.py: FAIL docs/WALKTHROUGH.md not found")
        return 1
    lines = DOC.read_text(encoding="utf-8").splitlines()
    checks, data_fails = build_facts()
    mismatches, missing, matched = evaluate(lines, checks)
    fails = list(data_fails) + missing + [mismatch_message(m) for m in mismatches]
    if fails:
        for f in fails:
            print("FAIL:", f)
        print(f"check_doc_numbers.py: FAIL ({len(fails)} mismatches, {len(checks)} facts checked)")
        return 1
    print(f"check_doc_numbers.py: PASS ({len(checks)} facts, {matched} values matched live data)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
