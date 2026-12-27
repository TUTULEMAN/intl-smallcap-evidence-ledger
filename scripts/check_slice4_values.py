#!/usr/bin/env python3
"""Slice 4 structure and value checks against the accepted slice-3 base 5aea662.

For each slice-4 company present in the working tree:
  * company, evidence-row and asset counts changed by exactly the added items;
  * every older company, evidence row and asset is equal in value to the
    5aea662 JSON record;
  * market cap value equals share count x price within the named million-unit
    rounding, for one class or summed class legs;
  * free float plus the non-public block sums to 100% within the named
    rounding, from share counts; when a controlling holder exists its stake is
    checked against its shares and may be smaller than the non-public block.

Run: python3 scripts/check_slice4_values.py [--all]
Exit 0 = every check passes. Exit 1 = at least one failure with its exact data path.
"""
import argparse
import json
import re
import subprocess
import sys
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BASE = "5aea662"
NEW_ORDER = ["afrimat", "kardemir", "cognor", "elhalcor"]
EXPECTED_ROWS = {
    "afrimat": ["E71", "E72", "E73"],
    "kardemir": ["E74", "E75", "E76"],
    "cognor": ["E77", "E78", "E79"],
    "elhalcor": ["E80", "E81", "E82"],
}
EXPECTED_ASSETS = {
    "afrimat": ["afrimat-demaneng-mine", "afrimat-jenkins-mine", "afrimat-nkomati-anthracite-mine", "afrimat-glenover-project", "afrimat-integrated-cement-plant"],
    "kardemir": ["kardemir-karabuk-steelworks", "kardemir-karabuk-coke-plant", "kardemir-karabuk-rail-profile-mill", "kardemir-karabuk-railway-wheel-plant"],
    "cognor": ["cognor-stalowa-wola-steelworks", "cognor-gliwice-steelworks", "cognor-krakow-rolling-mill", "cognor-siemianowice-rolling-mill", "cognor-katowice-om-szopienice-nonferrous-plant", "cognor-wroclaw-zlomrex-scrap-yard", "cognor-jap-bystrice-graphite-plant", "cognor-jap-trinec-graphite-plant"],
    "elhalcor": ["elvalhalcor-elval-oinofyta-rolling", "elvalhalcor-symetal-oinofyta-foil", "elvalhalcor-symetal-mandra-converting", "elvalhalcor-elval-colour-agios-thomas", "elvalhalcor-anoxal-agios-thomas", "elvalhalcor-viomal-nea-artaki", "elvalhalcor-vepal-thiva", "elvalhalcor-halcor-oinofyta-casting", "elvalhalcor-halcor-oinofyta-tubes", "elvalhalcor-halcor-oinofyta-extrusion", "elvalhalcor-sofia-med-sofia", "elvalhalcor-epirus-metalworks-pogoni", "elvalhalcor-halcor-ntt-oinofyta", "elvalhalcor-hc-isitma-gebze", "elvalhalcor-nedzink-budel-dorplein"],
}
EXPECTED_GEOCODED = {
    "cognor-jap-bystrice-graphite-plant",
    "cognor-jap-trinec-graphite-plant",
}
EXPECTED_UNITS = {
    "afrimat": "ZAR m",
    "kardemir": "TRY m",
    "cognor": "PLN m",
    "elhalcor": "EUR m",
}


def git_json(path):
    raw = subprocess.check_output(["git", "show", f"{BASE}:{path}"], cwd=ROOT)
    return json.loads(raw)


def load_json(path):
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


def dec(value):
    return Decimal(str(value).replace(",", "").strip())


def pct2(numerator, denominator):
    return (Decimal(numerator) / Decimal(denominator) * Decimal(100)).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )


def leading_number(text):
    m = re.match(r"\s*(-?\d+(?:\.\d+)?)", str(text or ""))
    if not m:
        raise ValueError(f"no leading number in {text!r}")
    return Decimal(m.group(1))


def fmt_pct(value):
    return f"{value:.2f}%"


def fmt_money(value):
    return f"{value:,.2f}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--all", action="store_true", help="require all four slice-4 companies")
    args = ap.parse_args()

    failures = []
    passes = []

    def fail(path, message):
        failures.append(f"FAIL: {path}: {message}")

    try:
        base_comp = git_json("data/companies.json")["companies"]
        base_rows = git_json("data/evidence.json")["rows"]
        base_assets = git_json("data/assets.geo.json")["assets"]
        base_checks = git_json("data/physical_checks.json")["assets"]
    except Exception as e:  # noqa: BLE001
        print(f"FAIL: git base {BASE}: {e}")
        return 1

    cur_comp = load_json("data/companies.json")["companies"]
    cur_rows = load_json("data/evidence.json")["rows"]
    cur_assets = load_json("data/assets.geo.json")["assets"]
    cur_checks = load_json("data/physical_checks.json").get("assets") or {}

    # Older companies unchanged.
    if len(cur_comp) < len(base_comp):
        fail("data/companies.json:companies", f"expected at least {len(base_comp)} older companies, actual {len(cur_comp)}")
    for i, old in enumerate(base_comp):
        if i >= len(cur_comp):
            break
        cur_plain = (
            {k: v for k, v in cur_comp[i].items() if k != "lifecycle_state"}
            if isinstance(cur_comp[i], dict)
            else cur_comp[i]
        )
        if cur_plain != old:
            cur_id = cur_comp[i].get("id") if isinstance(cur_comp[i], dict) else None
            fail(
                f"data/companies.json:companies[{i}]",
                f"older company id {old.get('id')!r} expected unchanged from {BASE} except the added lifecycle_state field, actual changed (id={cur_id!r})",
            )

    extra_all = [c.get("id") for c in cur_comp[len(base_comp):]]
    if not extra_all:
        fail("data/companies.json:companies", "no new slice-4 company found after the 30 base companies")
    if len(extra_all) > len(NEW_ORDER):
        if extra_all[: len(NEW_ORDER)] != NEW_ORDER:
            fail(
                "data/companies.json:companies",
                f"slice-4 company ids expected {NEW_ORDER}, actual prefix {extra_all[: len(NEW_ORDER)]}",
            )
        extra_ids = NEW_ORDER
    else:
        extra_ids = extra_all
        if extra_ids != NEW_ORDER[: len(extra_ids)]:
            fail(
                "data/companies.json:companies",
                f"new company ids expected prefix of {NEW_ORDER}, actual {extra_ids}",
            )
    if args.all and extra_ids != NEW_ORDER:
        fail("data/companies.json:companies", f"--all expected {NEW_ORDER}, actual {extra_ids}")

    # Older evidence rows unchanged and new rows exact.
    if len(cur_rows) < len(base_rows):
        fail("data/evidence.json:rows", f"expected at least {len(base_rows)} older rows, actual {len(cur_rows)}")
    for i, old in enumerate(base_rows):
        if i >= len(cur_rows):
            break
        if cur_rows[i] != old:
            fail(
                f"data/evidence.json:rows[{i}]",
                f"older evidence row id {old.get('id')!r} expected unchanged from {BASE}, actual changed (id={cur_rows[i].get('id') if isinstance(cur_rows[i], dict) else None!r})",
            )
    expected_new_row_ids = []
    for cid in extra_ids:
        expected_new_row_ids.extend(EXPECTED_ROWS.get(cid, []))
    all_new_rows = cur_rows[len(base_rows):]
    actual_new_rows = all_new_rows[: len(expected_new_row_ids)]
    actual_new_row_ids = [r.get("id") for r in actual_new_rows]
    if actual_new_row_ids != expected_new_row_ids:
        fail(
            "data/evidence.json:rows",
            f"new row ids expected {expected_new_row_ids}, actual {actual_new_row_ids}",
        )
    for cid in extra_ids:
        want = EXPECTED_ROWS.get(cid, [])
        got = [r.get("id") for r in actual_new_rows if r.get("company_id") == cid]
        if got != want:
            fail(
                f"data/evidence.json:rows[company_id={cid}]",
                f"expected row ids {want}, actual {got}",
            )
    if len(all_new_rows) < len(expected_new_row_ids):
        fail(
            "data/evidence.json:rows.length",
            f"expected at least +{len(expected_new_row_ids)} rows over {BASE}, actual +{len(all_new_rows)}",
        )

    # Older assets unchanged and new assets exact.
    if len(cur_assets) < len(base_assets):
        fail("data/assets.geo.json:assets", f"expected at least {len(base_assets)} older assets, actual {len(cur_assets)}")
    for i, old in enumerate(base_assets):
        if i >= len(cur_assets):
            break
        physical_keys = {"asset_type", "unchecked_reason", "unchecked_note", "geocode_query", "source_note", "coord_source", "coord_source_url", "lat", "lon"}
        cur_core = {k: v for k, v in cur_assets[i].items() if k not in physical_keys} if isinstance(cur_assets[i], dict) else cur_assets[i]
        old_core = {k: v for k, v in old.items() if k not in physical_keys}
        if cur_core != old_core:
            fail(
                f"data/assets.geo.json:assets[{i}]",
                f"older asset id {old.get('id')!r} expected unchanged from {BASE} except Physical Reality fields, actual changed (id={cur_assets[i].get('id') if isinstance(cur_assets[i], dict) else None!r})",
            )
    expected_asset_ids = []
    for cid in extra_ids:
        expected_asset_ids.extend(EXPECTED_ASSETS.get(cid, []))
    all_new_assets = cur_assets[len(base_assets):]
    actual_new_assets = all_new_assets[: len(expected_asset_ids)]
    actual_new_asset_ids = [a.get("id") for a in actual_new_assets]
    if actual_new_asset_ids != expected_asset_ids:
        fail(
            "data/assets.geo.json:assets",
            f"new asset ids expected {expected_asset_ids}, actual {actual_new_asset_ids}",
        )
    if len(all_new_assets) < len(expected_asset_ids):
        fail(
            "data/assets.geo.json:assets.length",
            f"expected at least +{len(expected_asset_ids)} assets over {BASE}, actual +{len(all_new_assets)}",
        )
    assets_by_id = {a.get("id"): a for a in cur_assets}
    for cid in extra_ids:
        want = EXPECTED_ASSETS.get(cid, [])
        comp = next((c for c in cur_comp if c.get("id") == cid), None) or {}
        if comp.get("assets") != want:
            fail(
                f'data/companies.json:companies[id="{cid}"].assets',
                f"expected {want}, actual {comp.get('assets')}",
            )
        for aid in want:
            asset = assets_by_id.get(aid)
            if asset is None:
                fail(f"data/assets.geo.json:assets[id={aid}]", "missing new asset")
                continue
            ch = cur_checks.get(aid) or {}
            if aid in EXPECTED_GEOCODED:
                lat, lon = asset.get("lat"), asset.get("lon")
                if not isinstance(lat, (int, float)) or isinstance(lat, bool) or not isinstance(lon, (int, float)) or isinstance(lon, bool):
                    fail(
                        f"data/assets.geo.json:assets[id={aid}]",
                        f"expected recorded coordinates for a source-verified asset, actual lat={lat!r} lon={lon!r}",
                    )
                if ch.get("status") != "checked":
                    fail(
                        f"data/physical_checks.json:assets[{aid}].status",
                        f"expected 'checked' for a geocoded asset, actual {ch.get('status')!r}",
                    )
                if ch.get("lat") != lat or ch.get("lon") != lon:
                    fail(
                        f"data/physical_checks.json:assets[{aid}]",
                        f"expected physical-check point ({lat!r}, {lon!r}), actual ({ch.get('lat')!r}, {ch.get('lon')!r})",
                    )
                if not ch.get("point_source") or not (ch.get("stac") or {}).get("latest_scene"):
                    fail(
                        f"data/physical_checks.json:assets[{aid}]",
                        "expected point_source and a complete STAC availability result for a geocoded asset",
                    )
                continue
            if ch.get("status") == "checked":
                lat, lon = asset.get("lat"), asset.get("lon")
                plat, plon = ch.get("lat"), ch.get("lon")
                if not (isinstance(plat, (int, float)) and not isinstance(plat, bool) and isinstance(plon, (int, float)) and not isinstance(plon, bool)):
                    fail(
                        f"data/physical_checks.json:assets[{aid}]",
                        f"expected numeric physical-check point for a checked asset, actual lat={plat!r} lon={plon!r}",
                    )
                if (lat not in (None, "") and lat != plat) or (lon not in (None, "") and lon != plon):
                    fail(
                        f"data/physical_checks.json:assets[{aid}]",
                        f"expected physical-check point ({lat!r}, {lon!r}), actual ({plat!r}, {plon!r})",
                    )
                if not asset.get("coord_source") and not asset.get("geocode_query"):
                    fail(
                        f"data/assets.geo.json:assets[id={aid}]",
                        "expected coord_source or geocode_query for a checked asset",
                    )
                if not ch.get("point_source") or not (ch.get("stac") or {}).get("latest_scene"):
                    fail(
                        f"data/physical_checks.json:assets[{aid}]",
                        "expected point_source and a complete STAC availability result for a checked asset",
                    )
                continue
            for key in ("lat", "lon", "lng", "latitude", "longitude", "coordinates"):
                if asset.get(key) not in (None, ""):
                    fail(
                        f"data/assets.geo.json:assets[id={aid}].{key}",
                        f"expected no coordinates for an unverified asset, actual {asset.get(key)!r}",
                    )
            if ch.get("status") != "not_geocoded":
                fail(
                    f"data/physical_checks.json:assets[{aid}].status",
                    f"expected 'not_geocoded', actual {ch.get('status')!r}",
                )

    # Company count delta (later slice additions are allowed after the slice-4 segment).
    if len(cur_comp) - len(base_comp) < len(extra_ids):
        fail(
            "data/companies.json:companies.length",
            f"expected at least +{len(extra_ids)} companies over {BASE}, actual +{len(cur_comp) - len(base_comp)}",
        )

    comp_by_id = {c.get("id"): c for c in cur_comp}

    for cid in extra_ids:
        comp = comp_by_id.get(cid)
        if comp is None:
            fail(f'data/companies.json:companies[id="{cid}"]', "missing company")
            continue
        cpath = f'data/companies.json:companies[id="{cid}"]'
        try:
            mc = comp["market_cap"]
            vc = mc["value_check"]
            rounding = dec(vc["rounding_m"])
            stated = dec(mc["value"])
            if "legs" in vc:
                legs = vc["legs"]
                if not isinstance(legs, list) or len(legs) < 2:
                    raise ValueError("legs must be a list with at least two share classes")
                product = Decimal(0)
                shares_total = 0
                leg_bits = []
                for leg in legs:
                    price = dec(leg["price_local"])
                    shares = int(leg["share_count"])
                    shares_total += shares
                    product += price * Decimal(shares) / Decimal(1_000_000)
                    leg_bits.append(f"{leg.get('class', 'leg')}: {shares:,} x {price} = {fmt_money(price * Decimal(shares) / Decimal(1_000_000))}")
                shares = shares_total
                calc_msg = "; ".join(leg_bits) + f" -> sum {fmt_money(product)}"
            else:
                price = dec(vc["price_local"])
                shares = int(vc["share_count"])
                product = price * Decimal(shares) / Decimal(1_000_000)
                calc_msg = f"{shares:,} x {price} = {fmt_money(product)}"
            diff = abs(stated - product)
            if mc.get("unit") != EXPECTED_UNITS[cid]:
                fail(
                    f"{cpath}.market_cap.unit",
                    f"expected {EXPECTED_UNITS[cid]!r}, actual {mc.get('unit')!r}",
                )
            if mc.get("as_of") != vc.get("price_as_of"):
                fail(
                    f"{cpath}.market_cap.as_of",
                    f"expected price date {vc.get('price_as_of')!r}, actual {mc.get('as_of')!r}",
                )
            if shares != int(comp["share_count"]["value"]):
                fail(
                    f"{cpath}.market_cap.value_check.share_count",
                    f"expected company share_count {comp['share_count']['value']}, actual {shares}",
                )
            if diff > rounding:
                fail(
                    f"{cpath}.market_cap.value",
                    f"expected {fmt_money(product)} {mc.get('unit')} (from {calc_msg}), actual {mc.get('value')!r} (diff {diff} > rounding {rounding})",
                )
            else:
                passes.append(
                    f"PASS {cid} market_cap: {calc_msg} = {fmt_money(product)} {mc.get('unit')} -> stated {mc.get('value')} (diff {diff} <= {rounding})"
                )
        except Exception as e:  # noqa: BLE001
            fail(f"{cpath}.market_cap.value", f"cannot evaluate market-cap check: {e}")

        try:
            oc = comp["ownership_check"]
            ff_stated = leading_number(comp["free_float"]["value"])
            rounding_pp = dec(oc["rounding_pp"])
            ff_shares = int(oc["free_float_shares"])
            non_shares = int(oc["non_public_shares"])
            total_shares = int(oc["total_shares"])
            if ff_shares + non_shares != total_shares:
                fail(
                    f"{cpath}.ownership_check.total_shares",
                    f"expected free_float_shares + non_public_shares = total_shares, actual {ff_shares} + {non_shares} != {total_shares}",
                )
            computed_ff = pct2(ff_shares, total_shares)
            computed_block = pct2(non_shares, total_shares)
            if abs(ff_stated - computed_ff) > dec("0.005"):
                fail(
                    f"{cpath}.free_float.value",
                    f"expected {fmt_pct(computed_ff)} from {ff_shares:,} / {total_shares:,} shares, actual {comp['free_float'].get('value')!r}",
                )
            if "non_public_pct" not in oc:
                fail(f"{cpath}.ownership_check.non_public_pct", "missing non_public_pct")
            else:
                non_stated = dec(oc["non_public_pct"])
                if abs(non_stated - computed_block) > dec("0.005"):
                    fail(
                        f"{cpath}.ownership_check.non_public_pct",
                        f"expected {computed_block} from {non_shares:,} / {total_shares:,} shares, actual {oc.get('non_public_pct')!r}",
                    )
            s = computed_ff + computed_block
            if abs(s - Decimal(100)) > rounding_pp:
                fail(
                    f"{cpath}.free_float.value",
                    f"ownership sum expected 100.00 within {rounding_pp}pp, actual {computed_ff}% + {computed_block}% = {s}%",
                )
            no_controller = bool(oc.get("no_controlling_holder"))
            controller_msg = ""
            if no_controller:
                if str(comp["controlling_holder"].get("stake_pct", "")).strip().lower().split()[0] != "none":
                    fail(
                        f"{cpath}.controlling_holder.stake_pct",
                        f"expected stake_pct to start 'None' when no_controlling_holder is true, actual {comp['controlling_holder'].get('stake_pct')!r}",
                    )
                if "controlling_holder_shares" in oc and int(oc["controlling_holder_shares"]) != 0:
                    fail(
                        f"{cpath}.ownership_check.controlling_holder_shares",
                        f"expected 0 or absent when no_controlling_holder is true, actual {oc.get('controlling_holder_shares')!r}",
                    )
                controller_msg = " | no single controlling holder; non-public block checked against share count"
            else:
                if "controlling_holder_shares" not in oc:
                    raise ValueError("controlling_holder_shares missing")
                chs = int(oc["controlling_holder_shares"])
                computed_ch = pct2(chs, total_shares)
                if chs > non_shares:
                    fail(
                        f"{cpath}.ownership_check.controlling_holder_shares",
                        f"expected controller shares <= non_public_shares, actual {chs:,} > {non_shares:,}",
                    )
                ch_stated = leading_number(comp["controlling_holder"]["stake_pct"])
                if abs(ch_stated - computed_ch) > dec("0.005"):
                    fail(
                        f"{cpath}.controlling_holder.stake_pct",
                        f"expected {computed_ch} from {chs:,} / {total_shares:,} shares, actual {comp['controlling_holder'].get('stake_pct')!r}",
                    )
                if "controlling_holder_pct" in oc and abs(dec(oc["controlling_holder_pct"]) - computed_ch) > dec("0.005"):
                    fail(
                        f"{cpath}.ownership_check.controlling_holder_pct",
                        f"expected {computed_ch}, actual {oc.get('controlling_holder_pct')!r}",
                    )
                controller_msg = (
                    f" | controller {chs:,} shares = {computed_ch}% <= non-public {non_shares:,} shares = {computed_block}%"
                )
            passes.append(
                f"PASS {cid} ownership: free float {ff_stated}% + non-public block {computed_block}% = {computed_block + ff_stated:.2f}% "
                f"(rounding {rounding_pp}pp) | shares {ff_shares + non_shares:,} = {total_shares:,}; "
                f"free float {fmt_pct(computed_ff)}, non-public {fmt_pct(computed_block)}{controller_msg}"
            )
        except Exception as e:  # noqa: BLE001
            fail(f"{cpath}.free_float.value", f"cannot evaluate ownership check: {e}")

    if failures:
        for line in failures:
            print(line)
        print(f"check_slice4_values.py: FAIL ({len(failures)} problem(s); base {BASE})")
        return 1

    added_companies = len(extra_ids)
    added_rows = len(actual_new_rows)
    added_assets = len(actual_new_assets)
    print(
        f"PASS structure: slice-4 additions +{added_companies} companies, +{added_rows} rows, +{added_assets} assets "
        f"(base {len(base_comp)}/{len(base_rows)}/{len(base_assets)}; current {len(cur_comp)}/{len(cur_rows)}/{len(cur_assets)} with later slices); "
        f"older companies/rows/assets unchanged from {BASE}; slice-4 rows {actual_new_row_ids}; slice-4 assets {actual_new_asset_ids}"
    )
    for line in passes:
        print(line)
    print(f"check_slice4_values.py: PASS ({len(extra_ids)} company value checks, {len(passes)} value assertions)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
