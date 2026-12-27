#!/usr/bin/env python3
"""Physical Reality check: free data only.

For each registered asset in data/assets.geo.json:
  1. Use the recorded coordinates where present (point source named per asset), or geocode the published
     address with OpenStreetMap Nominatim (free, ODbL) if coordinates are missing.
  2. Query the free Earth Search STAC API (Element 84, AWS) for Sentinel-2 L2A scenes over the last N days.
     Follow the STAC next links until every page is fetched, so counts are complete; flag count_capped
     if the pagination guard is reached before the archive total.
  3. Record what the archive actually returns (scene count, latest scene, lowest cloud cover).
     This is an AVAILABILITY check, not change detection. It never claims a physical change.

Output: data/physical_checks.json (as-of timestamp written into the file).
"""
import calendar
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GEO_IN = ROOT / "data" / "assets.geo.json"
OUT = ROOT / "data" / "physical_checks.json"
COMPANIES_IN = ROOT / "data" / "companies.json"
STAC = "https://earth-search.aws.element84.com/v1/search"
NOMINATIM = "https://nominatim.openstreetmap.org/search"
UA = "smallcap-codex/1.0 (open-source international small-cap research tool)"
WINDOW_DAYS = 90
DENOMINATOR_DAYS = 30
SERIES_MONTHS = 12
CLOUD_COVER_THRESHOLD_PCT = 30
NOMINAL_REVISIT_DAYS = 5
STAC_PAGE_LIMIT = 100


class AmbiguousPageError(RuntimeError):
    """A full STAC page had no next link and was not marked capped."""


def http_json(url, body=None):
    data = None
    headers = {"User-Agent": UA, "Accept": "application/json"}
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers)
    with urllib.request.urlopen(req, timeout=45) as r:
        return json.loads(r.read().decode("utf-8"))


def geocode(query):
    q = urllib.parse.urlencode({"q": query, "format": "json", "limit": 1})
    res = http_json(f"{NOMINATIM}?{q}")
    if not res:
        return None
    top = res[0]
    return {
        "lat": float(top["lat"]),
        "lon": float(top["lon"]),
        "matched": top.get("display_name"),
        "source": "OpenStreetMap Nominatim (ODbL)",
    }


def stac_check(lat, lon, start, end):
    d = 0.006  # ~650 m half-box around the registered point
    limit = STAC_PAGE_LIMIT
    body = {
        "collections": ["sentinel-2-l2a"],
        "bbox": [lon - d, lat - d, lon + d, lat + d],
        "datetime": f"{start}T00:00:00Z/{end}T23:59:59Z",
        "limit": limit,
        "sortby": [{"field": "properties.datetime", "direction": "desc"}],
    }
    scenes = []
    seen = set()
    pages = 0
    capped = False
    matched = None
    while True:
        res = http_json(STAC, body)
        pages += 1
        feats = res.get("features", [])
        for f in feats:
            fid = f.get("id")
            if fid in seen:
                continue
            seen.add(fid)
            p = f.get("properties", {})
            scenes.append({
                "id": fid,
                "datetime": p.get("datetime"),
                "cloud_cover": p.get("eo:cloud_cover"),
                "platform": p.get("platform"),
            })
        if res.get("numberMatched") is not None:
            matched = int(res["numberMatched"])
        elif isinstance(res.get("context"), dict) and res["context"].get("matched") is not None:
            matched = int(res["context"]["matched"])
        nxt = next((l.get("body") for l in res.get("links", []) if l.get("rel") == "next"), None)
        more_expected = matched is not None and len(scenes) < matched
        if len(feats) == limit and not nxt and not more_expected:
            raise AmbiguousPageError(
                f"STAC query returned exactly the page limit ({limit} features) with no next link and no cap flag; "
                f"expected next link or count_capped=true, actual next_link=None count_capped=false (pages_fetched={pages})"
            )
        if matched is not None and len(scenes) >= matched:
            break
        if not feats:
            break
        if not nxt:
            break
        if pages >= 100:
            capped = True
            break
        body = nxt
    if matched is not None and len(scenes) < matched:
        capped = True
    clear = [s for s in scenes if s["cloud_cover"] is not None and s["cloud_cover"] < CLOUD_COVER_THRESHOLD_PCT]
    return {
        "collection": "sentinel-2-l2a",
        "provider": "Element 84 Earth Search STAC (AWS), free open data",
        "window_start": start,
        "window_end": end,
        "scenes_in_window": len(scenes),
        "scenes_under_30pct_cloud": len(clear),
        "count_capped": capped,
        "pages_fetched": pages,
        "latest_scene": scenes[0] if scenes else None,
        "lowest_cloud_scene": min(clear, key=lambda s: s["cloud_cover"]) if clear else None,
    }


def month_windows(now):
    """Return the last SERIES_MONTHS calendar months, oldest first, ending today."""
    out = []
    for i in range(SERIES_MONTHS - 1, -1, -1):
        mm = now.month - i
        yy = now.year
        while mm <= 0:
            mm += 12
            yy -= 1
        first = date(yy, mm, 1)
        if yy == now.year and mm == now.month:
            last = now.date()
        else:
            last = date(yy, mm, calendar.monthrange(yy, mm)[1])
        out.append({"month": f"{yy:04d}-{mm:02d}", "start": first.isoformat(), "end": last.isoformat()})
    return out


def stac_series(lat, lon, start, end, months):
    """Query the same ~650 m search across the last 12 calendar months and bucket by month."""
    d = 0.006  # ~650 m half-box around the registered point
    limit = STAC_PAGE_LIMIT
    body = {
        "collections": ["sentinel-2-l2a"],
        "bbox": [lon - d, lat - d, lon + d, lat + d],
        "datetime": f"{start}T00:00:00Z/{end}T23:59:59Z",
        "limit": limit,
        "sortby": [{"field": "properties.datetime", "direction": "desc"}],
    }
    scenes = []
    seen = set()
    pages = 0
    capped = False
    matched = None
    while True:
        res = http_json(STAC, body)
        pages += 1
        feats = res.get("features", [])
        for f in feats:
            fid = f.get("id")
            if fid in seen:
                continue
            seen.add(fid)
            p = f.get("properties", {})
            scenes.append({
                "id": fid,
                "datetime": p.get("datetime"),
                "cloud_cover": p.get("eo:cloud_cover"),
            })
        if res.get("numberMatched") is not None:
            matched = int(res["numberMatched"])
        elif isinstance(res.get("context"), dict) and res["context"].get("matched") is not None:
            matched = int(res["context"]["matched"])
        nxt = next((l.get("body") for l in res.get("links", []) if l.get("rel") == "next"), None)
        more_expected = matched is not None and len(scenes) < matched
        if len(feats) == limit and not nxt and not more_expected:
            raise AmbiguousPageError(
                f"STAC 12-month query returned exactly the page limit ({limit} features) with no next link and no cap flag; "
                f"expected next link or count_capped=true, actual next_link=None count_capped=false (pages_fetched={pages})"
            )
        if matched is not None and len(scenes) >= matched:
            break
        if not feats:
            break
        if not nxt:
            break
        if pages >= 100:
            capped = True
            break
        body = nxt
    if matched is not None and len(scenes) < matched:
        capped = True
    monthly = []
    latest_clear = None
    for w in months:
        in_month = [s for s in scenes if str(s.get("datetime") or "")[:7] == w["month"]]
        clear = [s for s in in_month if s["cloud_cover"] is not None and s["cloud_cover"] < CLOUD_COVER_THRESHOLD_PCT]
        dates = [str(s["datetime"])[:10] for s in clear if s.get("datetime")]
        latest_date = max(dates) if dates else None
        if latest_date is not None and (latest_clear is None or latest_date > latest_clear):
            latest_clear = latest_date
        monthly.append({
            "month": w["month"],
            "scenes": len(in_month),
            "clear_scenes": len(clear),
            "latest_clear_date": latest_date,
        })
    return {
        "monthly_window_start": months[0]["month"],
        "monthly_window_end": months[-1]["month"],
        "monthly_scenes_in_window": len(scenes),
        "monthly_count_capped": capped,
        "monthly_pages_fetched": pages,
        "monthly": monthly,
        "latest_clear_date": latest_clear,
    }


def stac_30d(lat, lon, start, end):
    """Same ~650 m search for the last 30 days; quote STAC numberMatched beside our unique scenes."""
    d = 0.006  # ~650 m half-box around the registered point
    limit = STAC_PAGE_LIMIT
    body = {
        "collections": ["sentinel-2-l2a"],
        "bbox": [lon - d, lat - d, lon + d, lat + d],
        "datetime": f"{start}T00:00:00Z/{end}T23:59:59Z",
        "limit": limit,
        "sortby": [{"field": "properties.datetime", "direction": "desc"}],
    }
    scenes = []
    seen = set()
    pages = 0
    capped = False
    matched = None
    while True:
        res = http_json(STAC, body)
        pages += 1
        feats = res.get("features", [])
        for f in feats:
            fid = f.get("id")
            if fid in seen:
                continue
            seen.add(fid)
            p = f.get("properties", {})
            scenes.append({
                "id": fid,
                "datetime": p.get("datetime"),
                "cloud_cover": p.get("eo:cloud_cover"),
            })
        if res.get("numberMatched") is not None:
            matched = int(res["numberMatched"])
        elif isinstance(res.get("context"), dict) and res["context"].get("matched") is not None:
            matched = int(res["context"]["matched"])
        nxt = next((l.get("body") for l in res.get("links", []) if l.get("rel") == "next"), None)
        more_expected = matched is not None and len(scenes) < matched
        if len(feats) == limit and not nxt and not more_expected:
            raise AmbiguousPageError(
                f"STAC 30-day query returned exactly the page limit ({limit} features) with no next link and no cap flag; "
                f"expected next link or count_capped=true, actual next_link=None count_capped=false (pages_fetched={pages})"
            )
        if matched is not None and len(scenes) >= matched:
            break
        if not feats:
            break
        if not nxt:
            break
        if pages >= 100:
            capped = True
            break
        body = nxt
    if matched is not None and len(scenes) < matched:
        capped = True
    clear = [s for s in scenes if s["cloud_cover"] is not None and s["cloud_cover"] < CLOUD_COVER_THRESHOLD_PCT]
    our = len(scenes)
    diff_pct = round(abs(our - matched) / matched * 100.0, 1) if matched else None
    return {
        "window_start": start,
        "window_end": end,
        "service_reported_scenes": matched,
        "our_scenes_in_window": our,
        "our_clear_scenes": len(clear),
        "count_capped": capped,
        "pages_fetched": pages,
        "difference_pct": diff_pct,
        "disagrees_over_20pct": bool(diff_pct is not None and diff_pct > 20.0),
    }


def build_denominator(checks_assets, start, end):
    """Compare the STAC service numberMatched total with our paginated total for the last 30 days."""
    by_asset = {}
    service_total = 0
    our_total = 0
    missing_service = []
    over_20 = []
    for aid in sorted(checks_assets):
        ch = checks_assets[aid]
        w = ((ch.get("stac") or {}).get("window_30d")) if ch.get("status") == "checked" else None
        if not isinstance(w, dict):
            continue
        by_asset[aid] = w
        sr = w.get("service_reported_scenes")
        if isinstance(sr, int):
            service_total += sr
        else:
            missing_service.append(aid)
        if isinstance(w.get("our_scenes_in_window"), int):
            our_total += w["our_scenes_in_window"]
        if w.get("disagrees_over_20pct"):
            over_20.append(aid)
    diff_pct = round(abs(our_total - service_total) / service_total * 100.0, 1) if service_total else None
    disagrees = bool((diff_pct is not None and diff_pct > 20.0) or over_20 or missing_service)
    if disagrees:
        note = (
            f"Over 20 percent disagreement: the STAC service reports {service_total} Sentinel-2 scenes for the last 30 days "
            f"across {len(by_asset)} checked assets; our paginated deduplicated search collected {our_total} "
            f"({diff_pct if diff_pct is not None else 'unknown'}% difference)"
            + (f"; assets over 20%: {', '.join(over_20)}" if over_20 else "")
            + ("; no service count returned for: " + ", ".join(missing_service) if missing_service else "")
            + ". The two counts are quoted side by side and neither is selected. The service numberMatched is its own "
            "feature count; ours counts unique scene ids after following next links, so a gap can come from server-side "
            "counting, duplicate features across pages or incomplete pagination."
        )
    else:
        note = (
            f"STAC service numberMatched reports {service_total} Sentinel-2 scenes for the last 30 days across "
            f"{len(by_asset)} checked assets; our paginated deduplicated search collected {our_total} "
            f"({diff_pct if diff_pct is not None else 'unknown'}% difference, within 20%). Both counts are quoted; "
            "the service count is the external denominator and ours is not substituted for it."
        )
    return {
        "window_days": DENOMINATOR_DAYS,
        "window_start": start,
        "window_end": end,
        "assets_checked": len(by_asset),
        "service_reported_total": service_total,
        "our_total": our_total,
        "difference_pct": diff_pct,
        "disagrees_over_20pct": disagrees,
        "assets_over_20pct": over_20,
        "missing_service_count_assets": missing_service,
        "note": note,
    }


def point_source_category(source):
    """Group point_source wording into the source categories used on cards and in coverage."""
    s = str(source or "")
    if re.search(r"openstreetmap\s+nominatim", s, re.I):
        return "OpenStreetMap Nominatim (ODbL)"
    if re.search(r"global\s+energy\s+monitor", s, re.I):
        return "Global Energy Monitor wiki"
    if re.search(r"\bgleif\b", s, re.I):
        return "GLEIF"
    if re.search(r"official.*(?:site|plant|domestic).*map|official.*page\s+map\s+point", s, re.I):
        return "Official site map"
    if re.search(r"public\s+map\s+place\s+data", s, re.I):
        return "Public map place data"
    return s or "Unnamed point source"


def build_coverage(assets, companies, checks_assets):
    """Build checked/unchecked cells by asset type, company country and company region."""
    comp_by_id = {c["id"]: c for c in companies}
    checked_total = sum(1 for ch in checks_assets.values() if ch.get("status") == "checked")
    failing_total = sum(1 for ch in checks_assets.values() if ch.get("status") in ("check_failed", "no_scenes"))
    cells = {"asset_type": {}, "country": {}, "region": {}}

    def add(axis, key, is_checked):
        row = cells[axis].setdefault(key, {"checked": 0, "unchecked": 0})
        row["checked" if is_checked else "unchecked"] += 1

    sources = {}
    for a in assets:
        ch = checks_assets.get(a["id"]) or {}
        ok = ch.get("status") == "checked"
        comp = comp_by_id.get(a.get("company_id")) or {}
        add("asset_type", a.get("asset_type") or "(missing)", ok)
        add("country", comp.get("country") or "(missing)", ok)
        add("region", comp.get("region") or "(missing)", ok)
        if ok:
            cat = point_source_category(ch.get("point_source"))
            sources[cat] = sources.get(cat, 0) + 1

    def rows(axis, label):
        out = []
        for key, v in cells[axis].items():
            out.append({
                label: key,
                "checked": v["checked"],
                "unchecked": v["unchecked"],
                "total": v["checked"] + v["unchecked"],
                "checked_pct": round(100.0 * v["checked"] / (v["checked"] + v["unchecked"]), 1) if (v["checked"] + v["unchecked"]) else 0.0,
            })
        return sorted(out, key=lambda r: (-r["checked"], -r["total"], r[label]))

    by_type = rows("asset_type", "asset_type")
    by_country = rows("country", "country")
    by_region = rows("region", "region")
    by_source = sorted(
        [{"source": k, "checked": v, "share_pct": round(100.0 * v / checked_total, 1) if checked_total else 0.0} for k, v in sources.items()],
        key=lambda r: (-r["checked"], r["source"]),
    )
    total_assets = len(assets)
    checked_share = round(100.0 * checked_total / total_assets, 1) if total_assets else 0.0
    dominant_source = by_source[0] if by_source else {"source": None, "checked": 0, "share_pct": 0.0}
    dominant_country = by_country[0] if by_country else {"country": None, "checked": 0, "checked_pct": 0.0}
    dominant_country_share = round(100.0 * dominant_country["checked"] / checked_total, 1) if checked_total else 0.0
    if checked_total == 0:
        label = "absent"
        reason = "No registered asset has a checked point."
    elif dominant_source["share_pct"] > 50.0 or dominant_country_share > 50.0:
        label = "low diversity"
        parts = []
        if dominant_source["share_pct"] > 50.0:
            parts.append(f"{dominant_source['checked']} of {checked_total} checked assets ({dominant_source['share_pct']}%) use one point source, {dominant_source['source']}")
        if dominant_country_share > 50.0:
            parts.append(f"{dominant_country['checked']} of {checked_total} checked assets ({dominant_country_share}%) are in one country, {dominant_country['country']}")
        reason = (
            "Low diversity: " + "; ".join(parts) + f", above half; only {checked_total} of {total_assets} registered assets "
            f"({checked_share}%) are checked at all and {total_assets - checked_total} are ungeocoded."
        )
    elif checked_total < total_assets / 2:
        label = "thin"
        reason = f"Thin: only {checked_total} of {total_assets} registered assets ({checked_share}%) are checked; no single source or country exceeds half of the checked set."
    elif failing_total:
        label = "covered but failing"
        reason = f"Covered but failing: {checked_total} of {total_assets} assets are checked, but {failing_total} checks failed or returned no scenes."
    else:
        label = "covered"
        reason = f"Covered: {checked_total} of {total_assets} registered assets are checked; no single source or country exceeds half of the checked set."
    return {
        "total": total_assets,
        "checked": checked_total,
        "unchecked": total_assets - checked_total,
        "checked_share_pct": checked_share,
        "failing_checks": failing_total,
        "by_asset_type": by_type,
        "by_country": by_country,
        "by_region": by_region,
        "by_point_source": by_source,
        "classification": {
            "label": label,
            "reason": reason,
            "dominant_source": dominant_source,
            "dominant_country": {
                "country": dominant_country.get("country"),
                "checked": dominant_country.get("checked", 0),
                "share_pct": dominant_country_share,
            },
        },
    }


def main():
    assets = json.loads(GEO_IN.read_text(encoding="utf-8"))
    companies = json.loads(COMPANIES_IN.read_text(encoding="utf-8"))["companies"]
    now = datetime.now(timezone.utc)
    end = now.strftime("%Y-%m-%d")
    start = (now - timedelta(days=WINDOW_DAYS)).strftime("%Y-%m-%d")
    denom_start = (now - timedelta(days=DENOMINATOR_DAYS)).strftime("%Y-%m-%d")
    months = month_windows(now)
    series_start = months[0]["start"]
    existing = None
    if OUT.is_file():
        try:
            existing = json.loads(OUT.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            existing = None
    out = {
        "as_of": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "physical_changes_claimed": 0,
        "constants": {
            "cloud_cover_threshold_pct": CLOUD_COVER_THRESHOLD_PCT,
            "nominal_revisit_days": NOMINAL_REVISIT_DAYS,
        },
        "method": (
            "Use recorded coordinates where present (from an official site map, public map place "
            "data, Global Energy Monitor wiki, GLEIF or a Géorisques regulator record, named per "
            "asset); otherwise geocode the published address once with OpenStreetMap Nominatim (ODbL). Then query Earth Search "
            "STAC for Sentinel-2 L2A scenes within ~650 m of the point over the last %d days; "
            "follow STAC next links so counts are complete. Query the same search for each calendar "
            "month of the last %d months to record monthly scene counts, clear-scene counts and the "
            "latest clear scene date. For the last %d days, quote the STAC service numberMatched "
            "count beside our unique-scene count for the same search; state and explain any gap over "
            "20 percent without picking one. Records availability only. No change detection was run "
            "and no physical change is claimed." % (WINDOW_DAYS, SERIES_MONTHS, DENOMINATOR_DAYS)
        ),
        "assets": {},
    }
    fatal_ambiguous = []
    for a in assets["assets"]:
        aid = a["id"]
        rec = {"status": None}
        lat, lon = a.get("lat"), a.get("lon")
        point_source = a.get("coord_source") if lat is not None and lon is not None else None
        old_ch = ((existing or {}).get("assets") or {}).get(aid) if isinstance(existing, dict) else None
        old_note = old_ch.get("note") if isinstance(old_ch, dict) and old_ch.get("note") else None
        if lat is None or lon is None:
            cached_g = (old_ch or {}).get("geocoded") if isinstance(old_ch, dict) else None
            if a.get("geocode_query"):
                if isinstance(cached_g, dict) and cached_g.get("lat") is not None and cached_g.get("lon") is not None:
                    g = dict(cached_g)
                else:
                    try:
                        g = geocode(a["geocode_query"])
                    except Exception as e:  # noqa: BLE001
                        g = None
                        rec["geocode_error"] = str(e)
                    time.sleep(1.1)  # Nominatim usage policy: max 1 request/second
                if g:
                    lat, lon = g["lat"], g["lon"]
                    if "query" not in g:
                        g["query"] = a["geocode_query"]
                    rec["geocoded"] = g
                    point_source = g["source"]
                else:
                    rec["status"] = "not_geocoded"
                    rec["reason_code"] = "published_address_not_resolved"
                    rec["note"] = (
                        a.get("unchecked_note")
                        or old_note
                        or "Published address found in the cited source but OpenStreetMap Nominatim returned no match; not geocoded."
                    )
                    out["assets"][aid] = rec
                    print(f"{aid}: not geocoded (published address not resolved by Nominatim)")
                    continue
            else:
                reason = a.get("unchecked_reason") or "locality_only"
                rec["status"] = "not_geocoded"
                rec["reason_code"] = reason
                rec["note"] = (
                    a.get("unchecked_note")
                    or old_note
                    or {
                        "locality_only": "Cited source names only the site, town, district or municipality, with no published street or postal address and no coordinates.",
                        "region_only": "Cited source names only the province or region, with no site address and no coordinates.",
                        "linear_or_multi_site": "Asset covers a pipeline or several mines with no single published point; not geocoded.",
                        "published_address_not_resolved": "Published address found in the cited source but OpenStreetMap Nominatim returned no match; not geocoded.",
                    }.get(reason, "No published address or coordinates in the cited source; not geocoded.")
                )
                out["assets"][aid] = rec
                print(f"{aid}: not geocoded ({reason})")
                continue
        if lat is None or lon is None:
            rec["status"] = "not_geocoded"
            rec["reason_code"] = "published_address_not_resolved"
            rec["note"] = (
                a.get("unchecked_note")
                or old_note
                or "Published address found in the cited source but OpenStreetMap Nominatim returned no match; not geocoded."
            )
            out["assets"][aid] = rec
            print(f"{aid}: geocode failed (registered only)")
            continue
        rec["lat"], rec["lon"] = lat, lon
        rec["point_source"] = point_source or "Recorded coordinates from the asset source"
        try:
            rec["stac"] = stac_check(lat, lon, start, end)
            rec["stac"].update(stac_series(lat, lon, series_start, end, months))
            rec["stac"]["window_30d"] = stac_30d(lat, lon, denom_start, end)
            rec["status"] = "checked" if rec["stac"]["scenes_in_window"] else "no_scenes"
        except AmbiguousPageError as e:
            rec["status"] = "check_failed"
            rec["error"] = str(e)
            fatal_ambiguous.append(f"{aid}: {e}")
        except Exception as e:  # noqa: BLE001
            rec["status"] = "check_failed"
            rec["error"] = str(e)
        out["assets"][aid] = rec
        s = rec.get("stac") or {}
        w30 = s.get("window_30d") or {}
        print(f"{aid}: {rec['status']} scenes={s.get('scenes_in_window')} clear={s.get('scenes_under_30pct_cloud')} monthly={s.get('monthly_scenes_in_window')} latest_clear={s.get('latest_clear_date')} 30d_service={w30.get('service_reported_scenes')} 30d_ours={w30.get('our_scenes_in_window')} capped={s.get('count_capped')} pages={s.get('pages_fetched')}")
        time.sleep(0.3)
    out["coverage"] = build_coverage(assets["assets"], companies, out["assets"])
    out["denominator_30d"] = build_denominator(out["assets"], denom_start, end)
    if fatal_ambiguous:
        for msg in fatal_ambiguous:
            print(f"FAIL: ambiguous STAC page (expected next link or count_capped=true): {msg}")
        print(f"fetch_physical_checks.py: FAIL ({len(fatal_ambiguous)} ambiguous full STAC page(s); output not written; existing file unchanged)")
        return 1
    if isinstance(existing, dict) and {k: v for k, v in existing.items() if k != "as_of"} == {k: v for k, v in out.items() if k != "as_of"}:
        out["as_of"] = existing.get("as_of", out["as_of"])
        print(f"Unchanged {OUT} (kept as_of {out['as_of']}; no-op refresh keeps data/provenance.json stable)")
    else:
        tmp = OUT.with_name(OUT.name + ".tmp")
        tmp.write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
        os.replace(tmp, OUT)
        print(f"Wrote {OUT} (as_of {out['as_of']})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
