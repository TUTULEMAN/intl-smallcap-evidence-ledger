#!/usr/bin/env python3
"""Offline data and publication checks for Smallcap Codex.

Checks:
  * schema and required fields on every evidence row, company and asset
  * starter universe size and country spread (Japan, Korea, Europe, India; at least 10 names)
  * every evidence row cites an https primary source and carries a date, confidence and decision
  * no placeholder text or invented "TBD" values
  * physical checks exist for every registered asset
  * no email address or phone number in any published file (US, European, Japanese and Korean layouts)
  * required public labels are present in index.html
Exit code 0 = all checks passed.
"""
import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DECISIONS = {"Enter", "Hold", "Add", "Trim", "Exit"}
CONF = {"High", "Medium", "Low"}
EFFECT = {"confirms", "breaks", "watch", "neutral"}
PLACEHOLDER = re.compile(r"\b(TBD|TODO|placeholder|lorem ipsum|example\.com|xxx)\b", re.I)
ALLOWED_OWNER_MAILING_ADDRESS = "Chicago, Illinois, USA"
STREET_ADDRESS_RE = re.compile(
    r"\b\d{1,6}\s+(?:[NSEW]\.?\s+)?(?:[A-Za-z0-9][A-Za-z0-9.'-]*\s+){1,3}"
    r"(?:Street|St|Road|Rd|Avenue|Ave|Boulevard|Blvd|Drive|Dr|Lane|Ln|Way|Court|Ct|Place|Pl|Parkway|Pkwy|Highway|Hwy|Terrace|Close|Crescent|Quay|Square|Row)\b\.?",
    re.I,
)
UNIT_ADDRESS_RE = re.compile(
    r"\b(?:Unit|Apt|Apartment|Suite|Ste)\b\.?\s*#?\s*(?=[A-Za-z0-9-]*\d)[A-Za-z0-9-]+\b",
    re.I,
)
US_STATE_ZIP_RE = re.compile(r"\b[A-Z]{2}\s+\d{5}(?:-\d{4})?\b")


def street_address_shapes(text):
    """Return (kind, match) for street-address shapes in text."""
    hits = []
    for kind, rx in (
        ("street number plus street name", STREET_ADDRESS_RE),
        ("unit", UNIT_ADDRESS_RE),
        ("state plus ZIP", US_STATE_ZIP_RE),
    ):
        for m in rx.finditer(text):
            hits.append((kind, m.group(0)))
    return hits
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
PHONE = re.compile(r"(?:\+\d{1,3}[\s.-]?)?(?:\(\d{2,4}\)[\s.-]?)?\d{3}[\s.-]\d{3}[\s.-]\d{4}\b")
# Japanese and Korean layouts: 03-1234-5678, 0246-54-4111, 0120-123-456, +81 3 1234 5678,
# 02-123-4567, 010-1234-5678, 031-123-4567, +82 2 123 4567
PHONE_JPKR = re.compile(
    r"(?<!\d)(?:"
    r"\+?81[\s-]?\d{1,4}[\s-]\d{1,4}[\s-]\d{3,4}"
    r"|0\d{1,4}-\d{1,4}-\d{3,4}"
    r"|0\d{1,4}\(\d{1,4}\)\d{3,4}"
    r"|\+?82[\s-]?(?:0)?\d{1,2}[\s-]\d{3,4}[\s-]\d{4}"
    r"|0\d{1,2}-\d{3,4}-\d{4}"
    r")(?!\d)"
)
DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
PLANT_STATE_RE = re.compile(
    r"\b(stopped|idle|idled|paused|offline|restarted|demothballed|running|closed|damaged|expanded|halted|operating|suspended|mothballed|ramping|shut)\b",
    re.I,
)
# Financial, dividend and programme phrases that use a plant-state word but do not
# assert that a physical plant or asset is in that operating state.
NON_PLANT_PHRASES = [
    r"\boperating\s+(?:profits?|margins?|cash\s+flows?|funds?|costs?|expenses?|income|loss(?:es)?|revenues?|results?|performance|leverage|activities|subsidiary|subsidiaries|business|segment|profitability|eps|ebitda?)\b",
    r"\boperating\s+suspension\b",
    r"\bsuspended\s+(?:dividend|dividends|payments?|buyback|share\s+buyback)\b",
    r"\bdividends?\s+(?:was\s+|were\s+|is\s+|are\s+|has\s+been\s+|have\s+been\s+)?suspended\b",
    r"\bexpanded\s+(?!\s*(?:its\s+|the\s+)?(?:capacity|production|output)\b)(?:its\s+|the\s+)?(?:[a-z]?\d+\s+)?(?:savings\s+)?(?:programme|program|target|authorisation|authorization|(?:share\s+)?buyback)\b",
    r"\b(?:share\s+)?buybacks?\b[^.;]{0,30}\bpaused\b",
    r"\bdividends?\b[^.;]{0,30}\bpaused\b",
    r"\bimpairment\b[^.;]{0,80}\bmothballed\b",
]
NON_PLANT_RES = [re.compile(p, re.I) for p in NON_PLANT_PHRASES]
ASSET_NAME_STOP = {
    "plant", "plants", "mine", "mines", "factory", "factories", "site", "sites", "works",
    "refinery", "refineries", "complex", "fabrication", "facility", "facilities",
    "registered", "office", "industrial", "property", "brick", "steel", "integrated",
    "steelworks", "cement", "quarry", "terminal", "and", "the", "of",
}
SOURCE_COUNT_RE = re.compile(
    r"\b(one|two|three|four|five|six|seven|eight|nine|ten|both|[1-9]|10)\s+"
    r"(?:(?:cited|linked|separate|company|primary|annual|press|stock\s+exchange)\s+)*"
    r"(releases?|sources?|filings?|notices?|links?|pages?)\b",
    re.I,
)
WORD_NUMBER = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
    "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10, "both": 2,
}


def geocode_method_expectation(checks):
    """Derive the method introduction from stored point_source values."""
    checked = [ch for ch in (checks.get("assets") or {}).values() if ch.get("status") == "checked"]
    nominatim = [ch for ch in checked if re.search(r"openstreetmap\s+nominatim", str(ch.get("point_source") or ""), re.I)]
    other = [ch for ch in checked if ch not in nominatim]
    srcs = [str(ch.get("point_source") or "") for ch in other]
    categories = []

    def add(name, cond):
        if cond and name not in categories:
            categories.append(name)

    known = [
        ("official site map", r"official.*(?:site|plant|domestic).*map|official.*page\s+map\s+point"),
        ("public map place data", r"public\s+map\s+place\s+data"),
        ("Global Energy Monitor wiki", r"global\s+energy\s+monitor"),
        ("GLEIF", r"\bgleif\b"),
        ("a Géorisques regulator record", r"géorisques|georisques"),
    ]
    for name, rx in known:
        add(name, any(re.search(rx, s, re.I) for s in srcs))
    for s in srcs:
        if not any(re.search(rx, s, re.I) for _, rx in known):
            add(s, True)
    method_categories = list(categories)
    if method_categories and method_categories[0] == "official site map":
        method_categories[0] = "an official site map"
    if len(method_categories) == 1:
        phrase = method_categories[0]
    elif len(method_categories) > 1:
        phrase = ", ".join(method_categories[:-1]) + " or " + method_categories[-1]
    else:
        phrase = ""
    if nominatim and other:
        expected_intro = (
            f"Use recorded coordinates where present (from {phrase}, named per asset); "
            "otherwise geocode the published address once with OpenStreetMap Nominatim (ODbL)."
        )
    elif other:
        expected_intro = f"Use recorded coordinates where present (from {phrase}, named per asset)."
    elif nominatim:
        expected_intro = "Geocode the published address once with OpenStreetMap Nominatim (ODbL)."
    else:
        expected_intro = ""
    return len(nominatim), len(other), categories, expected_intro

errors, warnings, passed = [], [], []


def ok(msg):
    passed.append(msg)


def err(msg):
    errors.append(msg)


def load(name):
    return json.loads((ROOT / "data" / name).read_text(encoding="utf-8"))


def rendered_text_fields():
    """Read the one rendered string field list declared in app.js render code."""
    src = (ROOT / "app.js").read_text(encoding="utf-8")
    m = re.search(
        r"/\* RENDERED_TEXT_FIELDS_BEGIN \*/\s*const RENDERED_TEXT_FIELDS\s*=\s*(\{[\s\S]*?\});\s*/\* RENDERED_TEXT_FIELDS_END \*/",
        src,
    )
    if not m:
        raise ValueError("app.js RENDERED_TEXT_FIELDS block not found")
    data = json.loads(m.group(1))
    for key in ("data/companies.json", "data/assets.geo.json"):
        if not isinstance(data.get(key), list) or not data[key]:
            raise ValueError(f"app.js RENDERED_TEXT_FIELDS missing {key}")
    return data


def field_strings(obj, path):
    """Yield string values for a dotted field path, including lists of strings or objects."""
    parts = str(path).split(".")

    def rec(cur, idx):
        if idx == len(parts):
            if isinstance(cur, str):
                yield cur
            elif isinstance(cur, list):
                for item in cur:
                    if isinstance(item, str):
                        yield item
            return
        part = parts[idx]
        if isinstance(cur, dict):
            yield from rec(cur.get(part), idx + 1)
        elif isinstance(cur, list):
            for item in cur:
                yield from rec(item, idx)

    yield from rec(obj, 0)


SELF_ASSERTED_SOURCE_RE = re.compile(
    r"self[\s_-]*asserted|self[\s_-]*reported|\btest\s+record\b|\btest\s+only\b|\bdummy\b|\bplaceholder\b|"
    r"\bsynthetic\b|\bmanual(?:ly)?\s+(?:asserted|entered|set|record)\b|\bhand[\s_-]*set\b|\bunsourced\b|"
    r"\bno\s+source\b|\bn/?a\b|\bunknown\s+source\b",
    re.I,
)
VERIFIABLE_SOURCE_KIND_RE = re.compile(
    r"\b(?:document|filing|annual\s+report|report|prospectus|accounts|statement|10-[kq]|8-k|20-f|6-k|pdf)\b",
    re.I,
)
SOURCE_LOCATOR_RE = re.compile(
    r"https?://\S+|\b(?:p\.?|page)\s*\d+\b|\baccession\b|\bfiling\s+(?:no\.?|number)\b|\b\d{4}-\d{2}-\d{2}\b",
    re.I,
)
ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}")


def observation_source_text(rec):
    bits = []
    for key in ("source", "source_url", "url", "document", "filing", "report", "source_note"):
        val = rec.get(key)
        if isinstance(val, str) and val.strip():
            bits.append(val.strip())
    page = rec.get("page")
    if isinstance(page, (int, str)) and str(page).strip():
        bits.append("page " + str(page).strip())
    return " | ".join(bits)


def observation_source_issues(rec):
    """Return problems with an observation source; empty means verifiable."""
    if not isinstance(rec, dict):
        return ["observation record missing"]
    issues = []
    observed_at = rec.get("observed_at") or rec.get("date")
    has_valid_date = isinstance(observed_at, str) and bool(ISO_DATE_RE.match(observed_at.strip()))
    if not has_valid_date:
        issues.append("observed date missing (expected YYYY-MM-DD)")
    text = observation_source_text(rec)
    if not text:
        issues.append(
            "source missing; expected a verifiable source (document, filing, report page, or dated observation with a link)"
        )
        return issues
    if SELF_ASSERTED_SOURCE_RE.search(text):
        issues.append(
            "self-asserted source rejected: expected a verifiable source (document, filing, report page, "
            f"or dated observation with a link); actual={text!r}"
        )
    has_link = bool(re.search(r"https?://\S+", text, re.I))
    if has_link:
        if not has_valid_date:
            issues.append("dated observation with a link needs an observed_at/date")
    else:
        if not VERIFIABLE_SOURCE_KIND_RE.search(text):
            issues.append(
                "source is not a document, filing, report page, or dated observation with a link; "
                f"actual={text!r}"
            )
        elif not SOURCE_LOCATOR_RE.search(text):
            issues.append(
                "source names no report page, filing identifier, date, or link; "
                f"actual={text!r}"
            )
    return issues


def observation_state_claims(ch):
    """Return (set of observed state words, record) for a real observation record.

    Availability (status checked) is not an observation of plant state. Backing
    must come from a recorded observation with observed states, a verifiable
    source (document, filing, report page, or dated observation with a link)
    and a date. A self-asserted source is rejected.
    """
    if not isinstance(ch, dict) or ch.get("status") != "checked":
        return None
    rec = ch.get("observation") if isinstance(ch.get("observation"), dict) else ch.get("state_observation")
    if not isinstance(rec, dict):
        return None
    states = rec.get("states") if isinstance(rec.get("states"), list) else rec.get("state_claims")
    if not isinstance(states, list) or not states:
        return None
    if observation_source_issues(rec):
        return None
    return {str(x).lower() for x in states}, rec


def plant_state_claims(text, prose=False):
    """Return plant-state words in text.

    Asset notes and physical-check notes use the full word list. Evidence and
    company prose first removes phrases where the same word is financial or
    administrative (operating profit, dividend suspended, expanded programme,
    impairment on mothballed facilities).
    """
    raw = str(text or "")
    if prose:
        for rx in NON_PLANT_RES:
            raw = rx.sub(" ", raw)
    return [m.group(1).lower() for m in PLANT_STATE_RE.finditer(raw)]


def honesty_21_check(rows):
    """Class 21: Ibstock E39 must record every contradictory annual report line."""
    row = next((r for r in rows if r.get("id") == "E39"), None)
    if row is None:
        err("[honesty 21] Ibstock E39 missing expected=\"E39 row\" actual=\"row not found\"")
        return
    note = str(row.get("confidence_note") or "")
    requirements = [
        ("p.126 audited PBT 896k exceptional 19,478k EPS 0.8p", r"p\.126\b[^;]*PBT £896k[^;]*£19,478k[^;]*0\.8p"),
        ("p.31 PBT 0.9m exceptional 19.5m", r"p\.31\b[^;]*£0\.9m[^;]*£19\.5m"),
        ("p.3 PBT 1m", r"p\.3\b[^;]*£1m"),
        ("p.32 Table 1 revenue 371.1 against segments 260.0 + 112.1 = 372.1", r"p\.32\b[^;]*Table 1[^;]*371\.1[^;]*260\.0 \+ 112\.1 = 372\.1[^;]*372\.1m"),
        ("p.32 Table 1 PBT 6.9m, 2024 20.7m, segment PBT 22.8, (2.4), (13.5)", r"p\.32\b(?:(?!PDF p\.33)[\s\S])*PBT £6\.9m(?:(?!PDF p\.33)[\s\S])*20\.7m(?:(?!PDF p\.33)[\s\S])*22\.8(?:(?!PDF p\.33)[\s\S])*\(2\.4\)(?:(?!PDF p\.33)[\s\S])*\(13\.5\)"),
        ("p.33 PBT 6.9m exceptional 13.5m EPS 1.9p", r"p\.33\b[^;]*£6\.9m[^;]*£13\.5m[^;]*1\.9p"),
        ("row uses p.126 audited set because it is authoritative", r"row uses the p\.126 audited[^.]*because[^.]*audited[^.]*authoritative"),
        ("revenue reconciles and PBT does not, naming 896k and 6.9m", r"revenue reconciles with the p\.32 segment sum[^;]*PBT does not[^;]*896k[^;]*6\.9m"),
    ]
    missing = [label for label, rx in requirements if not re.search(rx, note, re.I)]
    if missing:
        err(
            "[honesty 21] Ibstock E39 confidence_note expected=\"records every contradictory line and the chosen "
            "p.126 audited figure set with the reason\" actual=\"missing " + "; ".join(missing) + "\""
        )
    else:
        ok("Ibstock E39 confidence_note records every contradictory annual report line and the chosen audited p.126 set")


def honesty_22_check(rows):
    """Class 22: Ibstock E40 must store and explain the share base the source uses."""
    row = next((r for r in rows if r.get("id") == "E40"), None)
    if row is None:
        err("[honesty 22] Ibstock E40 missing expected=\"E40 row\" actual=\"row not found\"")
        return
    issues = []
    sb = row.get("share_base")
    holders = row.get("holders")
    if not isinstance(sb, dict):
        issues.append("share_base is missing")
        sb = {}
    if not isinstance(holders, list) or not holders:
        issues.append("holders is missing")
        holders = []
    expected = {
        "issued_shares": 409631594,
        "treasury_shares": 14961918,
        "source_holder_base": 394669676,
        "holder_shares_total": 295290737,
        "holder_pct_of_issued": 72.09,
        "holder_pct_of_source_base": 74.82,
        "closing_price_pence": 140,
        "closing_market_cap_gbp_m": 544.8,
        "market_cap_implied_shares": 389142857,
        "market_cap_gap_to_issued_shares": 20488737,
        "unexplained_shares_after_treasury": 5526819,
    }
    for key, want in expected.items():
        if sb.get(key) != want:
            issues.append(f"share_base.{key}={sb.get(key)!r} expected {want}")
    basis = str(sb.get("source_holder_base_basis") or "")
    for label, rx in [
        ("basis names treasury shares", r"treasury"),
        ("basis names voting or dividend rights", r"voting|dividend"),
    ]:
        if not re.search(rx, basis, re.I):
            issues.append(label + " missing from source_holder_base_basis")
    if sb.get("issued_shares") == expected["issued_shares"] and sb.get("treasury_shares") == expected["treasury_shares"]:
        if expected["issued_shares"] - expected["treasury_shares"] != expected["source_holder_base"]:
            issues.append("source holder base arithmetic does not equal issued less treasury")
    if holders:
        if len(holders) != 13:
            issues.append(f"holders count={len(holders)} expected 13")
        total = 0
        for h in holders:
            if not isinstance(h, dict):
                issues.append("holder entry is not an object")
                continue
            name = str(h.get("name") or "holder")
            shares = h.get("shares")
            stated = h.get("stated_pct")
            if not isinstance(shares, int) or isinstance(shares, bool) or not isinstance(stated, (int, float)):
                issues.append(f"holder {name} missing numeric shares or stated_pct")
                continue
            total += shares
            actual = round(shares / expected["source_holder_base"] * 100, 2)
            if abs(float(stated) - actual) > 0.001:
                issues.append(f"holder {name} stated_pct={stated} expected {actual} on source base 394,669,676")
        if total != expected["holder_shares_total"]:
            issues.append(f"holder share total={total} expected {expected['holder_shares_total']}")
        if round(total / expected["issued_shares"] * 100, 2) != expected["holder_pct_of_issued"]:
            issues.append("holder share total as pct of issued shares does not equal 72.09")
        if round(total / expected["source_holder_base"] * 100, 2) != expected["holder_pct_of_source_base"]:
            issues.append("holder share total as pct of source base does not equal 74.82")
    note = str(row.get("confidence_note") or "")
    for label, rx in [
        ("source base 394,669,676", r"394,669,676"),
        ("treasury 14,961,918", r"14,961,918"),
        ("voting or dividend rights", r"voting|dividend"),
        ("issued shares 409,631,594", r"409,631,594"),
        ("issued base percentage 72.09%", r"72\.09%"),
        ("source base percentage 74.82%", r"74\.82%"),
        ("market cap implied 389,142,857 shares", r"389,142,857"),
        ("unexplained residual 5,526,819 shares", r"5,526,819"),
        ("unexplained gap labelled", r"unexplained"),
    ]:
        if not re.search(rx, note, re.I):
            issues.append(label + " missing from confidence_note")
    if issues:
        err(
            "[honesty 22] Ibstock E40 share base expected=\"source holder base 394,669,676 = 409,631,594 issued less 14,961,918 treasury shares; "
            "every holder percentage matches the base; treasury and voting rights explained; unexplained residual flagged\" "
            "actual=\"" + "; ".join(issues) + "\""
        )
    else:
        ok("Ibstock E40 stores the source holder base, matches every holder percentage and flags the 5,526,819 unexplained shares")


def honesty_23_check(rows):
    """Class 23: Forterra E43 must recompute every holder percentage and flag Cobas 7.14%."""
    row = next((r for r in rows if r.get("id") == "E43"), None)
    if row is None:
        err("[honesty 23] Forterra E43 missing expected=\"E43 row\" actual=\"row not found\"")
        return
    issues = []
    base = 212803389
    sb = row.get("share_base")
    if not isinstance(sb, dict):
        issues.append("share_base is missing")
        sb = {}
    if sb.get("issued_shares") != base:
        issues.append(f"share_base.issued_shares={sb.get('issued_shares')!r} expected {base}")
    holders = row.get("holders")
    if not isinstance(holders, list) or not holders:
        issues.append("holders is missing")
        holders = []
    mismatches = []
    if holders:
        if len(holders) != 7:
            issues.append(f"holders count={len(holders)} expected 7")
        total_dec = 0
        for h in holders:
            if not isinstance(h, dict):
                issues.append("holder entry is not an object")
                continue
            name = str(h.get("name") or "holder")
            for suffix, date_label in (("2025_12_31", "2025-12-31"), ("2026_03_10", "2026-03-10")):
                shares = h.get(f"shares_{suffix}")
                stated = h.get(f"stated_pct_{suffix}")
                stored = h.get(f"recomputed_pct_{suffix}")
                if not isinstance(shares, int) or isinstance(shares, bool) or not isinstance(stated, (int, float)):
                    issues.append(f"holder {name} {date_label} missing numeric shares or stated_pct")
                    continue
                actual = round(shares / base * 100, 2)
                if stored != actual:
                    issues.append(f"holder {name} {date_label} recomputed_pct={stored!r} expected {actual}")
                if abs(float(stated) - actual) > 0.001:
                    mismatches.append((name, date_label, float(stated), actual))
                if suffix == "2025_12_31":
                    total_dec += shares
            if h.get("pct_mismatch") and name != "Cobas Asset Management":
                issues.append(f"holder {name} has pct_mismatch true unexpectedly")
        if total_dec != 92414593:
            issues.append(f"31 December 2025 holder share total={total_dec} expected 92414593")
        if round(total_dec / base * 100, 2) != 43.43:
            issues.append("31 December 2025 holder total as pct of base does not equal 43.43")
        for h in holders:
            if not isinstance(h, dict) or h.get("name") == "Cobas Asset Management":
                continue
            shares = h.get("shares_2026_03_10")
            stated = h.get("stated_pct_2026_03_10")
            if isinstance(shares, int) and isinstance(stated, (int, float)) and stated:
                implied = shares / (float(stated) / 100.0)
                if not (212_500_000 <= implied <= 213_100_000):
                    issues.append(f"other 10 March row {h.get('name')} implies {implied / 1e6:.2f}m shares, expected about 212.7m")
    expected_mismatch = [("Cobas Asset Management", "2026-03-10", 7.14, 6.79)]
    if mismatches != expected_mismatch:
        issues.append(f"stated percentage mismatches={mismatches} expected {expected_mismatch}")
    cobas = next((h for h in holders if isinstance(h, dict) and h.get("name") == "Cobas Asset Management"), None)
    if not isinstance(cobas, dict) or cobas.get("pct_mismatch") is not True:
        issues.append("Cobas 10 March 2026 pct_mismatch flag is not true")
    elif not str(cobas.get("mismatch_note") or "").strip():
        issues.append("Cobas mismatch_note is empty")
    note = str(row.get("confidence_note") or "")
    for field in ("summary_en", "magnitude_text"):
        prose = str(row.get(field) or "")
        if not re.search(r"7\.14% as stated in the filing", prose, re.I):
            issues.append(f"{field} does not qualify 7.14% as stated in the filing")
        if not re.search(r"6\.79% recomputed from 212,803,389 shares", prose, re.I):
            issues.append(f"{field} does not give 6.79% recomputed from 212,803,389 shares")
    if not re.search(r"from 212\.70m", note, re.I):
        issues.append("implied base low end 212.70m missing from confidence_note")
    if re.search(r"212\.71m", note):
        issues.append("implied base low end still says 212.71m; MFS implies 212.70m")
    for label, rx in [
        ("base 212,803,389", r"212,803,389"),
        ("every holder recomputed", r"every holder percentage was recomputed"),
        ("Cobas 10 March 2026 14,454,764 stated 7.14% recomputed 6.79%", r"Cobas[^.]*10 March 2026[^.]*14,454,764[^.]*7\.14%[^.]*6\.79%"),
        ("mismatch flagged", r"mismatch flagged"),
        ("other 10 March rows about 212.7m", r"other 10 March rows imply about 212\.7m"),
    ]:
        if not re.search(rx, note, re.I):
            issues.append(label + " missing from confidence_note")
    if issues:
        err(
            "[honesty 23] Forterra E43 holder percentages expected=\"every holder percentage recomputed from 212,803,389; "
            "Cobas 10 March 2026 14,454,764 stated 7.14% recomputed 6.79% mismatch named in note; "
            "summary_en and magnitude_text qualify 7.14% as stated in the filing and give 6.79% recomputed from 212,803,389 shares; "
            "implied base low end 212.70m\" "
            "actual=\"" + "; ".join(issues) + "\""
        )
    else:
        ok("Forterra E43 recomputes all holder percentages from 212,803,389 and flags Cobas 10 March 2026 7.14% as 6.79%")


PDF_PAGE_REF_RE = re.compile(
    r"(?<!printed )\bpp?\.\s*(\d+(?:\s*-\s*\d+)?(?:\s*(?:,|and)\s*\d+(?:\s*-\s*\d+)?)*)",
    re.I,
)


def pdf_pages_in_text(text):
    """Return the PDF page numbers cited in text, skipping 'printed p.X' refs."""
    raw = str(text or "")
    pages = set()
    for m in PDF_PAGE_REF_RE.finditer(raw):
        if m.start() >= 8 and raw[m.start() - 8:m.start()].lower() == "printed ":
            continue
        seq = m.group(1)
        for part in re.split(r"\s*(?:,|and)\s*", seq):
            part = part.strip()
            if not part:
                continue
            if "-" in part:
                a, b = [int(x.strip()) for x in part.split("-", 1)]
                if a <= b and b - a <= 30:
                    pages.update(range(a, b + 1))
                else:
                    pages.update((a, b))
            else:
                pages.add(int(part))
    return pages


def honesty_24_check(rows, assets, comp, render_fields):
    """Class 24: correct PDF page citations and store a verified snippet for every cited page."""
    issues = []
    fx_path = ROOT / "tests" / "fixtures" / "pdf_citation_pages.json"
    try:
        fixture = json.loads(fx_path.read_text(encoding="utf-8"))
        page_texts = fixture.get("pages") if isinstance(fixture, dict) else None
        if not isinstance(page_texts, dict) or not page_texts:
            raise ValueError("pages object missing")
    except Exception as e:  # noqa: BLE001
        err(f"[honesty 24] PDF citation fixture expected=\"tests/fixtures/pdf_citation_pages.json with page text\" actual=\"{e}\"")
        return

    def norm(s):
        return re.sub(r"\s+", " ", str(s or "")).strip()

    def check_record(label, obj, fields):
        cited_pages = set()
        for field in fields:
            for val in field_strings(obj, field):
                cited_pages.update(pdf_pages_in_text(val))
        cites = obj.get("pdf_citations")
        if cited_pages and not cites:
            issues.append(f"{label} cites PDF pages {sorted(cited_pages)} but has no pdf_citations snippets")
            return
        if not cites:
            return
        if not isinstance(cites, list):
            issues.append(f"{label} pdf_citations is not a list")
            return
        seen = set()
        for i, c in enumerate(cites):
            if not isinstance(c, dict):
                issues.append(f"{label} pdf_citations[{i}] is not an object")
                continue
            url = c.get("url")
            page = c.get("page")
            pdf_page = c.get("pdf_page", page)
            snippet = c.get("snippet")
            if not isinstance(url, str) or not url.startswith("https://"):
                issues.append(f"{label} pdf_citations[{i}] url is not https")
                continue
            if not isinstance(page, int) or isinstance(page, bool) or page < 1:
                issues.append(f"{label} pdf_citations[{i}] page is not a positive integer")
                continue
            if not isinstance(pdf_page, int) or isinstance(pdf_page, bool) or pdf_page < 1:
                issues.append(f"{label} pdf_citations[{i}] pdf_page is not a positive integer")
                continue
            if not isinstance(snippet, str) or not (8 <= len(norm(snippet)) <= 220):
                issues.append(f"{label} pdf_citations[{i}] page {page} snippet missing or outside 8..220 characters")
                continue
            seen.add(page)
            key = f"{url}|{pdf_page}"
            ptxt = page_texts.get(key)
            if not isinstance(ptxt, str) or not ptxt:
                issues.append(f"{label} pdf_citations[{i}] page {page}: no fixture page text for {key}")
                continue
            if norm(snippet) not in norm(ptxt):
                issues.append(
                    f"{label} pdf_citations[{i}] page {page}: snippet not found on named PDF page="
                    f"{norm(snippet)[:120]!r}"
                )
        if cited_pages and seen != cited_pages:
            issues.append(
                f"{label} PDF citation pages expected={sorted(cited_pages)} actual={sorted(seen)}"
            )

    for r in rows:
        check_record(f"row {r.get('id')}", r, render_fields["data/evidence.json"])
    for a in assets:
        check_record(f"asset {a.get('id')}", a, render_fields["data/assets.geo.json"])
    for c in comp:
        check_record(f"company {c.get('id')}", c, render_fields["data/companies.json"])

    by_asset = {a.get("id"): a for a in assets}
    dalton = by_asset.get("severfield-dalton") or {}
    dnote = str(dalton.get("source_note") or "")
    for need in ("p.212", "p.217", "p.218"):
        if need not in dnote:
            issues.append(f"asset severfield-dalton source_note missing registered office page {need}")
    if re.search(r"\bp\.208\b", dnote):
        issues.append("asset severfield-dalton source_note still cites wrong page p.208")
    dcites = dalton.get("pdf_citations") if isinstance(dalton.get("pdf_citations"), list) else []
    dpages = {c.get("page") for c in dcites if isinstance(c, dict)}
    for need in (212, 217, 218):
        if need not in dpages:
            issues.append(f"asset severfield-dalton pdf_citations missing page {need}")
        snips = [norm(c.get("snippet")) for c in dcites if isinstance(c, dict) and c.get("page") == need]
        if not any("Severs House" in s or "Dalton Airfield" in s for s in snips):
            issues.append(f"asset severfield-dalton page {need} snippet does not quote the registered office address")
    atlas = by_asset.get("ibstock-atlas") or {}
    anote = str(atlas.get("source_note") or "")
    if "p.23" not in anote:
        issues.append("asset ibstock-atlas source_note missing corrected page p.23")
    if re.search(r"\bp\.24\b", anote):
        issues.append("asset ibstock-atlas source_note still cites wrong page p.24")
    acites = atlas.get("pdf_citations") if isinstance(atlas.get("pdf_citations"), list) else []
    p23snips = [norm(c.get("snippet")) for c in acites if isinstance(c, dict) and c.get("page") == 23]
    if not p23snips:
        issues.append("asset ibstock-atlas pdf_citations missing page 23")
    else:
        if not any("Atlas" in s for s in p23snips):
            issues.append("asset ibstock-atlas page 23 snippet does not name Atlas")
        if not any("£64" in s or "64 million" in s for s in p23snips):
            issues.append("asset ibstock-atlas page 23 snippet does not quote the £64m investment")

    if issues:
        err(
            "[honesty 24] PDF citations expected=\"corrected pages with one verified quoted snippet per cited PDF page\" "
            "actual=\"" + "; ".join(issues[:12]) + (" ..." if len(issues) > 12 else "") + "\""
        )
    else:
        n_cites = sum(len(x.get("pdf_citations") or []) for x in list(rows) + list(assets) + list(comp))
        ok(f"PDF citations and snippets checked ({n_cites} citations; corrected severfield-dalton p.212/p.217/p.218 and ibstock-atlas p.23)")


NUMBER_TOKEN_RE = re.compile(r"(?<![A-Za-z0-9])\d[\d,]*(?:\.\d+)?%?")
PROSE_NUMBER_FIELDS = ("summary_en", "magnitude_text")
ROW_PROSE_KEYS = {
    "summary_en", "magnitude_text", "confidence_note", "event_type", "title_original",
    "magnitude_basis", "date_as_of", "source_url", "extra_sources", "pdf_citations",
}
FIGURE_STAMP_FIELDS = ("id", "file", "field", "value", "sha256", "fetched")
DATE_ONLY_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def number_tokens(text):
    """Return (raw token, numeric value) for every number in text."""
    out = []
    for m in NUMBER_TOKEN_RE.finditer(str(text or "")):
        raw = m.group(0).rstrip(",")
        if not raw:
            continue
        try:
            value = float(raw.replace(",", "").rstrip("%"))
        except ValueError:
            continue
        out.append((raw, value))
    return out


def structured_row_numbers(row):
    """Return numeric values in structured row fields and date fields."""
    nums = set()

    def walk(node, key=None):
        if isinstance(node, dict):
            for k, v in node.items():
                if k in ROW_PROSE_KEYS:
                    continue
                walk(v, k)
        elif isinstance(node, list):
            for item in node:
                walk(item, key)
        elif isinstance(node, (int, float)) and not isinstance(node, bool):
            nums.add(round(float(node), 6))
        elif isinstance(node, str) and (key == "date" or (key or "").endswith("_date")):
            for _raw, value in number_tokens(node):
                nums.add(round(value, 6))

    for k, v in row.items():
        if k in ROW_PROSE_KEYS:
            continue
        walk(v, k)
    return nums


def figure_stamp_valid(fid, rec, ev_sha):
    """A figure record has a complete provenance stamp for the current data file."""
    if not isinstance(rec, dict):
        return False
    if not all(k in rec and rec.get(k) not in (None, "") for k in FIGURE_STAMP_FIELDS):
        return False
    if rec.get("id") != fid or rec.get("file") != "data/evidence.json":
        return False
    if rec.get("sha256") != ev_sha or not DATE_ONLY_RE.match(str(rec.get("fetched"))):
        return False
    return True


def honesty_25_check(rows, prov):
    """Honesty 25: every number in row summary_en and magnitude_text has a binding."""
    issues = []
    fixture_path = ROOT / "tests" / "fixtures" / "prose_number_bindings.json"
    declarations = {}
    try:
        doc = json.loads(fixture_path.read_text(encoding="utf-8"))
        raw_decls = doc.get("bindings") if isinstance(doc, dict) else None
        if not isinstance(raw_decls, dict):
            raise ValueError("bindings object missing")
        for path, mapping in raw_decls.items():
            if not isinstance(path, str) or not isinstance(mapping, dict):
                raise ValueError(f"binding entry for {path!r} is not an object")
            declarations[path] = mapping
    except Exception as e:  # noqa: BLE001
        err(
            "[honesty 25] row prose number bindings expected=\"tests/fixtures/prose_number_bindings.json "
            "with declared figure records\" actual=\"" + str(e) + "\""
        )
        return
    figures = prov.get("figures") if isinstance(prov, dict) else None
    if not isinstance(figures, dict):
        err("[honesty 25] row prose number bindings expected=\"data/provenance.json figures object\" actual=\"missing\"")
        return
    try:
        ev_sha = hashlib.sha256((ROOT / "data" / "evidence.json").read_bytes()).hexdigest()
    except Exception as e:  # noqa: BLE001
        err(f"[honesty 25] row prose number bindings cannot hash data/evidence.json: {e}")
        return
    # Figure records for fields other than the checked prose field count as a
    # stamped figure binding. Self-prose records count only when declared in
    # the reviewed fixture and the record still has a valid stamp.
    other_field_numbers = {}
    for fid, rec in figures.items():
        if not figure_stamp_valid(fid, rec, ev_sha):
            continue
        field = str(rec.get("field") or "")
        m = re.match(r"^rows\[(\d+)\]\.(.+)$", field)
        if not m or m.group(2) in PROSE_NUMBER_FIELDS:
            continue
        vals = {round(value, 6) for _raw, value in number_tokens(rec.get("value"))}
        other_field_numbers.setdefault(int(m.group(1)), set()).update(vals)
    total_numbers = 0
    unbound = []
    for idx, row in enumerate(rows):
        rid = str(row.get("id") or f"row {idx}")
        base = structured_row_numbers(row)
        base |= other_field_numbers.get(idx, set())
        for cite in row.get("pdf_citations") or []:
            if isinstance(cite, dict):
                for _raw, value in number_tokens(cite.get("snippet")):
                    base.add(round(value, 6))
        for field in PROSE_NUMBER_FIELDS:
            text = str(row.get(field) or "")
            tokens = number_tokens(text)
            total_numbers += len(tokens)
            field_path = f"rows[{idx}].{field}"
            declared = declarations.get(field_path) or {}
            for raw, value in tokens:
                key = round(value, 6)
                if key in base:
                    continue
                fig_id = declared.get(raw)
                rec = figures.get(fig_id) if isinstance(fig_id, str) else None
                if rec is None or not figure_stamp_valid(fig_id, rec, ev_sha):
                    unbound.append((rid, field, raw))
                    continue
                if rec.get("field") != field_path:
                    unbound.append((rid, field, raw))
                    continue
                rec_vals = {round(v, 6) for _r, v in number_tokens(rec.get("value"))}
                if key not in rec_vals:
                    unbound.append((rid, field, raw))
    # Fail closed on declarations that no longer name a stamped figure record.
    for field_path, mapping in declarations.items():
        for raw, fig_id in mapping.items():
            rec = figures.get(fig_id) if isinstance(fig_id, str) else None
            if rec is None or not figure_stamp_valid(fig_id, rec, ev_sha):
                issues.append(f"declared figure record {fig_id!r} for {field_path} {raw} is missing or has no valid provenance stamp")
                continue
            if rec.get("field") != field_path:
                issues.append(f"declared figure record {fig_id!r} field={rec.get('field')!r} expected {field_path!r}")
            rec_vals = {round(v, 6) for _r, v in number_tokens(rec.get("value"))}
            if not any(round(v, 6) in rec_vals for _r, v in number_tokens(raw)):
                issues.append(f"declared figure record {fig_id!r} value={rec.get('value')!r} does not match {raw!r}")
    if unbound:
        first = unbound[0]
        detail = "; ".join(f"{rid}.{field} unbound number {raw}" for rid, field, raw in unbound[:12])
        if len(unbound) > 12:
            detail += f"; ... and {len(unbound) - 12} more"
        issues.insert(0, detail)
    if issues:
        err(
            "[honesty 25] row prose numbers expected=\"every number in summary_en and magnitude_text bound to structured fields, "
            "a cited PDF snippet, or a declared figure record with a provenance stamp\" actual=\"" + "; ".join(issues) + "\""
        )
    else:
        ok(f"row prose numbers bound ({total_numbers} numbers in summary_en and magnitude_text)")


def main():
    site = load("site.json")
    comp = load("companies.json")["companies"]
    ev = load("evidence.json")
    rows = ev["rows"]
    assets = load("assets.geo.json")["assets"]
    checks = load("physical_checks.json")
    try:
        render_fields = rendered_text_fields()
    except Exception as e:  # noqa: BLE001
        err(f"app.js rendered field list: {e}")
        render_fields = {"data/companies.json": [], "data/assets.geo.json": []}

    html = (ROOT / "index.html").read_text(encoding="utf-8")
    for label in ["OPEN SOURCE · NOT INVESTMENT ADVICE", "MIT LICENSED"]:
        if label not in html:
            err(f"index.html missing required label: {label}")
        else:
            ok(f"label present: {label}")
    if "Max Le" not in html:
        err("index.html missing owner name Max Le")
    else:
        ok("owner name Max Le present in index.html")

    cids = set()
    for c in comp:
        for f in ["id", "name", "ticker", "exchange", "country", "region", "sector", "lifecycle", "lifecycle_state", "thesis", "kill_criteria", "assets", "market_cap", "free_float"]:
            if f not in c or c[f] in (None, "", []):
                err(f"company {c.get('id')} missing {f}")
        if c["id"] in cids:
            err(f"duplicate company id {c['id']}")
        cids.add(c["id"])
        if c["region"] not in {"Japan", "Korea", "Europe", "India", "Taiwan", "Thailand", "Malaysia", "Philippines", "Brazil", "Peru", "South Africa", "Middle East", "Africa", "South Asia"}:
            err(f"company {c['id']} unexpected region {c['region']}")
    if len(comp) < 10:
        err(f"only {len(comp)} companies; at least 10 required")
    else:
        ok(f"{len(comp)} companies in starter universe")
    for region in ["Japan", "Korea", "Europe", "India", "Taiwan", "Thailand", "Malaysia", "Philippines", "Brazil", "Peru", "South Africa", "Middle East", "Africa", "South Asia"]:
        n = sum(1 for c in comp if c["region"] == region)
        if n == 0:
            err(f"no company from region {region}")
        else:
            ok(f"{n} companies from {region}")

    aids = set()
    asset_by_id = {a["id"]: a for a in assets}
    state_claims_checked = 0

    def asset_ids_for_company(company_id):
        return [a["id"] for a in assets if a.get("company_id") == company_id]

    def linked_asset_ids(text, company_id):
        """Return the specific asset ids named in text for this company."""
        txt = str(text or "").lower()
        found = []
        for a in assets:
            if a.get("company_id") != company_id:
                continue
            aliases = {str(a.get("id") or "").lower(), str(a.get("name") or "").lower()}
            for tok in re.findall(r"[a-z]{4,}", str(a.get("name") or "").lower()):
                if tok not in ASSET_NAME_STOP:
                    aliases.add(tok)
            if any(alias and alias in txt for alias in aliases):
                found.append(a["id"])
        return sorted(set(found))

    def check_plant_state(label, text, tied_ids, prose=False, company_id=None):
        nonlocal state_claims_checked
        claims = plant_state_claims(text, prose=prose)
        if not claims:
            return
        state_claims_checked += 1
        tied = sorted(set(tied_ids or []))
        if not tied and company_id is not None:
            tied = linked_asset_ids(text, company_id)
        if not tied:
            err(
                f"{label}: physical state claim expected=\"a claim tied to a specific registered asset id\" "
                f"actual=\"claims {claims}, no specific asset id named\""
            )
            return
        unbacked = []
        for aid in tied:
            ch = (checks.get("assets") or {}).get(aid) or {}
            obs = observation_state_claims(ch)
            raw_rec = ch.get("observation") if isinstance(ch.get("observation"), dict) else ch.get("state_observation")
            obs_issue = ""
            if isinstance(raw_rec, dict):
                src_issues = observation_source_issues(raw_rec)
                if src_issues:
                    obs_issue = "source rejected: " + "; ".join(src_issues)
            obs_state = "present" if obs else ("invalid: " + obs_issue if obs_issue else "missing")
            derived_backing = bool(obs) and all(c in obs[0] for c in claims)
            if not derived_backing:
                unbacked.append(
                    f"{aid}(status={ch.get('status')}, derived_state_claims_backed={derived_backing}, "
                    f"recorded_state_claims_backed={ch.get('state_claims_backed')}, "
                    f"observation_record={obs_state})"
                )
        if unbacked:
            err(
                f"{label}: physical state claim expected=\"a per-asset physical check that backs state claims for "
                f"{', '.join(tied)}\" actual=\"claims {claims}, unbacked assets: {'; '.join(unbacked)}\""
            )

    for a in assets:
        for f in ["id", "company_id", "name", "location", "asset_type", "source", "source_note"]:
            if f not in a:
                err(f"asset {a.get('id')} missing {f}")
        if a["company_id"] not in cids:
            err(f"asset {a['id']} references unknown company {a['company_id']}")
        if a["id"] in aids:
            err(f"duplicate asset id {a['id']}")
        aids.add(a["id"])
        ach = (checks.get("assets") or {}).get(a["id"]) or {}
        for field in render_fields["data/assets.geo.json"]:
            for val in field_strings(a, field):
                check_plant_state(f"asset {a['id']} {field}", val, [a["id"]])
    for c in comp:
        for aid in c["assets"]:
            if aid not in aids:
                err(f"company {c['id']} references unknown asset {aid}")

    if "physical_changes_claimed" not in checks:
        err("physical_checks.json missing physical_changes_claimed (scope statement must be data-backed)")
    for c in comp:
        for field in render_fields["data/companies.json"]:
            vals = list(field_strings(c, field))
            for vi, val in enumerate(vals):
                suffix = f"[{vi}]" if field == "kill_criteria" else ""
                check_plant_state(f"company {c['id']} {field}{suffix}", val, [], prose=True, company_id=c["id"])
    for aid in aids:
        ch = checks.get("assets", {}).get(aid)
        if ch is None:
            err(f"asset {aid} has no entry in physical_checks.json")
            continue
        if ch["status"] == "checked":
            s = ch.get("stac") or {}
            if not s.get("window_end") or s.get("scenes_in_window", 0) < 1 or not s.get("latest_scene"):
                err(f"asset {aid} marked checked without complete STAC result")
            if not isinstance(s.get("count_capped"), bool):
                err(f"asset {aid} STAC result missing boolean count_capped (a capped count must never look exact)")
            if not ch.get("point_source"):
                err(f"asset {aid} checked without point_source (geocoding provenance must be recorded per point)")
        elif ch["status"] == "not_geocoded":
            if not ch.get("note"):
                err(f"asset {aid} not checked but has no explanation note")
        check_plant_state(f"asset {aid} physical check note", ch.get("note"), [aid])
        if "state_claims_backed" in ch:
            derived_flag = bool(observation_state_claims(ch))
            if ch.get("state_claims_backed") is not derived_flag:
                err(
                    f"asset {aid} state_claims_backed: hand-set flag rejected expected=\"derived from an observation record: {derived_flag}\" "
                    f"actual=\"{ch.get('state_claims_backed')}\""
                )
    ok(f"physical checks cover {len(aids)} registered assets (as_of {checks.get('as_of')})")
    ok(f"plant state claims checked on asset notes, physical cards, evidence summaries and company text ({state_claims_checked} claim(s); all must be tied to a specific asset id and backed per asset)")

    ids = set()
    source_count_checks = 0
    for r in rows:
        links = 1 + len(r.get("extra_sources") or [])
        for field in ("event_type", "title_original", "summary_en", "magnitude_text", "confidence_note"):
            text = str(r.get(field) or "")
            for m in SOURCE_COUNT_RE.finditer(text):
                word = m.group(1).lower()
                claimed = WORD_NUMBER.get(word, int(word) if word.isdigit() else 0)
                source_count_checks += 1
                if claimed != links:
                    labels = "; ".join(str(s.get("label") or s.get("url") or "") for s in (r.get("extra_sources") or []))
                    err(
                        f"row {r['id']} {field}: source count '{m.group(0)}' expected {claimed} link(s), "
                        f"actual {links} link(s) (primary source_url plus extra_sources: {labels or 'none'})"
                    )
        for f in ["id", "company_id", "event_type", "category", "decisions", "date", "title_original", "summary_en", "magnitude_text", "magnitude_basis", "confidence", "confidence_note", "thesis_effect", "source_url", "source_type"]:
            if f not in r or r[f] in (None, "", []):
                err(f"row {r.get('id')} missing {f}")
        if r["id"] in ids:
            err(f"duplicate row id {r['id']}")
        ids.add(r["id"])
        if r["company_id"] not in cids:
            err(f"row {r['id']} unknown company {r['company_id']}")
        for field in ("summary_en", "title_original", "event_type", "magnitude_text", "confidence_note"):
            check_plant_state(f"row {r['id']} {field}", r.get(field), [], prose=True, company_id=r["company_id"])
        if not DATE.match(r["date"]):
            err(f"row {r['id']} bad date {r['date']}")
        if not r["source_url"].startswith("https://"):
            err(f"row {r['id']} source is not https")
        if not set(r["decisions"]).issubset(DECISIONS):
            err(f"row {r['id']} bad decision {r['decisions']}")
        if r["confidence"] not in CONF:
            err(f"row {r['id']} bad confidence")
        if r["thesis_effect"] not in EFFECT:
            err(f"row {r['id']} bad thesis effect")
        if "derived" in r["magnitude_text"].lower() and not r["magnitude_derived"] and "not enough data" not in r["magnitude_text"].lower():
            warnings.append(f"row {r['id']} mentions 'derived' but magnitude_derived is false")
        if r["magnitude_derived"] and r["magnitude_pct"] is None:
            err(f"row {r['id']} derived but no magnitude_pct")
        for s in r.get("extra_sources") or []:
            if not s.get("label") or not str(s.get("url", "")).startswith("https://"):
                err(f"row {r['id']} extra source missing label or https url")
            if s.get("date") and not DATE.match(s["date"]):
                err(f"row {r['id']} extra source bad date {s['date']}")
    ok(f"row source-count claims checked against source links ({source_count_checks} claim(s))")
    ponsse_two_release_rows = 0
    for r in rows:
        extra = r.get("extra_sources") or []
        row_text = " ".join(
            [str(r.get(k) or "") for k in ("event_type", "title_original", "summary_en", "magnitude_text", "confidence_note", "source_type")]
            + [str(s.get("label") or "") for s in extra]
        ).lower()
        is_two_release_ponsse = "ponsse" in row_text and (
            "two cited releases" in row_text or any("financial statements release" in str(s.get("label") or "").lower() for s in extra)
        )
        if not is_two_release_ponsse:
            continue
        ponsse_two_release_rows += 1
        has_warning = "profit warning" in row_text
        has_statements = "financial statements release" in row_text or ("financial statements" in row_text and "18 feb 2025" in row_text)
        missing = []
        if not has_warning:
            missing.append("profit warning release")
        if not has_statements:
            missing.append("FY2024 financial statements release")
        if missing:
            err(
                f"row {r['id']} Ponsse two-release text: expected row text names both releases "
                f"(profit warning and FY2024 financial statements release), actual missing {', '.join(missing)}; "
                f"text='{row_text[:260]}...'"
            )
    if ponsse_two_release_rows == 0:
        err("rows: expected a Ponsse row citing both releases, actual none found")
    else:
        ok(f"Ponsse two-release row names both releases ({ponsse_two_release_rows} row(s))")
    nom_n, other_n, categories, expected_intro = geocode_method_expectation(checks)
    method_text = str(checks.get("method") or "")
    if expected_intro and expected_intro not in method_text:
        err(
            f"data/physical_checks.json method: expected \"{expected_intro}\" "
            f"(derived from point_source mix: {nom_n} OpenStreetMap Nominatim, {other_n} other), "
            f"actual \"{method_text}\""
        )
    else:
        ok(f"geocoding method matches stored point_source mix ({nom_n} OpenStreetMap Nominatim, {other_n} other)")
    if nom_n and other_n:
        phrase_parts = ", ".join(categories[:-1]) + " or " + categories[-1]
        page_expected = (
            "The point comes from OpenStreetMap Nominatim or from another published source named on the card "
            f"({phrase_parts})."
        )
        app_text = re.sub(r"\s+", " ", (ROOT / "app.js").read_text(encoding="utf-8"))
        if page_expected not in app_text:
            app_m = re.search(r"The point comes from [^<]*?\.", app_text)
            actual_page = app_m.group(0) if app_m else "not found"
            err(
                f"app.js Physical Reality point-source text: expected \"{page_expected}\" "
                f"(derived from point_source mix: {nom_n} OpenStreetMap Nominatim, {other_n} other), actual \"{actual_page}\""
            )
        else:
            ok("Physical Reality page point-source text matches stored point_source mix")
    if len(rows) < 10:
        err(f"only {len(rows)} evidence rows; need a starter set of real rows")
    else:
        ok(f"{len(rows)} evidence rows validated")
    for d in DECISIONS:
        n = sum(1 for r in rows if d in r["decisions"])
        if n == 0:
            err(f"no evidence row touches decision {d}")
        else:
            ok(f"decision {d}: {n} rows")
    for c in comp:
        if not any(r["company_id"] == c["id"] for r in rows):
            err(f"company {c['id']} has no evidence row")
    new = [r for r in rows if r["date"] > ev["last_review_date"]]
    ok(f"'what changed' window: {len(new)} rows newer than {ev['last_review_date']}")

    pub = [ROOT / "index.html", ROOT / "app.js", ROOT / "styles.css", ROOT / "README.md", ROOT / "CORRECTIONS.md", ROOT / "docs" / "WALKTHROUGH.md", ROOT / "sitemap.xml", ROOT / "robots.txt"] + sorted((ROOT / "data").rglob("*.json"))
    address_errors = []
    for p in pub:
        if not p.exists():
            continue
        text = p.read_text(encoding="utf-8")
        if EMAIL.search(text):
            err(f"email address found in published file {p.name}: {EMAIL.search(text).group(0)}")
        for rx, tag in ((PHONE, "phone-like number"), (PHONE_JPKR, "Japanese or Korean phone-like number")):
            if rx.search(text):
                err(f"{tag} found in published file {p.name}: {rx.search(text).group(0)}")
        if p.suffix == ".json" or p.name in ("index.html",):
            m = PLACEHOLDER.search(text)
            if m:
                err(f"placeholder text '{m.group(0)}' found in {p.name}")
        for kind, hit in street_address_shapes(text):
            msg = (
                f"[address rule] street-address shape ({kind}) found in published file {p.name}: {hit!r}; "
                "expected=\"no street number plus street name, unit or ZIP in any published file\""
            )
            err(msg)
            address_errors.append(msg)
    ok("published files scanned for email, phone, placeholder text and street-address shapes (street number plus street name, unit, ZIP)")

    for k in ["owner", "owner_mailing_address", "as_of", "last_review_date", "next_review_date", "disclaimer", "data_policy"]:
        if not site.get(k):
            err(f"site.json missing {k}")
    actual_address = site.get("owner_mailing_address")
    if actual_address != ALLOWED_OWNER_MAILING_ADDRESS:
        msg = (
            f"[address rule] site.json owner_mailing_address expected=\"{ALLOWED_OWNER_MAILING_ADDRESS}\" "
            f"actual=\"{actual_address}\" - owner_mailing_address is pinned; street-address shape "
            "(street number plus street name, unit, ZIP) rejected"
        )
        err(msg)
        address_errors.append(msg)
    if not address_errors:
        ok(
            f"owner_mailing_address is pinned to \"{ALLOWED_OWNER_MAILING_ADDRESS}\" and no published file "
            "contains a street-address shape (street number plus street name, unit, ZIP)"
        )

    honesty_21_check(rows)
    honesty_22_check(rows)
    honesty_23_check(rows)
    honesty_24_check(rows, assets, comp, render_fields)
    honesty_25_check(rows, load("provenance.json"))

    print(f"validate_data.py: {len(passed)} checks passed, {len(warnings)} warnings, {len(errors)} errors")
    for w in warnings:
        print("  WARN:", w)
    for e in errors:
        print("  FAIL:", e)
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
