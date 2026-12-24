#!/usr/bin/env python3
"""Physical Reality check: free data only.

For each registered asset in data/assets.geo.json:
  1. Geocode the published address with OpenStreetMap Nominatim (free, ODbL) if coordinates are missing.
  2. Query the free Earth Search STAC API (Element 84, AWS) for Sentinel-2 L2A scenes over the last N days.
  3. Record what the archive actually returns (scene count, latest scene, lowest cloud cover).
     This is an AVAILABILITY check, not change detection. It never claims a physical change.

Output: data/physical_checks.json (as-of timestamp written into the file).
"""
import json
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GEO_IN = ROOT / "data" / "assets.geo.json"
OUT = ROOT / "data" / "physical_checks.json"
STAC = "https://earth-search.aws.element84.com/v1/search"
NOMINATIM = "https://nominatim.openstreetmap.org/search"
UA = "lizard-evidence-ledger-research-demo/1.0 (public research demo)"
WINDOW_DAYS = 90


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
    body = {
        "collections": ["sentinel-2-l2a"],
        "bbox": [lon - d, lat - d, lon + d, lat + d],
        "datetime": f"{start}T00:00:00Z/{end}T23:59:59Z",
        "limit": 100,
        "sortby": [{"field": "properties.datetime", "direction": "desc"}],
    }
    res = http_json(STAC, body)
    feats = res.get("features", [])
    scenes = []
    for f in feats:
        p = f.get("properties", {})
        scenes.append({
            "id": f.get("id"),
            "datetime": p.get("datetime"),
            "cloud_cover": p.get("eo:cloud_cover"),
            "platform": p.get("platform"),
        })
    clear = [s for s in scenes if s["cloud_cover"] is not None and s["cloud_cover"] < 30]
    return {
        "collection": "sentinel-2-l2a",
        "provider": "Element 84 Earth Search STAC (AWS), free open data",
        "window_start": start,
        "window_end": end,
        "scenes_in_window": len(scenes),
        "scenes_under_30pct_cloud": len(clear),
        "latest_scene": scenes[0] if scenes else None,
        "lowest_cloud_scene": min(clear, key=lambda s: s["cloud_cover"]) if clear else None,
    }


def main():
    assets = json.loads(GEO_IN.read_text(encoding="utf-8"))
    now = datetime.now(timezone.utc)
    end = now.strftime("%Y-%m-%d")
    start = (now - timedelta(days=WINDOW_DAYS)).strftime("%Y-%m-%d")
    out = {
        "as_of": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "method": (
            "Geocode the published address (Nominatim) where coordinates are not already "
            "verified, then query Earth Search STAC for Sentinel-2 L2A scenes within ~650 m "
            "of the point over the last %d days. Records availability only. No change "
            "detection was run and no physical change is claimed." % WINDOW_DAYS
        ),
        "assets": {},
    }
    for a in assets["assets"]:
        aid = a["id"]
        rec = {"status": None}
        lat, lon = a.get("lat"), a.get("lon")
        if lat is None or lon is None:
            if a.get("geocode_query"):
                try:
                    g = geocode(a["geocode_query"])
                except Exception as e:  # noqa: BLE001
                    g = None
                    rec["geocode_error"] = str(e)
                time.sleep(1.1)  # Nominatim usage policy: max 1 request/second
                if g:
                    lat, lon = g["lat"], g["lon"]
                    rec["geocoded"] = g
            else:
                rec["status"] = "not_geocoded"
                rec["note"] = "Asset registered, no free image check yet: no verified address or coordinates."
                out["assets"][aid] = rec
                print(f"{aid}: not geocoded (registered only)")
                continue
        if lat is None or lon is None:
            rec["status"] = "not_geocoded"
            rec["note"] = "Asset registered, no free image check yet: address could not be geocoded."
            out["assets"][aid] = rec
            print(f"{aid}: geocode failed (registered only)")
            continue
        rec["lat"], rec["lon"] = lat, lon
        try:
            rec["stac"] = stac_check(lat, lon, start, end)
            rec["status"] = "checked" if rec["stac"]["scenes_in_window"] else "no_scenes"
        except Exception as e:  # noqa: BLE001
            rec["status"] = "check_failed"
            rec["error"] = str(e)
        out["assets"][aid] = rec
        s = rec.get("stac") or {}
        print(f"{aid}: {rec['status']} scenes={s.get('scenes_in_window')} clear={s.get('scenes_under_30pct_cloud')} latest={(s.get('latest_scene') or {}).get('datetime')}")
        time.sleep(0.3)
    OUT.write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Wrote {OUT} (as_of {out['as_of']})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
