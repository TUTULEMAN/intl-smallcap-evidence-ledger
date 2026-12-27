#!/usr/bin/env python3
"""Validate the Physical Reality layer and prove the checker with mutations.

Checks:
  * every checked asset has a complete 12-calendar-month series, per-month
    scenes, clear scenes and latest clear date, plus a latest clear date that
    is not in the future and matches the monthly series;
  * every unchecked asset carries an allowed named reason code and note;
  * checked coordinates sit inside the bounding box of the asset's own
    country (from the published location, falling back to company country),
    and recorded coordinates in assets.geo.json agree with the check;
  * a coordinate added or changed after commit 18109e3 carries a cited
    coord_source_url (http/https) and coord_read_date (YYYY-MM-DD, not after
    as_of); legacy checked points unchanged from 18109e3 are exempt;
  * the STAC 30-day service-reported count and our paginated count are both
    present per checked asset and in the aggregate denominator;
  * coverage tables by asset type, company country and company region match
    the underlying assets and checks, and the low-diversity rule holds when
    one source or one country supplies more than half of checked assets;
  * physical_changes_claimed is 0 and no page or data file makes an
    affirmative physical-change claim while the honest labels remain;
  * every asset_type is an exact member of the declared closed neutral
    asset-type vocabulary, optionally followed by one neutral qualifier from
    the declared qualifier list; any other asset_type text, or text with a
    date, a number with a unit or change wording, fails and names the asset
    id and the offending text.

Every per-asset failure line names the asset id and the field it failed on.

By default the script plants these mutations, requires exit 1 with the
expected FAIL line, restores the production files byte-for-byte and prints
the matching sha256:
  * empty one checked asset's monthly series;
  * set one checked asset's latest clear date into the future;
  * remove one ungeocoded asset's reason code;
  * move one checked coordinate outside its country bounding box;
  * remove the coordinate source URL and the coordinate read date from new
    checked assets, and move the new France regulator point outside France;
  * claim a physical change in the data field, in a data note, and on the
    page (app.js);
  * add change, capacity, phase, debottlenecking, date or nonsense wording
    to asset_type values in assets.geo.json; each bad string must fail the
    gate, naming the asset id and offending text.
  * keep the Padcal asset_type pinned to its neutral type; the old
    "mine life lengthened" wording must fail the gate.

Run: python3 scripts/check_physical_layer.py [--check-only]
Exit 0 = every check and proof passes. Exit 1 = at least one failure.
"""
import argparse
import calendar
import hashlib
import json
import math
import re
import subprocess
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS))
import fetch_physical_checks as fpc  # noqa: E402

CHECKS_REL = "data/physical_checks.json"
ASSETS_REL = "data/assets.geo.json"
COMPANIES_REL = "data/companies.json"
CHECKS_PATH = ROOT / CHECKS_REL
ASSETS_PATH = ROOT / ASSETS_REL
COMPANIES_PATH = ROOT / COMPANIES_REL
APP_REL = "app.js"
APP_PATH = ROOT / APP_REL

ALLOWED_REASONS = (
    "locality_only",
    "published_address_not_resolved",
    "region_only",
    "linear_or_multi_site",
)
ALLOWED_CLASSES = ("absent", "thin", "low diversity", "covered but failing", "covered")
COORD_PROVENANCE_BASE = "18109e37cebf33a71eee204230faa261f8a466f9"
ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
MONTH_RE = re.compile(r"^\d{4}-\d{2}$")

# Generous country bounding boxes (min_lat, max_lat, min_lon, max_lon).
# Coordinates must sit inside the asset's country, not a guessing centroid.
COUNTRY_BBOX = {
    "Japan": (24.0, 46.5, 122.0, 154.0),
    "South Korea": (33.0, 39.0, 124.0, 132.0),
    "Germany": (47.0, 55.2, 5.5, 15.5),
    "France": (41.0, 51.5, -5.5, 10.0),
    "Netherlands": (50.7, 53.7, 3.3, 7.3),
    "Ireland": (51.3, 55.5, -11.0, -5.3),
    "Belgium": (49.4, 51.6, 2.5, 6.5),
    "Finland": (59.5, 70.3, 19.0, 32.0),
    "Italy": (35.0, 47.5, 6.5, 19.0),
    "India": (6.0, 38.0, 68.0, 98.0),
    "United Kingdom": (49.5, 61.0, -9.0, 2.5),
    "South Africa": (-35.0, -22.0, 16.0, 33.5),
    "Poland": (48.9, 55.0, 14.0, 24.5),
    "Czech Republic": (48.5, 51.1, 12.0, 18.9),
    "Switzerland": (45.7, 47.9, 5.8, 10.6),
    "Spain": (27.0, 44.5, -18.5, 4.8),
    "Croatia": (42.3, 46.6, 13.4, 19.5),
    "Austria": (46.3, 49.1, 9.4, 17.2),
    "Greece": (34.5, 42.2, 19.0, 30.0),
    "Brazil": (-34.0, 5.5, -74.0, -34.0),
    "Taiwan": (21.5, 25.5, 119.0, 122.5),
    "Thailand": (5.5, 20.5, 97.0, 106.0),
    "Philippines": (4.5, 21.5, 116.0, 127.0),
    "Turkey": (35.8, 42.3, 25.5, 45.0),
    "Pakistan": (23.5, 37.5, 60.5, 78.0),
    "Peru": (-18.5, 0.0, -81.5, -68.5),
    "Romania": (43.5, 48.4, 20.0, 30.0),
    "Kenya": (-4.8, 5.5, 33.8, 42.0),
    "Malaysia": (0.8, 7.5, 99.5, 119.5),
    "Nigeria": (4.0, 14.0, 2.5, 15.0),
    "Saudi Arabia": (16.0, 32.5, 34.5, 56.0),
    "Egypt": (22.0, 31.8, 24.5, 37.0),
    "Sweden": (55.0, 69.1, 10.9, 24.3),
}
COUNTRY_ALIASES = {
    "Czechia": "Czech Republic",
    "Türkiye": "Turkey",
    "Turkiye": "Turkey",
}

CLAIM_PATTERNS = [
    re.compile(
        r"\bphysical\s+changes?\s+(?:(?:was|were|is|are|has\s+been|have\s+been)\s+)?"
        r"(?:detected|confirmed|observed|found|identified|shown|proved|proven|present|occurred|underway|seen)\b",
        re.I,
    ),
    re.compile(
        r"\bphysical\s+changes?\s+(?:was|were|is|are|has\s+been|have\s+been)\s+(?:claimed|reported)\b",
        re.I,
    ),
    re.compile(r"\bphysical\s+changes?\s*[:=]\s*(?:yes|true|detected|confirmed|1)\b", re.I),
    re.compile(
        r"\b(?:change\s+detection|physical\s+change\s+analysis)\s+"
        r"(?:(?:was|is|has\s+been|were|have\s+been)\s+)?(?:run|done|performed|applied|completed|conducted)\b",
        re.I,
    ),
    re.compile(
        r"\b(?:detect(?:ed|s)?|confirm(?:ed|s)?|observ(?:ed|es)|found|identif(?:y|ied|ies)|"
        r"prov(?:e|ed|en|es)|show(?:s|n)?|claim(?:s|ed|ing)?)\s+"
        r"(?:a\s+|an\s+|the\s+)?physical\s+change\b",
        re.I,
    ),
    re.compile(
        r"\bwe\s+(?:claim|assert|report|show|prove|proved)\s+(?:a\s+|an\s+|the\s+)?physical\s+change\b",
        re.I,
    ),
]
NEGATION_RE = re.compile(r"\b(?:no|not|never|without|nothing|neither|nor|none)\b", re.I)

# Closed neutral asset_type vocabulary. Each entry is an exact label already
# present in data/assets.geo.json. The six legacy labels with production or
# area figures are kept verbatim as declared entries. Any other asset_type
# must be a declared label optionally followed by one neutral qualifier from
# NEUTRAL_ASSET_TYPE_QUALIFIERS, and must not contain a date, a number with a
# unit or change wording. Change wording belongs in the cited source_note,
# never in the type label beside the honest card note.
NEUTRAL_ASSET_TYPES = frozenset({
    'Agricultural estate and head office (avocado, macadamia, blueberry, forestry, livestock)',
    'Aluminium coil and roller-shutter products plant',
    'Aluminium coil and sheet painting and coating plant',
    'Aluminium composite panels and coated aluminium products plant',
    'Aluminium foil converting and lacquer production plant',
    'Aluminium foil rolling plant',
    'Aluminium recycling and casting plant (billets and slabs)',
    'Aluminium rolling mill (coils, sheets, strips, circles and brazing alloys)',
    'Anthracite mine',
    'Brass and copper alloys extrusion plant (rods, tubes, bars, profiles and wire)',
    'Cement grinding unit',
    'Cement plant',
    'Cement plant (SK9)',
    'Cement plant with 4 vertical kilns and 3 cement mills',
    'Cement plant, four production lines, 13.5m tonnes per year capacity',
    'Chemical plant',
    'Chromium mine',
    'Chromium ore production and mineral processing unit',
    'Clay brick factories',
    'Clay brick factory',
    'Clay brick factory and brick slip line',
    'Coated copper tube and HVAC tube insulation plant',
    'Coin blanks, rings, circles and case and bullet cup plant',
    'Coke plant',
    'Compact equipment plant',
    'Copper and copper alloy rolling and extrusion plant',
    'Copper concentrator producing copper metal in concentrate with gold and silver by-products',
    'Copper mine (development)',
    'Copper mine with mining claims under Mineral Production Sharing Agreements; produces copper metal in concentrate with gold and silver by-products',
    'Copper tube plant (inner-grooved, insulated, clad and plain tubes)',
    'Copper, brass and alloy casting and recycling plant (billets and slabs)',
    'Copper-gold development project covering the Sta. Barbara I (formerly Boyongan) and Sta. Barbara II (formerly Bayugo) deposits',
    'Crude oil pipeline pumping station',
    'Crude oil pipelines',
    'Distribution centre',
    'Electric-arc steel melting shop (billets)',
    'Electric-arc steelworks and bar/special-plate rolling mill',
    'Electric-arc-furnace meltshop, rolling lines and rebar production',
    'Electrical connectors and tools plant',
    'Fastener plant / property (sale agreed)',
    'Ferroalloy furnaces, coke ovens and captive power',
    'Ferroalloy metallurgy unit with 14 electric furnaces',
    'Fertiliser blending plant and warehouse',
    'Fertiliser blending production facility',
    'Finned copper tube plant (enhanced inner and outer surfaces)',
    'Forest machine factory',
    'Glass container production plant',
    'Glass plant',
    'Grain silo and storage systems factory',
    'Graphite electrode and graphite products plant',
    'Graphite products, metallurgical briquettes and refractory plant',
    'Hard-rock quarry',
    'Integrated cement plant',
    'Integrated cement plant site (RK3)',
    'Integrated cement plant with 4 horizontal kilns (3 clinker, 1 lime) and 3 cement mills',
    'Integrated cement plant with one horizontal kiln and one cement mill',
    'Integrated iron and steel works (sinter, blast furnace, steel shop and continuous casters)',
    'Integrated limestone quarry, clinker and cement plant',
    'Integrated phosphate complex (yellow phosphorus plant) on 141.64 hectares of leasehold industrial land',
    'Integrated steelworks',
    'Iron ore mine',
    'Light-sections rolling mill',
    'Limestone quarry',
    'Manganese and iron ore mines',
    'Manganese ore mine',
    'Non-ferrous metals plant (brass bars and aluminium alloys)',
    'Petrochemical / fibre plant',
    'Phosphate and rare earth project (old phosphate mine)',
    'Printing press factory',
    'Rail and profile rolling mill',
    'Railway wheel production plant',
    'Rebar rolling mill',
    'Scrap processing and trading yard',
    'Scrap-based EAF billet plant, 300,000 tonnes per year, and rolling mill, 400,000 tonnes per year; wire rods and small sections',
    'Scrap-based EAF billet plant, 550,000 tonnes per year, and rebar rolling mill, 500,000 tonnes per year',
    'Scrap-based EAF billet plant, 550,000 tonnes per year, and rolling mill, 800,000 tonnes per year; bars, rebars and wire rods',
    'Stainless-steel tube mill',
    'Steel plant engineering works',
    'Steel plate mill',
    'Steel works',
    'Steelmaking and rolling plant',
    'Structural steel fabrication facility (JV)',
    'Structural steel fabrication site',
    'Tea estate',
    'Titanium zinc rolling plant',
    'Two LDPE/EVA resin plants, 158,000 tonnes per year combined capacity',
    'Underground block-cave copper-gold-silver mine and mill',
    'Wire products plant / HQ',
    'Zinc refinery / recycling',
    'Zinc smelter',
})
NEUTRAL_ASSET_TYPE_QUALIFIERS = (
    'SK9',
    'RK3',
    'JV',
    'development',
    'sale agreed',
)
# Forbidden-text detectors run on any asset_type outside the exact declared
# vocabulary. Dates include bare years; numbers with units include tonnes,
# hectares, metres and percentages; change wording covers the ordinary ways a
# plant label describes an expansion, extension, phase or capacity change.
ASSET_TYPE_DATE_RE = re.compile(
    r"\b(?:(?:19|20)\d{2}(?:-\d{2}(?:-\d{2})?)?|"
    r"(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|"
    r"Aug(?:ust)?|Sep(?:tember)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)\s+(?:19|20)\d{2})\b",
    re.I,
)
ASSET_TYPE_NUMBER_UNIT_RE = re.compile(
    r"\b\d[\d,]*(?:\.\d+)?\s*(?:million\s+|billion\s+)?(?:%|"
    r"(?:k?m|mm|cm|kg|g|t|mt|kt|mtpa|ktpa|ha|mw|kw|gw|mwh|gwh|ft|"
    r"tonnes?|tons?|hectares?|metres?|meters?|litres?|liters?|kilometres?|kilometers?)\b)",
    re.I,
)
ASSET_TYPE_CHANGE_RE = re.compile(
    r"\b(?:"
    r"lengthen(?:s|ed|ing)?|prolong(?:s|ed|ing)?|shorten(?:s|ed|ing)?|"
    r"increas(?:e|es|ed|ing)|decreas(?:e|es|ed|ing)|reduc(?:e|es|ed|ing|tion)|"
    r"rais(?:e|es|ed|ing)|lower(?:s|ed|ing)?|cut(?:s|ting)?|slash(?:es|ed|ing)?|"
    r"expand(?:s|ed|ing)?|expansion(?:s)?|extend(?:s|ed|ing)?|extension(?:s)?|"
    r"boost(?:s|ed|ing)?|doubl(?:e|es|ed|ing)|tripl(?:e|es|ed|ing)|grow(?:s|ing)?|grew|"
    r"add(?:s|ed|ing|ition(?:al|ally)?)?|extra|another|more|"
    r"complet(?:e|es|ed|ing|ion)|construct(?:s|ed|ing|ion)|debottleneck(?:s|ed|ing)?|"
    r"moderni[sz](?:e|es|ed|ing|ation)|upgrad(?:e|es|ed|ing)|retrofit(?:s|ted|ting)?|"
    r"replac(?:e|es|ed|ing|ement)|modif(?:y|ies|ied|ying|ication)|"
    r"convert(?:s|ed|ing|sion)?|install(?:s|ed|ing|ation)?|commiss?ion(?:s|ed|ing)?|"
    r"reopen(?:s|ed|ing)?|restart(?:s|ed|ing)?|mothball(?:s|ed|ing)?|"
    r"clos(?:e|es|ed|ing|ure)|shut(?:s|ting)?|shutdown|remov(?:e|es|ed|ing|al)|"
    r"phase|second|third|next|future|planned|proposed|approved|new|"
    r"line\s+(?:\d+|[ivxlcdm]+)|"
    r"under\s+construction"
    r")\b",
    re.I,
)

PADCAL_ID = "px-padcal-mine"
PADCAL_NEUTRAL_ASSET_TYPE = "Underground block-cave copper-gold-silver mine and mill"


def matches_neutral_asset_type(text):
    """Return True if text is a declared neutral type plus at most one qualifier."""
    if text in NEUTRAL_ASSET_TYPES:
        return True
    for base in NEUTRAL_ASSET_TYPES:
        if " (" in base:
            continue
        for qualifier in NEUTRAL_ASSET_TYPE_QUALIFIERS:
            if text == f"{base} ({qualifier})":
                return True
    return False


def asset_type_problem(text):
    """Return a failure message naming the offending text, or None when valid."""
    if not isinstance(text, str) or not text.strip():
        return "missing neutral asset_type text"
    if text in NEUTRAL_ASSET_TYPES:
        return None
    for label, rx in (
        ("date", ASSET_TYPE_DATE_RE),
        ("number with a unit", ASSET_TYPE_NUMBER_UNIT_RE),
        ("change wording", ASSET_TYPE_CHANGE_RE),
    ):
        m = rx.search(text)
        if m:
            article = "" if label == "change wording" else "a "
            return f"contains {article}{label} ({m.group(0)!r}); offending text {text!r}"
    if matches_neutral_asset_type(text):
        return None
    return (
        "does not match the closed neutral asset_type grammar "
        "(a declared neutral type plus at most one allowed neutral qualifier); "
        f"offending text {text!r}"
    )


def load_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def file_sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def git_json_at(commit, rel):
    proc = subprocess.run(
        ["git", "show", f"{commit}:{rel}"],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0:
        raise RuntimeError((proc.stderr or proc.stdout or "git show failed").strip()[:300])
    return json.loads(proc.stdout)


def parse_iso_date(value):
    if not isinstance(value, str) or not ISO_DATE_RE.fullmatch(value.strip()):
        return None
    try:
        return date.fromisoformat(value.strip())
    except ValueError:
        return None


def expected_months(as_of_date):
    out = []
    for i in range(11, -1, -1):
        mm = as_of_date.month - i
        yy = as_of_date.year
        while mm <= 0:
            mm += 12
            yy -= 1
        out.append(f"{yy:04d}-{mm:02d}")
    return out


def month_bounds(month):
    y, m = int(month[:4]), int(month[5:7])
    return date(y, m, 1), date(y, m, calendar.monthrange(y, m)[1])


def is_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def is_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


def asset_country(asset, company):
    loc = str(asset.get("location") or "")
    candidates = []
    for name in COUNTRY_BBOX:
        candidates.append((name, name))
    for alias, name in COUNTRY_ALIASES.items():
        candidates.append((alias, name))
    for alias, name in sorted(candidates, key=lambda x: len(x[0]), reverse=True):
        if re.search(r"\b" + re.escape(alias) + r"\b", loc, re.I):
            return name
    return (company or {}).get("country")


def claim_violations(text):
    """Return affirmative physical-change claim snippets, ignoring negated clauses."""
    text = str(text or "")
    hits = []
    seen = set()
    for rx in CLAIM_PATTERNS:
        for m in rx.finditer(text):
            start = m.start()
            prefix = text[max(0, start - 100):start]
            cut = max(prefix.rfind(ch) for ch in ".!?\n;:")
            clause = prefix[cut + 1:]
            if NEGATION_RE.search(clause):
                continue
            snippet = re.sub(r"\s+", " ", text[max(0, start - 30):min(len(text), m.end() + 50)]).strip()
            if snippet not in seen:
                seen.add(snippet)
                hits.append(snippet)
    return hits


def iter_strings(obj, prefix=""):
    if isinstance(obj, str):
        yield prefix, obj
    elif isinstance(obj, dict):
        for k, v in obj.items():
            p = f"{prefix}.{k}" if prefix else str(k)
            yield from iter_strings(v, p)
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            yield from iter_strings(v, f"{prefix}[{i}]")


def validate():
    failures = []
    passes = []

    def fail_asset(aid, field, message):
        failures.append(f"FAIL: asset {aid} field {field}: {message}")

    def fail_data(rel, field, message):
        failures.append(f"FAIL: {rel} field {field}: {message}")

    try:
        checks = load_json(CHECKS_PATH)
        assets_doc = load_json(ASSETS_PATH)
        companies_doc = load_json(COMPANIES_PATH)
    except Exception as e:  # noqa: BLE001
        return [f"FAIL: data/physical_checks.json field files: cannot read inputs: {e}"], []

    assets = assets_doc.get("assets") if isinstance(assets_doc, dict) else None
    companies = companies_doc.get("companies") if isinstance(companies_doc, dict) else None
    checks_assets = checks.get("assets") if isinstance(checks, dict) else None
    if not isinstance(assets, list) or not assets:
        return [f"FAIL: {ASSETS_REL} field assets: missing or empty asset list"], []
    if not isinstance(companies, list) or not companies:
        return [f"FAIL: {COMPANIES_REL} field companies: missing or empty company list"], []
    if not isinstance(checks_assets, dict) or not checks_assets:
        return [f"FAIL: {CHECKS_REL} field assets: missing or empty check map"], []

    as_of_raw = checks.get("as_of")
    as_of_date = parse_iso_date(str(as_of_raw or "")[:10])
    if as_of_date is None:
        return [f"FAIL: {CHECKS_REL} field as_of: expected YYYY-MM-DD timestamp, actual {as_of_raw!r}"], []

    asset_by_id = {a.get("id"): a for a in assets if isinstance(a, dict)}
    company_by_id = {c.get("id"): c for c in companies if isinstance(c, dict)}
    try:
        base_assets = git_json_at(COORD_PROVENANCE_BASE, ASSETS_REL).get("assets") or []
        base_checks_assets = git_json_at(COORD_PROVENANCE_BASE, CHECKS_REL).get("assets") or {}
    except Exception as e:  # noqa: BLE001
        return [
            f"FAIL: {ASSETS_REL} field coordinate_provenance: cannot read base {COORD_PROVENANCE_BASE[:7]} inputs: {e}"
        ], []
    base_asset_by_id = {a.get("id"): a for a in base_assets if isinstance(a, dict)}

    # --- honest-label guard on data and page text -------------------------
    claimed = checks.get("physical_changes_claimed")
    if not is_int(claimed) or claimed != 0:
        fail_data(
            CHECKS_REL,
            "physical_changes_claimed",
            f"expected integer 0 because no change detection was run, actual {claimed!r}",
        )
    method = str(checks.get("method") or "")
    method_lower = method.lower()
    if "no change detection was run" not in method_lower or "no physical change is claimed" not in method_lower:
        fail_data(
            CHECKS_REL,
            "method",
            'expected "No change detection was run" and "no physical change is claimed" in the method text',
        )
    for path, text in iter_strings({k: v for k, v in checks.items() if k != "assets"}):
        for hit in claim_violations(text):
            fail_data(CHECKS_REL, path, f"affirmative physical-change claim: {hit!r}")
    for aid, rec in checks_assets.items():
        if not isinstance(rec, dict):
            fail_asset(aid, "record", "check record is not an object")
            continue
        for path, text in iter_strings(rec):
            for hit in claim_violations(text):
                fail_asset(aid, path, f"affirmative physical-change claim: {hit!r}")
    for a in assets:
        if not isinstance(a, dict):
            continue
        aid = a.get("id") or "?"
        asset_type = a.get("asset_type")
        problem = asset_type_problem(asset_type)
        if problem:
            fail_asset(aid, "asset_type", problem)
        for path, text in iter_strings(a):
            for hit in claim_violations(text):
                fail_asset(aid, path, f"affirmative physical-change claim: {hit!r}")
    for rel in ("data/site.json", "data/companies.json", "data/evidence.json"):
        p = ROOT / rel
        if not p.is_file():
            continue
        try:
            doc = load_json(p)
        except Exception:  # noqa: BLE001
            continue
        for path, text in iter_strings(doc):
            for hit in claim_violations(text):
                fail_data(rel, path, f"affirmative physical-change claim: {hit!r}")
    for rel in ("index.html", APP_REL):
        p = ROOT / rel
        if not p.is_file():
            fail_data(rel, "physical_change_claim", "page file missing")
            continue
        text = p.read_text(encoding="utf-8")
        for hit in claim_violations(text):
            failures.append(f"FAIL: page {rel} field physical_change_claim: affirmative physical-change claim: {hit!r}")
        if rel == APP_REL:
            lower = text.lower()
            if "no physical change" not in lower or "no change detection" not in lower:
                failures.append(
                    f"FAIL: page {rel} field physical_change_label: expected the page to say no physical change is claimed and no change detection was run"
                )

    app_src = (ROOT / APP_REL).read_text(encoding="utf-8") if (ROOT / APP_REL).is_file() else ""
    for field, needle, what in (
        ("physical_ui.months", '<details class="pf-months"', "checked asset opens a month-by-month details strip"),
        ("physical_ui.bars", 'class="pf-month"', "monthly strip renders month bars"),
        ("physical_ui.clear_bars", 'class="pf-clear"', "monthly strip renders clear-scene bars"),
        ("physical_ui.latest_clear", "stac.latest_clear_date", "monthly strip shows the latest clear date"),
        ("physical_ui.row_source", "cited asset source", "monthly strip includes the cited source link"),
        ("physical_ui.reason", 'class="pf-reason"', "unchecked assets render a reason element"),
        ("physical_ui.coverage", 'data-pd="coverage.classification.label"', "page shows the coverage classification"),
        ("physical_ui.denominator", 'data-pd="denominator_30d.note"', "page quotes the 30-day external denominator"),
    ):
        if needle not in app_src:
            failures.append(f"FAIL: page {APP_REL} field {field}: expected {what} (missing {needle!r})")

    # --- per-asset checks -------------------------------------------------
    checked_count = 0
    unchecked_count = 0
    reason_counts = {}
    months_expected = expected_months(as_of_date)

    for a in assets:
        aid = a.get("id")
        if aid not in checks_assets:
            fail_asset(str(aid), "status", "asset has no entry in data/physical_checks.json")
            continue
        rec = checks_assets.get(aid)
        if not isinstance(rec, dict):
            fail_asset(str(aid), "record", "check record is not an object")
            continue
        status = rec.get("status")
        company = company_by_id.get(a.get("company_id")) or {}
        country = asset_country(a, company)
        has_coords = is_number(a.get("lat")) and is_number(a.get("lon"))
        has_query = isinstance(a.get("geocode_query"), str) and bool(a.get("geocode_query").strip())
        base_a = base_asset_by_id.get(aid)
        base_ch = base_checks_assets.get(aid) if isinstance(base_checks_assets.get(aid), dict) else {}
        coord_changed = bool(has_coords or has_query) and (
            base_a is None
            or base_a.get("lat") != a.get("lat")
            or base_a.get("lon") != a.get("lon")
            or (base_a.get("geocode_query") or None) != (a.get("geocode_query") or None)
        )
        if status == "checked" and not coord_changed and (has_coords or has_query):
            if base_ch.get("status") != "checked" or base_ch.get("lat") != rec.get("lat") or base_ch.get("lon") != rec.get("lon"):
                coord_changed = True
        if has_coords or has_query:
            url = a.get("coord_source_url")
            read_raw = a.get("coord_read_date")
            url_ok = isinstance(url, str) and bool(re.match(r"^https?://\S+$", url.strip()))
            read_d = parse_iso_date(read_raw)
            if coord_changed:
                if not url_ok:
                    fail_asset(str(aid), "coord_source_url", f"new or changed coordinate missing a cited http/https source URL, actual {url!r}")
                if read_d is None:
                    fail_asset(str(aid), "coord_read_date", f"new or changed coordinate missing a read date in YYYY-MM-DD, actual {read_raw!r}")
                elif read_d > as_of_date:
                    fail_asset(str(aid), "coord_read_date", f"read date {read_raw!r} is after as_of {as_of_date.isoformat()}")
            else:
                if "coord_source_url" in a and not url_ok:
                    fail_asset(str(aid), "coord_source_url", f"invalid cited http/https source URL, actual {url!r}")
                if "coord_read_date" in a:
                    if read_d is None:
                        fail_asset(str(aid), "coord_read_date", f"invalid read date YYYY-MM-DD, actual {read_raw!r}")
                    elif read_d > as_of_date:
                        fail_asset(str(aid), "coord_read_date", f"read date {read_raw!r} is after as_of {as_of_date.isoformat()}")
        if status == "checked":
            checked_count += 1
            # point coordinates and country bounding box
            lat, lon = rec.get("lat"), rec.get("lon")
            lat_ok = is_number(lat) and -90.0 <= float(lat) <= 90.0
            lon_ok = is_number(lon) and -180.0 <= float(lon) <= 180.0
            if not lat_ok:
                fail_asset(str(aid), "lat", f"expected numeric latitude in -90..90, actual {lat!r}")
            if not lon_ok:
                fail_asset(str(aid), "lon", f"expected numeric longitude in -180..180, actual {lon!r}")
            if country not in COUNTRY_BBOX:
                fail_asset(str(aid), "country", f"no country bounding box for {country!r}")
            elif lat_ok and lon_ok:
                min_lat, max_lat, min_lon, max_lon = COUNTRY_BBOX[country]
                if not (min_lat <= float(lat) <= max_lat):
                    fail_asset(
                        str(aid),
                        "lat",
                        f"{lat!r} is outside the {country} bounding box lat {min_lat}..{max_lat}",
                    )
                if not (min_lon <= float(lon) <= max_lon):
                    fail_asset(
                        str(aid),
                        "lon",
                        f"{lon!r} is outside the {country} bounding box lon {min_lon}..{max_lon}",
                    )
            if not isinstance(a.get("coord_source"), str) and not isinstance(rec.get("geocoded"), dict):
                fail_asset(str(aid), "point_source", "checked point has neither recorded coord_source nor geocoded record")
            if not isinstance(rec.get("point_source"), str) or not rec.get("point_source", "").strip():
                fail_asset(str(aid), "point_source", "checked asset missing named point source")
            if "lat" in a or "lon" in a:
                alat, alon = a.get("lat"), a.get("lon")
                if is_number(alat) and is_number(alon) and lat_ok and lon_ok:
                    if abs(float(alat) - float(lat)) > 1e-6 or abs(float(alon) - float(lon)) > 1e-6:
                        fail_asset(
                            str(aid),
                            "lat",
                            f"assets.geo.json recorded coordinate ({alat}, {alon}) differs from physical_checks ({lat}, {lon})",
                        )
                elif is_number(alat) and is_number(alon):
                    min_lat, max_lat, min_lon, max_lon = COUNTRY_BBOX.get(country, (-90, 90, -180, 180))
                    if not (min_lat <= float(alat) <= max_lat):
                        fail_asset(str(aid), "lat", f"assets.geo.json {alat!r} outside {country} bounding box")
                    if not (min_lon <= float(alon) <= max_lon):
                        fail_asset(str(aid), "lon", f"assets.geo.json {alon!r} outside {country} bounding box")
            s = rec.get("stac")
            if not isinstance(s, dict):
                fail_asset(str(aid), "stac", "checked asset missing stac object")
                continue
            if not is_int(s.get("scenes_in_window")) or s.get("scenes_in_window", 0) < 1:
                fail_asset(str(aid), "stac.scenes_in_window", f"expected positive integer, actual {s.get('scenes_in_window')!r}")
            if not is_int(s.get("scenes_under_30pct_cloud")) or s.get("scenes_under_30pct_cloud", -1) < 0:
                fail_asset(str(aid), "stac.scenes_under_30pct_cloud", f"expected non-negative integer, actual {s.get('scenes_under_30pct_cloud')!r}")
            if not isinstance(s.get("count_capped"), bool):
                fail_asset(str(aid), "stac.count_capped", "expected boolean count_capped")
            if not isinstance(s.get("latest_scene"), dict):
                fail_asset(str(aid), "stac.latest_scene", "expected latest_scene object")

            # 12-month monthly series
            monthly = s.get("monthly")
            if not isinstance(monthly, list) or len(monthly) != 12:
                actual_len = len(monthly) if isinstance(monthly, list) else type(monthly).__name__
                fail_asset(
                    str(aid),
                    "stac.monthly",
                    f"expected 12 calendar months {months_expected}, actual {actual_len}",
                )
                monthly = None
            if s.get("monthly_window_start") != months_expected[0]:
                fail_asset(
                    str(aid),
                    "stac.monthly_window_start",
                    f"expected {months_expected[0]}, actual {s.get('monthly_window_start')!r}",
                )
            if s.get("monthly_window_end") != months_expected[-1]:
                fail_asset(
                    str(aid),
                    "stac.monthly_window_end",
                    f"expected {months_expected[-1]}, actual {s.get('monthly_window_end')!r}",
                )
            if not isinstance(s.get("monthly_count_capped"), bool):
                fail_asset(str(aid), "stac.monthly_count_capped", "expected boolean monthly_count_capped")
            if monthly is not None:
                total_scenes = 0
                monthly_latest = []
                for i, row in enumerate(monthly):
                    expect_month = months_expected[i]
                    if not isinstance(row, dict):
                        fail_asset(str(aid), f"stac.monthly[{i}]", "month row is not an object")
                        continue
                    if row.get("month") != expect_month:
                        fail_asset(
                            str(aid),
                            f"stac.monthly[{i}].month",
                            f"expected {expect_month}, actual {row.get('month')!r}",
                        )
                    scenes = row.get("scenes")
                    clear = row.get("clear_scenes")
                    if not is_int(scenes) or scenes < 0:
                        fail_asset(str(aid), f"stac.monthly[{i}].scenes", f"expected non-negative integer, actual {scenes!r}")
                        scenes = 0
                    if not is_int(clear) or clear < 0 or clear > scenes:
                        fail_asset(
                            str(aid),
                            f"stac.monthly[{i}].clear_scenes",
                            f"expected integer 0..scenes ({scenes}), actual {clear!r}",
                        )
                        clear = None
                    total_scenes += scenes
                    latest_raw = row.get("latest_clear_date")
                    if clear == 0:
                        if latest_raw is not None:
                            fail_asset(
                                str(aid),
                                f"stac.monthly[{i}].latest_clear_date",
                                f"expected null when clear_scenes is 0, actual {latest_raw!r}",
                            )
                    elif clear is not None and clear > 0:
                        latest_d = parse_iso_date(latest_raw)
                        if latest_d is None:
                            fail_asset(
                                str(aid),
                                f"stac.monthly[{i}].latest_clear_date",
                                f"expected YYYY-MM-DD when clear_scenes is {clear}, actual {latest_raw!r}",
                            )
                        else:
                            m_start, m_end = month_bounds(expect_month)
                            if m_end > as_of_date:
                                m_end = as_of_date
                            if latest_d < m_start or latest_d > m_end:
                                fail_asset(
                                    str(aid),
                                    f"stac.monthly[{i}].latest_clear_date",
                                    f"{latest_raw} is outside month {expect_month} through as_of {as_of_date.isoformat()}",
                                )
                            if latest_d > as_of_date:
                                fail_asset(
                                    str(aid),
                                    f"stac.monthly[{i}].latest_clear_date",
                                    f"{latest_raw} is in the future relative to as_of {as_of_date.isoformat()}",
                                )
                            monthly_latest.append(latest_d)
                if s.get("monthly_scenes_in_window") != total_scenes:
                    fail_asset(
                        str(aid),
                        "stac.monthly_scenes_in_window",
                        f"expected sum of monthly scenes {total_scenes}, actual {s.get('monthly_scenes_in_window')!r}",
                    )
                expected_latest = max(monthly_latest).isoformat() if monthly_latest else None
            else:
                expected_latest = None
            top_latest_raw = s.get("latest_clear_date")
            top_latest = parse_iso_date(top_latest_raw)
            if top_latest is not None and top_latest > as_of_date:
                fail_asset(
                    str(aid),
                    "stac.latest_clear_date",
                    f"{top_latest_raw} is in the future relative to as_of {as_of_date.isoformat()}",
                )
            if monthly is not None:
                if expected_latest is None:
                    if top_latest_raw is not None:
                        fail_asset(
                            str(aid),
                            "stac.latest_clear_date",
                            f"expected null when no monthly clear scene exists, actual {top_latest_raw!r}",
                        )
                elif top_latest_raw != expected_latest:
                    fail_asset(
                        str(aid),
                        "stac.latest_clear_date",
                        f"expected latest monthly clear date {expected_latest}, actual {top_latest_raw!r}",
                    )

            # 30-day STAC service denominator beside our paginated count
            w30 = s.get("window_30d")
            if not isinstance(w30, dict):
                fail_asset(str(aid), "stac.window_30d", "checked asset missing 30-day window record")
            else:
                sr = w30.get("service_reported_scenes")
                our = w30.get("our_scenes_in_window")
                if not is_int(sr) or sr < 0:
                    fail_asset(str(aid), "stac.window_30d.service_reported_scenes", f"expected non-negative integer, actual {sr!r}")
                if not is_int(our) or our < 0:
                    fail_asset(str(aid), "stac.window_30d.our_scenes_in_window", f"expected non-negative integer, actual {our!r}")
                oc = w30.get("our_clear_scenes")
                if not is_int(oc) or oc < 0 or (is_int(our) and oc > our):
                    fail_asset(str(aid), "stac.window_30d.our_clear_scenes", f"expected integer 0..our_scenes, actual {oc!r}")
                if not isinstance(w30.get("count_capped"), bool):
                    fail_asset(str(aid), "stac.window_30d.count_capped", "expected boolean count_capped")
                if is_int(sr) and sr > 0 and is_int(our):
                    exp_diff = round(abs(our - sr) / sr * 100.0, 1)
                    if w30.get("difference_pct") != exp_diff:
                        fail_asset(
                            str(aid),
                            "stac.window_30d.difference_pct",
                            f"expected {exp_diff}, actual {w30.get('difference_pct')!r}",
                        )
                    exp_over = exp_diff > 20.0
                    if w30.get("disagrees_over_20pct") is not exp_over:
                        fail_asset(
                            str(aid),
                            "stac.window_30d.disagrees_over_20pct",
                            f"expected {exp_over}, actual {w30.get('disagrees_over_20pct')!r}",
                        )
                ws, we = parse_iso_date(w30.get("window_start")), parse_iso_date(w30.get("window_end"))
                if ws is None or we is None:
                    fail_asset(str(aid), "stac.window_30d.window_start/window_end", "expected YYYY-MM-DD dates")
                else:
                    if we != as_of_date:
                        fail_asset(
                            str(aid),
                            "stac.window_30d.window_end",
                            f"expected as_of date {as_of_date.isoformat()}, actual {we.isoformat()}",
                        )
                    exp_start = as_of_date - timedelta(days=30)
                    if ws != exp_start:
                        fail_asset(
                            str(aid),
                            "stac.window_30d.window_start",
                            f"expected {exp_start.isoformat()}, actual {ws.isoformat()}",
                        )
        elif status == "not_geocoded":
            unchecked_count += 1
            reason = rec.get("reason_code")
            if reason not in ALLOWED_REASONS:
                fail_asset(
                    str(aid),
                    "reason_code",
                    f"expected one of {list(ALLOWED_REASONS)}, actual {reason!r}",
                )
            else:
                reason_counts[reason] = reason_counts.get(reason, 0) + 1
            note = rec.get("note")
            if not isinstance(note, str) or not note.strip():
                fail_asset(str(aid), "note", "unchecked asset missing named reason note")
            asset_reason = a.get("unchecked_reason")
            if reason in ALLOWED_REASONS and asset_reason != reason:
                fail_asset(
                    str(aid),
                    "reason_code",
                    f"assets.geo.json unchecked_reason {asset_reason!r} differs from check reason_code {reason!r}",
                )
        else:
            fail_asset(str(aid), "status", f"expected checked or not_geocoded, actual {status!r}")

    # --- coverage tables and classification ------------------------------
    try:
        expected_cov = fpc.build_coverage(assets, companies, checks_assets)
    except Exception as e:  # noqa: BLE001
        expected_cov = None
        fail_data(CHECKS_REL, "coverage", f"cannot recompute coverage: {e}")
    cov = checks.get("coverage")
    if not isinstance(cov, dict):
        fail_data(CHECKS_REL, "coverage", "missing coverage object")
    elif expected_cov is not None:
        for key in ("total", "checked", "unchecked", "checked_share_pct", "failing_checks", "by_point_source"):
            if cov.get(key) != expected_cov[key]:
                fail_data(CHECKS_REL, f"coverage.{key}", f"expected {expected_cov[key]!r}, actual {cov.get(key)!r}")
        for axis in ("by_asset_type", "by_country", "by_region"):
            actual_rows = cov.get(axis)
            exp_rows = expected_cov[axis]
            if actual_rows != exp_rows:
                if isinstance(actual_rows, list):
                    label = axis[3:]
                    amap = {r.get(label): r for r in actual_rows if isinstance(r, dict)}
                    emap = {r.get(label): r for r in exp_rows}
                    shown = 0
                    for k in sorted(set(amap) | set(emap)):
                        if amap.get(k) != emap.get(k):
                            fail_data(
                                CHECKS_REL,
                                f"coverage.{axis}[{k!r}]",
                                f"expected {emap.get(k)!r}, actual {amap.get(k)!r}",
                            )
                            shown += 1
                            if shown >= 5:
                                break
                    if shown == 0:
                        fail_data(CHECKS_REL, f"coverage.{axis}", "row order or shape differs from recomputed coverage")
                else:
                    fail_data(CHECKS_REL, f"coverage.{axis}", f"expected list, actual {type(actual_rows).__name__}")
        cls = cov.get("classification")
        exp_cls = expected_cov["classification"]
        if not isinstance(cls, dict):
            fail_data(CHECKS_REL, "coverage.classification", "missing classification object")
        else:
            if cls.get("label") not in ALLOWED_CLASSES:
                fail_data(CHECKS_REL, "coverage.classification.label", f"unknown label {cls.get('label')!r}")
            if cls.get("label") != exp_cls["label"]:
                fail_data(
                    CHECKS_REL,
                    "coverage.classification.label",
                    f"expected {exp_cls['label']!r}, actual {cls.get('label')!r}",
                )
            if cls != exp_cls:
                fail_data(CHECKS_REL, "coverage.classification", "classification details differ from recomputed coverage")
            checked_total = expected_cov["checked"]
            dom_source = expected_cov["by_point_source"][0]["share_pct"] if expected_cov["by_point_source"] else 0.0
            dom_country = exp_cls["dominant_country"]["share_pct"]
            if checked_total and (dom_source > 50.0 or dom_country > 50.0) and cls.get("label") != "low diversity":
                fail_data(
                    CHECKS_REL,
                    "coverage.classification.label",
                    f"one source or country supplies more than half of checked assets (source {dom_source}%, country {dom_country}%); expected 'low diversity', actual {cls.get('label')!r}",
                )
            if not isinstance(cls.get("reason"), str) or not cls.get("reason", "").strip():
                fail_data(CHECKS_REL, "coverage.classification.reason", "classification reason missing")

    # --- aggregate 30-day denominator ------------------------------------
    denom = checks.get("denominator_30d")
    if not isinstance(denom, dict):
        fail_data(CHECKS_REL, "denominator_30d", "missing denominator_30d object")
    else:
        checked_recs = [v for v in checks_assets.values() if isinstance(v, dict) and v.get("status") == "checked"]
        service_total = 0
        our_total = 0
        missing_service = []
        over_20 = []
        for aid in sorted(checks_assets):
            rec = checks_assets.get(aid)
            if not isinstance(rec, dict) or rec.get("status") != "checked":
                continue
            w = ((rec.get("stac") or {}).get("window_30d")) if isinstance(rec.get("stac"), dict) else None
            if not isinstance(w, dict):
                continue
            sr = w.get("service_reported_scenes")
            if is_int(sr):
                service_total += sr
            else:
                missing_service.append(aid)
            if is_int(w.get("our_scenes_in_window")):
                our_total += w["our_scenes_in_window"]
            if w.get("disagrees_over_20pct"):
                over_20.append(aid)
        exp_diff = round(abs(our_total - service_total) / service_total * 100.0, 1) if service_total else None
        exp_disagrees = bool((exp_diff is not None and exp_diff > 20.0) or over_20 or missing_service)
        expected_denom = {
            "window_days": 30,
            "window_start": (as_of_date - timedelta(days=30)).isoformat(),
            "window_end": as_of_date.isoformat(),
            "assets_checked": len(checked_recs),
            "service_reported_total": service_total,
            "our_total": our_total,
            "difference_pct": exp_diff,
            "disagrees_over_20pct": exp_disagrees,
            "assets_over_20pct": sorted(over_20),
            "missing_service_count_assets": sorted(missing_service),
        }
        for key, want in expected_denom.items():
            if denom.get(key) != want:
                fail_data(CHECKS_REL, f"denominator_30d.{key}", f"expected {want!r}, actual {denom.get(key)!r}")
        note = denom.get("note")
        if not isinstance(note, str) or not note.strip():
            fail_data(CHECKS_REL, "denominator_30d.note", "denominator note missing")
        else:
            if str(service_total) not in note or str(our_total) not in note:
                fail_data(
                    CHECKS_REL,
                    "denominator_30d.note",
                    f"note must quote both counts ({service_total} service-reported and {our_total} ours)",
                )
            if exp_disagrees:
                low = note.lower()
                if "disagree" not in low or not any(x in low for x in ("explain", "gap can come from", "because")):
                    fail_data(
                        CHECKS_REL,
                        "denominator_30d.note",
                        "when counts disagree by more than 20 percent the note must say so and explain the gap",
                    )

    if not failures:
        passes.append(
            f"PASS physical layer: {checked_count} checked assets with 12-month monthly series, {unchecked_count} "
            f"unchecked assets with named reasons {dict(sorted(reason_counts.items()))}; coverage classified "
            f"{(cov or {}).get('classification', {}).get('label')!r}; 30-day STAC service count "
            f"{(denom or {}).get('service_reported_total')} beside ours {(denom or {}).get('our_total')} "
            f"({(denom or {}).get('difference_pct')}% difference); honest-label guard active"
        )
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
    if target_rel.endswith(".json"):
        doc = json.loads(original.decode("utf-8"))
        expected_part = mutate(doc)
        mutated = (json.dumps(doc, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    else:
        text = original.decode("utf-8")
        expected_part = mutate(text)
        mutated = expected_part[1].encode("utf-8") if isinstance(expected_part, tuple) else text.encode("utf-8")
        if isinstance(expected_part, tuple):
            expected_part = expected_part[0]
    if mutated == original:
        raise RuntimeError(f"mutation {name} did not change bytes in {target_rel}")
    proc = None
    try:
        path.write_bytes(mutated)
        proc = run_check_only()
    finally:
        path.write_bytes(original)
    after_raw = path.read_bytes()
    after = hashlib.sha256(after_raw).hexdigest()
    if after != before or after_raw != original:
        raise RuntimeError(f"mutation {name} restore is not byte-equal for {target_rel}: {before} != {after}")
    output = (proc.stdout or "") + (proc.stderr or "")
    lines = [ln for ln in output.splitlines() if ln.startswith("FAIL: ")]
    if proc.returncode != 1:
        raise RuntimeError(f"mutation {name} expected checker exit 1, actual {proc.returncode}; output={output[:500]}")
    hits = [ln for ln in lines if expected_part in ln]
    if not hits:
        raise RuntimeError(
            f"mutation {name} expected failure containing {expected_part!r}, actual FAIL lines: {lines[:8]}"
        )
    print(f"PROOF {name}: checker exit {proc.returncode}; red line: {hits[0]}")
    print(f"PROOF {name}: restored {target_rel} byte-equal sha256={after}")
    proofs.append(name)


def mutate_empty_monthly(checks):
    aid = next(aid for aid, rec in checks["assets"].items() if isinstance(rec, dict) and rec.get("status") == "checked")
    checks["assets"][aid]["stac"]["monthly"] = []
    return f"asset {aid} field stac.monthly"


def mutate_future_latest_clear(checks):
    aid = next(aid for aid, rec in checks["assets"].items() if isinstance(rec, dict) and rec.get("status") == "checked")
    checks["assets"][aid]["stac"]["latest_clear_date"] = "2999-01-01"
    return f"asset {aid} field stac.latest_clear_date"


def mutate_remove_reason(checks):
    aid = next(aid for aid, rec in checks["assets"].items() if isinstance(rec, dict) and rec.get("status") == "not_geocoded")
    checks["assets"][aid].pop("reason_code", None)
    return f"asset {aid} field reason_code"


def mutate_outside_bbox(checks):
    aid = "nippon-soda-takaoka"
    rec = checks["assets"].get(aid)
    if not isinstance(rec, dict) or rec.get("status") != "checked":
        aid = next(aid for aid, rec in checks["assets"].items() if isinstance(rec, dict) and rec.get("status") == "checked")
    checks["assets"][aid]["lat"] = 0.0
    return f"asset {aid} field lat"


def mutate_missing_coord_source_url(assets):
    aid = "sligro-veghel-distribution-centre"
    asset = next((a for a in assets["assets"] if isinstance(a, dict) and a.get("id") == aid), None)
    if asset is None or "coord_source_url" not in asset:
        raise RuntimeError(f"asset {aid} coord_source_url not found in assets.geo.json")
    asset.pop("coord_source_url")
    return f"asset {aid} field coord_source_url"


def mutate_missing_coord_read_date(assets):
    aid = "vicat-enieu-quarry"
    asset = next((a for a in assets["assets"] if isinstance(a, dict) and a.get("id") == aid), None)
    if asset is None or "coord_read_date" not in asset:
        raise RuntimeError(f"asset {aid} coord_read_date not found in assets.geo.json")
    asset.pop("coord_read_date")
    return f"asset {aid} field coord_read_date"


def mutate_outside_bbox_france(checks):
    aid = "vicat-enieu-quarry"
    rec = checks["assets"].get(aid)
    if not isinstance(rec, dict) or rec.get("status") != "checked":
        raise RuntimeError(f"asset {aid} is not a checked point in physical_checks.json")
    rec["lat"] = 0.0
    return f"asset {aid} field lat: 0.0 is outside the France bounding box"


def mutate_claim_flag(checks):
    checks["physical_changes_claimed"] = 1
    return "field physical_changes_claimed"


def mutate_claim_note(checks):
    aid = next(aid for aid, rec in checks["assets"].items() if isinstance(rec, dict) and rec.get("status") == "checked")
    checks["assets"][aid]["note"] = "A physical change was detected at this plant."
    return f"asset {aid} field note"


def mutate_claim_page(text):
    old = "No physical change claimed."
    new = "A physical change was detected."
    if old not in text:
        raise RuntimeError("page mutation target 'No physical change claimed.' not found in app.js")
    return "page app.js field physical_change_claim", text.replace(old, new, 1)


def mutate_asset_type_append(aid, suffix, sep="; "):
    def mutate(assets):
        asset = next((a for a in assets["assets"] if isinstance(a, dict) and a.get("id") == aid), None)
        if asset is None:
            raise RuntimeError(f"asset {aid} not found in assets.geo.json")
        if aid == PADCAL_ID and asset.get("asset_type") != PADCAL_NEUTRAL_ASSET_TYPE:
            raise RuntimeError(
                f"asset {PADCAL_ID} expected neutral asset_type {PADCAL_NEUTRAL_ASSET_TYPE!r}, "
                f"actual {asset.get('asset_type')!r}"
            )
        old = str(asset.get("asset_type") or "")
        asset["asset_type"] = old + sep + suffix
        return f"asset {aid} field asset_type"
    return mutate


def mutate_asset_type_nonsense(assets):
    aid = "cmsb-mambong-cement"
    asset = next((a for a in assets["assets"] if isinstance(a, dict) and a.get("id") == aid), None)
    if asset is None:
        asset = assets["assets"][0]
        aid = asset.get("id") or "?"
    asset["asset_type"] = "widget"
    return f"asset {aid} field asset_type"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check-only", action="store_true", help="run checks without mutation proofs")
    args = ap.parse_args()

    failures, passes = validate()
    if failures:
        for line in failures:
            print(line)
        print(f"check_physical_layer.py: FAIL ({len(failures)} problem(s))")
        return 1
    for line in passes:
        print(line)

    proofs = []
    if not args.check_only:
        try:
            mutation_proof("empty one asset's monthly series", CHECKS_REL, mutate_empty_monthly, proofs)
            mutation_proof("latest clear date in the future", CHECKS_REL, mutate_future_latest_clear, proofs)
            mutation_proof("remove one ungeocoded reason", CHECKS_REL, mutate_remove_reason, proofs)
            mutation_proof("coordinate outside country bounding box", CHECKS_REL, mutate_outside_bbox, proofs)
            mutation_proof("remove one new coordinate source URL", ASSETS_REL, mutate_missing_coord_source_url, proofs)
            mutation_proof("remove one new coordinate read date", ASSETS_REL, mutate_missing_coord_read_date, proofs)
            mutation_proof("new France coordinate outside country bounding box", CHECKS_REL, mutate_outside_bbox_france, proofs)
            mutation_proof("honest-label data field claims a physical change", CHECKS_REL, mutate_claim_flag, proofs)
            mutation_proof("honest-label data asset note claims a physical change", CHECKS_REL, mutate_claim_note, proofs)
            mutation_proof("honest-label page app.js claims a physical change", APP_REL, mutate_claim_page, proofs)
            mutation_proof(
                "asset_type mine life lengthened", ASSETS_REL,
                mutate_asset_type_append(PADCAL_ID, "mine life lengthened to December 2032"), proofs,
            )
            mutation_proof(
                "asset_type capacity raised", ASSETS_REL,
                mutate_asset_type_append("cmsb-mambong-cement", "capacity raised to 1.9 Mt"), proofs,
            )
            mutation_proof(
                "asset_type additional kiln", ASSETS_REL,
                mutate_asset_type_append("cmsb-mambong-cement", "additional kiln"), proofs,
            )
            mutation_proof(
                "asset_type second production line", ASSETS_REL,
                mutate_asset_type_append("cmsb-mambong-cement", "second production line"), proofs,
            )
            mutation_proof(
                "asset_type phase wording", ASSETS_REL,
                mutate_asset_type_append("cmsb-mambong-cement", "phase 2", sep=", "), proofs,
            )
            mutation_proof(
                "asset_type debottlenecking", ASSETS_REL,
                mutate_asset_type_append("cmsb-mambong-cement", "debottlenecking"), proofs,
            )
            mutation_proof(
                "asset_type bare date", ASSETS_REL,
                mutate_asset_type_append("cmsb-mambong-cement", "2028 completion removed"), proofs,
            )
            mutation_proof(
                "asset_type nonsense type", ASSETS_REL, mutate_asset_type_nonsense, proofs,
            )
        except Exception as e:  # noqa: BLE001
            print(f"FAIL: {CHECKS_REL} field mutation_proof: {e}")
            print("check_physical_layer.py: FAIL (mutation proof did not hold)")
            return 1

    proof_note = "" if args.check_only else f", {len(proofs)} mutation proofs with byte-equal restore"
    print(f"check_physical_layer.py: PASS{proof_note}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
