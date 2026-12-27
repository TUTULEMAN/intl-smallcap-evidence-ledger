#!/usr/bin/env python3
"""Browser proof for Physical Reality: monthly bars and unchecked reasons.

Loads the real page in headless Chromium at 1440x900, opens #physical, checks
every checked asset has a closed details summary with its latest clear date, a
12-month strip of paired scene/clear bars and the cited source link after a
real click, and every unchecked asset shows a non-empty reason.

The proof names the expected result in one sentence and then performs a real
mouse click on one checked asset. Anything that does not work is reported
under one of three endings:
  1. missing   - the card, strip, latest clear date or source link is absent;
  2. blank     - an unchecked reason or a monthly strip is empty;
  3. stuck     - the click did not open the target asset's strip or the opened
                 strip/latest date/source link is not visible in the viewport.

Run: python3 scripts/check_physical_ui.py
Exit 0 = every check passes and the click landed on the target asset.
"""
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS))
import check_live_figures as clf  # noqa: E402

TARGET_ID = "nippon-soda-takaoka"


def short(value, limit=220):
    s = str(value if value is not None else "").replace("\n", " ").replace("\r", " ").strip()
    return s if len(s) <= limit else s[:limit - 3] + "..."


def main():
    runner = SCRIPTS / "physical_ui_runner.js"
    if not runner.is_file():
        print(f"check_physical_ui.py: FAIL [ending 1: missing] runner {runner} not found")
        return 1
    pw, acorn = clf.ensure_modules()
    if not pw or not acorn:
        print("check_physical_ui.py: FAIL [ending 1: missing] Node packages playwright and acorn are not available")
        return 1
    env = clf.build_env(pw, acorn)
    assets = json.loads((ROOT / "data" / "assets.geo.json").read_text(encoding="utf-8"))["assets"]
    checks = json.loads((ROOT / "data" / "physical_checks.json").read_text(encoding="utf-8"))
    asset_by_id = {a["id"]: a for a in assets}
    check_map = checks["assets"]
    checked_ids = [a["id"] for a in assets if (check_map.get(a["id"]) or {}).get("status") == "checked"]
    unchecked_ids = [a["id"] for a in assets if (check_map.get(a["id"]) or {}).get("status") == "not_geocoded"]
    if not checked_ids or not unchecked_ids:
        print("check_physical_ui.py: FAIL [ending 1: missing] no checked or unchecked assets in data")
        return 1
    target = TARGET_ID if TARGET_ID in checked_ids else checked_ids[0]
    target_asset = asset_by_id[target]
    target_check = check_map[target]
    target_latest = target_check["stac"].get("latest_clear_date") or ""

    print(
        f"check_physical_ui.py: EXPECTED at 1440x900 on #physical: {len(checked_ids)} checked asset cards each "
        f"open a calendar-month strip of scenes versus clear scenes with the latest clear date and the cited "
        f"source link, and {len(unchecked_ids)} unchecked asset cards each show a non-empty reason; clicking "
        f"the summary of {target} opens that strip."
    )
    try:
        r = subprocess.run(
            ["node", str(runner), str(ROOT), target],
            capture_output=True, text=True, env=env, timeout=180,
        )
    except FileNotFoundError:
        print("check_physical_ui.py: FAIL [ending 1: missing] node not found on PATH")
        return 1
    except subprocess.TimeoutExpired:
        print("check_physical_ui.py: FAIL [ending 3: stuck] headless Chromium physical view check timed out after 180 seconds")
        return 1
    if r.returncode != 0 or not (r.stdout or "").strip():
        tail = ((r.stderr or "") + "\n" + (r.stdout or "")).strip().splitlines()
        msg = tail[-1] if tail else "no output"
        ending = "missing" if "not found" in msg.lower() or "undefined" in msg.lower() else "stuck"
        label = {"missing": "1: missing", "stuck": "3: stuck"}[ending]
        print(f"check_physical_ui.py: FAIL [ending {label}] runner exit {r.returncode}: {short(msg, 500)}")
        return 1
    try:
        data = json.loads(r.stdout)
    except json.JSONDecodeError as e:
        print(f"check_physical_ui.py: FAIL [ending 1: missing] cannot parse runner output: {e}")
        return 1

    snapshot = data.get("snapshot") if isinstance(data.get("snapshot"), dict) else {}
    click = data.get("click") if isinstance(data.get("click"), dict) else {}
    failures = []  # (ending, message)
    passes = []

    vp = snapshot.get("viewport") or {}
    if vp.get("width") != 1440 or vp.get("height") != 900:
        failures.append(("stuck", f"viewport expected 1440x900, actual {vp.get('width')}x{vp.get('height')}"))
    else:
        passes.append("viewport 1440x900")
    if snapshot.get("h1") != "Physical Reality":
        failures.append(("missing", f"#physical h1 expected 'Physical Reality', actual {snapshot.get('h1')!r}"))
    cards = snapshot.get("cards") if isinstance(snapshot.get("cards"), list) else []
    by_id = {c.get("id"): c for c in cards if isinstance(c, dict)}

    # Every checked card: closed details, summary latest clear date, 12 bars,
    # source link matching the cited asset source.
    for aid in checked_ids:
        a = asset_by_id[aid]
        ch = check_map[aid]
        st = ch.get("stac") or {}
        card = by_id.get(aid)
        if not card:
            failures.append(("missing", f"checked asset {aid}: card not rendered"))
            continue
        det = card.get("details")
        if not isinstance(det, dict) or not det.get("exists"):
            failures.append(("missing", f"checked asset {aid}: details.pf-months not rendered"))
            continue
        if det.get("assetAttr") != aid:
            failures.append(("missing", f"checked asset {aid}: details data-pf-asset={det.get('assetAttr')!r}"))
        expected_latest = st.get("latest_clear_date") or ""
        if expected_latest and det.get("summaryLatest") != expected_latest:
            failures.append(
                ("missing", f"checked asset {aid}: summary latest clear expected {expected_latest!r}, actual {det.get('summaryLatest')!r}")
            )
        if det.get("open") is not False:
            failures.append(("stuck", f"checked asset {aid}: details expected closed before click, actual open={det.get('open')!r}"))
        months = det.get("months") if isinstance(det.get("months"), list) else []
        expected_months = st.get("monthly") if isinstance(st.get("monthly"), list) else []
        if len(months) != 12 or len(expected_months) != 12:
            failures.append(("blank", f"checked asset {aid}: monthly strip expected 12 months, actual {len(months)} DOM rows and {len(expected_months)} data rows"))
        else:
            for i, (dom_m, data_m) in enumerate(zip(months, expected_months)):
                if dom_m.get("month") != data_m.get("month"):
                    failures.append(("missing", f"checked asset {aid} month[{i}]: expected {data_m.get('month')!r}, actual {dom_m.get('month')!r}"))
                    break
                if dom_m.get("scenes") != data_m.get("scenes") or dom_m.get("clear") != data_m.get("clear_scenes"):
                    failures.append(
                        ("missing", f"checked asset {aid} month {data_m.get('month')}: expected scenes={data_m.get('scenes')} clear={data_m.get('clear_scenes')}, actual scenes={dom_m.get('scenes')} clear={dom_m.get('clear')}")
                    )
                    break
                if not dom_m.get("totalHeight") or not dom_m.get("clearHeight"):
                    failures.append(("blank", f"checked asset {aid} month {data_m.get('month')}: bar height missing"))
                    break
                try:
                    th = float(str(dom_m.get("totalHeight")).replace("%", ""))
                    chh = float(str(dom_m.get("clearHeight")).replace("%", ""))
                except ValueError:
                    failures.append(("blank", f"checked asset {aid} month {data_m.get('month')}: bar height is not numeric"))
                    break
                if th < 0 or chh < 0 or th > 100 or chh > 100 or chh > th + 0.001:
                    failures.append(("blank", f"checked asset {aid} month {data_m.get('month')}: invalid bar heights total={th} clear={chh}"))
                    break
                if not dom_m.get("label"):
                    failures.append(("blank", f"checked asset {aid} month {data_m.get('month')}: month label missing"))
                    break
        if det.get("sourceHref") != a.get("source"):
            failures.append(("missing", f"checked asset {aid}: source link expected {a.get('source')!r}, actual {det.get('sourceHref')!r}"))
        elif "cited asset source" not in str(det.get("sourceText") or "").lower():
            failures.append(("missing", f"checked asset {aid}: source link text expected 'cited asset source', actual {det.get('sourceText')!r}"))
    if not any(e[0] in ("missing", "blank", "stuck") and "checked asset" in e[1] for e in failures):
        passes.append(f"all {len(checked_ids)} checked cards have 12 month bars and a cited source link")

    # Every unchecked card: non-empty reason, not a blank row.
    blank_reasons = []
    missing_reasons = []
    for aid in unchecked_ids:
        raw = check_map[aid].get("note") or ""
        card = by_id.get(aid)
        if not card:
            missing_reasons.append(aid)
            continue
        reason = card.get("reason") if isinstance(card.get("reason"), dict) else {}
        if not reason.get("exists") or not reason.get("visible"):
            missing_reasons.append(aid)
            continue
        text = str(reason.get("text") or "").strip()
        if not text or text.lower() in ("no verified address or coordinates",):
            blank_reasons.append(aid)
            continue
        if text != str(raw).strip():
            # Displayed note must match the stored note.
            if text != str(raw).replace("\n", " ").strip():
                missing_reasons.append(aid)
    if missing_reasons:
        failures.append(("missing", f"unchecked assets missing visible reason element: {', '.join(missing_reasons[:6])}" + (" ..." if len(missing_reasons) > 6 else "")))
    if blank_reasons:
        failures.append(("blank", f"unchecked assets with blank reason: {', '.join(blank_reasons[:6])}" + (" ..." if len(blank_reasons) > 6 else "")))
    if not missing_reasons and not blank_reasons:
        passes.append(f"all {len(unchecked_ids)} unchecked cards show a non-empty reason")

    # Panel coverage and external denominator sentence.
    view_text = str(snapshot.get("viewText") or "")
    if "low diversity" not in view_text:
        failures.append(("missing", "coverage classification 'low diversity' not shown on #physical"))
    else:
        passes.append("coverage classification 'low diversity' shown")
    den = checks.get("denominator_30d") or {}
    if str(den.get("service_reported_total")) not in view_text or str(den.get("our_total")) not in view_text or "external denominator" not in view_text.lower():
        failures.append(("missing", "30-day external denominator sentence (service count beside ours) not shown"))
    else:
        passes.append(f"30-day service count {den.get('service_reported_total')} quoted beside ours {den.get('our_total')}")

    # Real click on one asset.
    if not click.get("found"):
        failures.append(("missing", f"target asset {target}: card not found for click"))
        after = {}
    else:
        hit = click.get("hitBefore") if isinstance(click.get("hitBefore"), dict) else {}
        before = click.get("before") if isinstance(click.get("before"), dict) else {}
        after = click.get("after") if isinstance(click.get("after"), dict) else {}
        if click.get("error"):
            failures.append(("stuck", f"target asset {target}: {click.get('error')}"))
        if not hit.get("isSummary") or hit.get("cardAsset") != target or hit.get("detailsAsset") != target:
            failures.append(("stuck", f"click point did not land on {target} summary: hit={short(hit)}"))
        if before.get("open") is not False:
            failures.append(("stuck", f"target asset {target}: details already open before click: {before.get('open')!r}"))
        if after.get("open") is not True:
            failures.append(("stuck", f"target asset {target}: click did not open details: open={after.get('open')!r}"))
        if after.get("openCount") != 1 or after.get("openAsset") != target:
            failures.append(("stuck", f"click landed on open details {after.get('openAsset')!r} (count {after.get('openCount')}), expected {target}"))
        if after.get("summaryLatest") != target_latest or not after.get("summaryVisible"):
            failures.append(("stuck", f"target asset {target}: latest clear date {target_latest!r} not visible after click, actual {after.get('summaryLatest')!r}"))
        if not after.get("stripVisible") or after.get("monthCount") != 12 or after.get("visibleMonths") != 12:
            failures.append(("stuck", f"target asset {target}: strip not visible after click (visible={after.get('stripVisible')}, months={after.get('monthCount')}, visibleMonths={after.get('visibleMonths')})"))
        box = after.get("stripBox") or {}
        on = after.get("stripOnScreen") or {}
        if not box or box.get("height", 0) <= 0 or box.get("width", 0) <= 0:
            failures.append(("blank", f"target asset {target}: opened strip has empty bounds {box}"))
        elif not on.get("horizontal") or not on.get("vertical"):
            failures.append(("stuck", f"target asset {target}: opened strip is outside the 1440x900 viewport {on}, box={box}"))
        if after.get("sourceHref") != target_asset.get("source") or not after.get("sourceVisible"):
            failures.append(("stuck", f"target asset {target}: source link not visible or href mismatch after click ({after.get('sourceHref')!r})"))
        if not any(e[0] == "stuck" for e in failures):
            passes.append(
                f"real click at ({click.get('clickPoint', {}).get('x')},{click.get('clickPoint', {}).get('y')}) landed on {target} "
                f"(hit {hit.get('tag')} in {hit.get('detailsAsset')}); details opened, {after.get('visibleMonths')} month bars visible, "
                f"latest clear {after.get('summaryLatest')}, source link {short(after.get('sourceHref'), 80)}"
            )

    errors = data.get("errors") or []
    for e in errors[:10]:
        failures.append(("stuck", f"browser error: {short(e, 240)}"))
    if not errors:
        passes.append("0 browser console/page/request errors")

    for line in passes:
        print(f"check_physical_ui.py: PASS {line}")
    for ending, msg in failures:
        print(f"check_physical_ui.py: FAIL [ending {ending}] {msg}")
    if failures:
        endings = sorted({e[0] for e in failures})
        print(
            f"check_physical_ui.py: FAIL ({len(passes)} passed, {len(failures)} failed; endings: "
            + ", ".join(f"{e}={sum(1 for x in failures if x[0] == e)}" for e in endings)
            + ")"
        )
        return 1
    print(
        f"check_physical_ui.py: PASS ({len(checked_ids)} checked cards with 12 month bars, {len(unchecked_ids)} unchecked cards "
        f"with visible reasons, click landed on {target} and opened its strip; three failure endings missing/blank/stuck had 0 hits)"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
