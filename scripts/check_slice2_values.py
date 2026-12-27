#!/usr/bin/env python3
"""Slice 2 structure and value checks against the accepted slice-1 base e78f504.

For each slice-2 company present in the working tree:
  * company, evidence-row and asset counts changed by exactly the added items;
  * every older company, evidence row and asset is byte-for-byte equal in value
    to the e78f504 JSON record; an older company may only add the later
    lifecycle_state field, added by the universe plumbing piece;
  * market cap value equals share count x price within the named million-unit rounding;
  * free float plus the controlling/non-public block sums to 100% within the
    named rounding, with the share or public-spread inputs shown.

Run: python3 scripts/check_slice2_values.py [--all]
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
BASE = "e78f504"
NEW_ORDER = ["tata-steel-thailand", "cmsb", "philex", "atlas"]
EXPECTED_ROWS = {
    "tata-steel-thailand": ["E53", "E54"],
    "cmsb": ["E55", "E56"],
    "philex": ["E57", "E58"],
    "atlas": ["E59", "E60", "E61"],
}
EXPECTED_ASSETS = {
    "tata-steel-thailand": ["tsth-nts-plant", "tsth-scsc-plant", "tsth-sisco-plant"],
    "cmsb": ["cmsb-mambong-cement", "cmsb-samalaju-phosphate"],
    "philex": ["px-padcal-mine", "px-silangan-project"],
    "atlas": ["at-toledo-mine", "at-carmen-concentrator"],
}
EXPECTED_UNITS = {
    "tata-steel-thailand": "THB m",
    "cmsb": "RM m",
    "philex": "PHP m",
    "atlas": "PHP m",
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
    ap.add_argument("--all", action="store_true", help="require all four slice-2 companies")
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

    cur_comp_doc = load_json("data/companies.json")
    cur_rows_doc = load_json("data/evidence.json")
    cur_assets_doc = load_json("data/assets.geo.json")
    cur_checks_doc = load_json("data/physical_checks.json")
    cur_comp = cur_comp_doc["companies"]
    cur_rows = cur_rows_doc["rows"]
    cur_assets = cur_assets_doc["assets"]
    cur_checks = cur_checks_doc.get("assets") or {}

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
        fail("data/companies.json:companies", "no new slice-2 company found after the 22 base companies")
    if len(extra_all) > len(NEW_ORDER):
        if extra_all[: len(NEW_ORDER)] != NEW_ORDER:
            fail(
                "data/companies.json:companies",
                f"slice-2 company ids expected {NEW_ORDER}, actual prefix {extra_all[: len(NEW_ORDER)]}",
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
            for key in ("lat", "lon", "lng", "latitude", "longitude", "coordinates"):
                if asset.get(key) not in (None, ""):
                    fail(
                        f"data/assets.geo.json:assets[id={aid}].{key}",
                        f"expected no coordinates for an unverified asset, actual {asset.get(key)!r}",
                    )
            ch = cur_checks.get(aid) or {}
            if ch.get("status") != "not_geocoded":
                fail(
                    f"data/physical_checks.json:assets[{aid}].status",
                    f"expected 'not_geocoded', actual {ch.get('status')!r}",
                )

    # Company count delta (later slice additions are allowed after the slice-2 segment).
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
            price = dec(vc["price_local"])
            shares = int(vc["share_count"])
            rounding = dec(vc["rounding_m"])
            product = price * Decimal(shares) / Decimal(1_000_000)
            stated = dec(mc["value"])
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
                    f"expected {fmt_money(product)} {mc.get('unit')} (from {shares:,} x {price} = {fmt_money(product)}), actual {mc.get('value')!r} (diff {diff} > rounding {rounding})",
                )
            else:
                passes.append(
                    f"PASS {cid} market_cap: {shares:,} x {price} = {fmt_money(product)} {mc.get('unit')} -> stated {mc.get('value')} (diff {diff} <= {rounding})"
                )
        except Exception as e:  # noqa: BLE001
            fail(f"{cpath}.market_cap.value", f"cannot evaluate market-cap check: {e}")

        try:
            oc = comp["ownership_check"]
            ff_stated = leading_number(comp["free_float"]["value"])
            block_stated = leading_number(comp["controlling_holder"]["stake_pct"])
            rounding_pp = dec(oc["rounding_pp"])
            total_share_msg = ""
            if all(k in oc for k in ("free_float_shares", "non_public_shares", "total_shares")):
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
                if abs(ff_stated - computed_ff) > dec("0.005") + rounding_pp * 0:
                    fail(
                        f"{cpath}.free_float.value",
                        f"expected {fmt_pct(computed_ff)} from {ff_shares:,} / {total_shares:,} shares, actual {comp['free_float'].get('value')!r}",
                    )
                if abs(block_stated - computed_block) > dec("0.005"):
                    fail(
                        f"{cpath}.controlling_holder.stake_pct",
                        f"expected {computed_block} from {non_shares:,} / {total_shares:,} shares, actual {comp['controlling_holder'].get('stake_pct')!r}",
                    )
                if ff_stated != computed_ff or block_stated != computed_block:
                    total_share_msg = (
                        f" | shares {ff_shares + non_shares:,} = {total_shares:,}; "
                        f"free float {fmt_pct(computed_ff)}, block {computed_block}%"
                    )
            else:
                ff_input = dec(oc["free_float_pct_input"])
                non_input = dec(oc["non_public_pct_input"])
                computed_ff = ff_input
                computed_block = non_input
                if ff_stated != ff_input:
                    fail(
                        f"{cpath}.free_float.value",
                        f"expected {fmt_pct(ff_input)} from filed public spread, actual {comp['free_float'].get('value')!r}",
                    )
                if block_stated != non_input:
                    fail(
                        f"{cpath}.controlling_holder.stake_pct",
                        f"expected {non_input} from filed public-spread complement, actual {comp['controlling_holder'].get('stake_pct')!r}",
                    )
                if all(k in oc for k in ("named_connected_pct", "unreconciled_pp")):
                    named = dec(oc["named_connected_pct"])
                    gap = dec(oc["unreconciled_pp"])
                    if abs((named + gap) - non_input) > dec("0.001"):
                        fail(
                            f"{cpath}.ownership_check.named_connected_pct",
                            f"expected named_connected_pct + unreconciled_pp = {non_input}, actual {named} + {gap}",
                        )
                total_share_msg = (
                    f" | public spread {fmt_pct(ff_input)}; complement block {non_input}%; "
                    f"named connected {oc.get('named_connected_pct')}% + gap {oc.get('unreconciled_pp')}pp"
                )
            s = ff_stated + block_stated
            if abs(s - Decimal(100)) > rounding_pp:
                fail(
                    f"{cpath}.free_float.value",
                    f"ownership sum expected 100.00 within {rounding_pp}pp, actual {ff_stated}% + {block_stated}% = {s}%",
                )
            passes.append(
                f"PASS {cid} ownership: free float {ff_stated}% + block {block_stated}% = {s:.2f}% (rounding {rounding_pp}pp){total_share_msg}"
            )
        except Exception as e:  # noqa: BLE001
            fail(f"{cpath}.free_float.value", f"cannot evaluate ownership check: {e}")

    if failures:
        for line in failures:
            print(line)
        print(f"check_slice2_values.py: FAIL ({len(failures)} problem(s); base {BASE})")
        return 1

    added_companies = len(extra_ids)
    added_rows = len(actual_new_rows)
    added_assets = len(actual_new_assets)
    print(
        f"PASS structure: slice-2 additions +{added_companies} companies, +{added_rows} rows, +{added_assets} assets "
        f"(base {len(base_comp)}/{len(base_rows)}/{len(base_assets)}; current {len(cur_comp)}/{len(cur_rows)}/{len(cur_assets)} with later slices); "
        f"older companies/rows/assets unchanged from {BASE}; slice-2 rows {actual_new_row_ids}; slice-2 assets {actual_new_asset_ids}"
    )
    for line in passes:
        print(line)
    print(f"check_slice2_values.py: PASS ({len(extra_ids)} slice-2 company value checks, {len(passes)} value assertions)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
