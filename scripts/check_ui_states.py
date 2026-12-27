#!/usr/bin/env python3
"""Playwright pass over the reachable stranger states in Smallcap Codex.

Also checks 390 px narrow layout in What changed, decision views, Monday pack
and Daily exceptions (headers must wrap so name, ticker, score and bars stay
visible), a filtered ledger deep link, filter hash updates and reload
persistence. Run with --static for browser-free narrow CSS and hash guards.

States checked across all 16 views:
  * view opened without a hash (overview; the runner tags it "overview (no hash)")
  * view opened by hash deep link
  * unknown hash, cold and changed from each of the 16 views
  * reload mid-view on all 16 views (ledger reloaded with a filter active)
  * ledger decision + country + search that match nothing
  * company with no physical check (Thesis contracts)
  * asset with no physical check (Physical Reality)
  * online page loaded, then browser network off, all 16 views
  * offline bundle over file:// with browser network off, all 16 views

Each state must show its short true sentence, a non-empty view, and no console
or page error. Failures print the state, view, expected and actual values.
Run: python3 scripts/check_ui_states.py
"""
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS))
import check_live_figures as clf  # noqa: E402


def static_narrow_check():
    """Browser-free guard for the 390 px rank header CSS and exception header markup."""
    findings = []
    css_path = ROOT / "styles.css"
    try:
        css = css_path.read_text(encoding="utf-8")
    except Exception as e:  # noqa: BLE001
        print(f'check_ui_states.py: FAIL [narrow layout] styles.css expected="readable CSS" actual="{e}"')
        return 1
    css = re.sub(r"/\*.*?\*/", " ", css, flags=re.S)

    def media_blocks(text, width=600):
        out = []
        for m in re.finditer(r"@media\s*\(\s*max-width\s*:\s*" + str(width) + r"px\s*\)\s*\{", text):
            i = m.end()
            start = i
            depth = 1
            while i < len(text) and depth:
                if text[i] == "{":
                    depth += 1
                elif text[i] == "}":
                    depth -= 1
                i += 1
            out.append(text[start:i - 1])
        return out

    narrow = "\n".join(media_blocks(css, 600))
    for prop, need in (("flex-wrap", "wrap"), ("white-space", "normal"), ("overflow", "visible")):
        vals = []
        for block in re.findall(r"\.rank-head\s*\{([^}]*)\}", css):
            for m in re.finditer(r"(?:^|;)\s*" + prop + r"\s*:\s*([^;]+)", block):
                vals.append(m.group(1).strip())
        actual = vals[-1] if vals else "missing"
        if actual != need:
            findings.append(f'styles.css .rank-head last {prop} expected="{need}" actual="{actual}"')
    # Vertical geometry guard: a max-height on the rank head can clip wrapped rows.
    for block in re.findall(r"\.rank-head\s*\{([^}]*)\}", css):
        for m in re.finditer(r"(?:^|;)\s*max-height\s*:\s*([^;]+)", block):
            val = m.group(1).strip()
            if val.lower() != "none":
                findings.append(f'styles.css .rank-head max-height expected="none" actual="{val}"')
    if not narrow:
        findings.append('styles.css expected="a @media(max-width:600px) block" actual="missing"')
    else:
        head_rules = " ".join(re.findall(r"\.rank-head\s*\{([^}]*)\}", narrow))
        for prop, need in (("flex-wrap", "wrap"), ("white-space", "normal"), ("overflow", "visible")):
            if not re.search(r"(?:^|;)\s*" + prop + r"\s*:\s*" + need + r"\b", head_rules):
                findings.append(f'styles.css narrow .rank-head expected="{prop}: {need}" actual="missing in @media(max-width:600px)"')
        # Cascade guard: walk narrow rules in order and reject flex-flow/flex-direction
        # overrides and any later override that beats the wrap declarations.
        narrow_last = {"flex-wrap": None, "white-space": None, "overflow": None}
        for sel, decls in re.findall(r"([^{}]+)\{([^{}]*)\}", narrow):
            if ".rank-head" not in sel:
                continue
            for prop, val in re.findall(r"(?:^|;)\s*([a-z-]+)\s*:\s*([^;]+)", decls):
                prop = prop.strip().lower()
                val = val.strip().lower()
                if prop in ("flex-flow", "flex-direction"):
                    findings.append(f'styles.css narrow .rank-head {prop} override expected="no {prop} override in @media(max-width:600px)" actual="{prop}: {val}"')
                elif prop == "max-height" and val != "none":
                    findings.append(f'styles.css narrow .rank-head max-height expected="none" actual="{val}"')
                elif prop in narrow_last:
                    narrow_last[prop] = val
        for prop, need in (("flex-wrap", "wrap"), ("white-space", "normal"), ("overflow", "visible")):
            actual = narrow_last.get(prop) or "missing"
            if actual != need:
                findings.append(f'styles.css narrow .rank-head effective {prop} expected="{need}" actual="{actual}"')
        if not re.search(r"\.rank-card\s*>\s*div[^{]*\{[^}]*min-width\s*:\s*0", narrow):
            findings.append('styles.css narrow expected=".rank-card > div min-width: 0" actual="missing in @media(max-width:600px)"')
        if not re.search(r"\.pack-head\s*\{[^}]*flex-wrap\s*:\s*wrap", narrow):
            findings.append('styles.css narrow expected=".pack-head flex-wrap: wrap" actual="missing in @media(max-width:600px)"')
    try:
        app_src = (ROOT / "app.js").read_text(encoding="utf-8")
    except Exception as e:  # noqa: BLE001
        app_src = ""
        findings.append(f'app.js expected="readable source for exception header check" actual="{e}"')
    if app_src:
        for fn_name, next_name in (("rankCard", "viewChanged"), ("viewExceptions", "assetCard")):
            start = app_src.find(f"function {fn_name}(")
            end = app_src.find(f"function {next_name}", start if start >= 0 else 0)
            seg = app_src[start:end] if start >= 0 and end > start else ""
            if 'class="score"' not in seg or not re.search(r"signalBars\([^)]*_score\)", seg):
                findings.append(f'app.js {fn_name} header expected="score and signalBars in the rank-head" actual="missing"')
    if findings:
        for f in findings:
            print(f"check_ui_states.py: FAIL [narrow layout] {f}")
        print(f"check_ui_states.py: FAIL [narrow layout] ({len(findings)} problem(s))")
        return 1
    print("check_ui_states.py: PASS --static [narrow layout] (narrow media wraps .rank-head with effective flex-wrap wrap, white-space normal, overflow visible, no flex-flow or flex-direction override and max-height none; min-width 0 and wrapping pack-head; shared rankCard and Daily exceptions headers include score and signal bars)")
    return 0


def static_deep_link_check():
    """Browser-free guard that ledger filters live in the hash and are applied on boot and hashchange."""
    findings = []
    try:
        app_src = (ROOT / "app.js").read_text(encoding="utf-8")
    except Exception as e:  # noqa: BLE001
        print(f'check_ui_states.py: FAIL [deep link] app.js expected="readable source" actual="{e}"')
        return 1

    def need(label, pattern):
        if not re.search(pattern, app_src, re.S):
            findings.append(f'app.js {label} expected="present" actual="missing"')

    need("ledgerHash function", r"function ledgerHash\(\)\s*\{[^}]*decision=[^}]*country=[^}]*text=")
    need("parseHash function", r"function parseHash\(raw\)\s*\{")
    need("parseHash ledger query branch", r'if \(hash\.indexOf\("ledger\?"\) === 0\) \{[\s\S]{0,300}?new URLSearchParams\(hash\.slice\("ledger\?"\.length\)\)')
    need("syncLedgerHash writes hash", r"function syncLedgerHash\(\)\s*\{[^}]*history\.replaceState\(null,\s*\"\",\s*h\)")
    need("applyHash restores ledger filters", r"function applyHash\(raw\)\s*\{[^}]*STATE\.ledger\.decision\s*=[^}]*STATE\.ledger\.country\s*=[^}]*STATE\.ledger\.text\s*=")
    need("boot applies hash", r"applyHash\(location\.hash\)")
    need("hashchange applies hash", r"window\.addEventListener\(\"hashchange\"[\s\S]*?applyHash\(raw\);")
    need("decision handler syncs hash", r"if \(fd\) fd\.onchange = \(\) => \{ STATE\.ledger\.decision = fd\.value; syncLedgerHash\(\); render\(\); \};")
    need("country handler syncs hash", r"if \(fc\) fc\.onchange = \(\) => \{ STATE\.ledger\.country = fc\.value; syncLedgerHash\(\); render\(\); \};")
    need("text handler syncs hash", r"STATE\.ledger\.text = ft\.value;\s*syncLedgerHash\(\);",)
    need("setView keeps ledger filters in hash", r"function setView\(v\)\s*\{[^}]*const target = \"#\" \+ \(v === \"ledger\" \? ledgerHash\(\) : v\);")
    need("parseHash reads decision key", r'params\.get\("decision"\)')
    need("parseHash reads country key", r'params\.get\("country"\)')
    need("parseHash reads text key", r'params\.get\("text"\)')
    # Exercise parseHash in Node with a fixture hash and compare exact keys and values.
    start = app_src.find("function parseHash(raw)")
    parse_src = ""
    if start >= 0:
        brace = app_src.find("{", start)
        depth = 0
        end = -1
        for idx in range(brace, len(app_src)):
            ch = app_src[idx]
            if ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    end = idx + 1
                    break
        if end > 0:
            parse_src = app_src[start:end]
    fixture_hash = "#ledger?decision=Add&country=India&text=MOIL"
    want = {"view": "ledger", "unknown": "", "filters": {"decision": "Add", "country": "India", "text": "MOIL"}}
    if not parse_src:
        findings.append('app.js parseHash expected="extractable function for Node fixture test" actual="missing"')
    else:
        js = parse_src + f"\nconst __out = parseHash({json.dumps(fixture_hash)}); process.stdout.write(JSON.stringify(__out));"
        try:
            r = subprocess.run(["node", "-e", js], capture_output=True, text=True, timeout=30)
        except FileNotFoundError:
            findings.append('node expected="Node runtime for parseHash fixture test" actual="not found"')
        except subprocess.TimeoutExpired:
            findings.append('node parseHash fixture test expected="completion within 30s" actual="timed out"')
        else:
            if r.returncode != 0:
                findings.append(f'node parseHash fixture test expected="exit 0" actual="exit {r.returncode}: {r.stderr.strip()[:180]}"')
            else:
                try:
                    got = json.loads(r.stdout)
                except Exception as e:  # noqa: BLE001
                    findings.append(f'node parseHash fixture test expected="JSON object" actual="cannot parse: {e}"')
                else:
                    if got != want:
                        findings.append(
                            f'node parseHash({fixture_hash}) expected={json.dumps(want, sort_keys=True)} '
                            f'actual={json.dumps(got, sort_keys=True)} - exact keys and values required'
                        )
    # Hashchange listener must not return early for ledger hashes before applyHash.
    m_list = re.search(r'window\.addEventListener\("hashchange"[\s\S]*?applyHash\(raw\);', app_src)
    if not m_list:
        findings.append('app.js hashchange listener expected="applyHash(raw) reachable" actual="missing"')
    else:
        segment = m_list.group(0)
        prefix = segment[:segment.find("applyHash(raw);")]
        allowed_returns = {"!D", '!raw || raw === "#"', "raw === current && !STATE.unknownHash"}
        for cond in re.findall(r"if\s*\(((?:[^()]|\([^()]*\))*)\)\s*\{?\s*return\b", prefix):
            norm = re.sub(r"\s+", " ", cond.strip())
            if norm not in allowed_returns:
                findings.append(
                    f'app.js hashchange listener early return before applyHash expected="no extra early return" '
                    f'actual="if ({norm}) return"'
                )
    if findings:
        for f in findings:
            print(f"check_ui_states.py: FAIL [deep link] {f}")
        print(f"check_ui_states.py: FAIL [deep link] ({len(findings)} problem(s))")
        return 1
    print("check_ui_states.py: PASS --static [deep link] (ledger filters are encoded in the hash, parsed on boot and hashchange, restored by applyHash and synced by every ledger filter handler; Node parseHash fixture returns exact decision/country/text keys and values; hashchange has no early return before applyHash)")
    return 0


def main():
    if "--static" in sys.argv[1:]:
        rc1 = static_narrow_check()
        rc2 = static_deep_link_check()
        return 1 if (rc1 or rc2) else 0
    runner = SCRIPTS / "ui_states_runner.js"
    offline = ROOT / "dist" / "smallcap-codex-offline.html"
    if not runner.is_file():
        print(f"check_ui_states.py: FAIL (missing runner {runner})")
        return 1
    if not offline.is_file():
        print(f"check_ui_states.py: FAIL (offline bundle not found: {offline}; run make_offline_bundle.py first)")
        return 1
    pw, acorn = clf.ensure_modules()
    if not pw or not acorn:
        print("check_ui_states.py: FAIL (Node packages playwright and acorn are not available)")
        return 1
    env = clf.build_env(pw, acorn)
    try:
        r = subprocess.run(
            ["node", str(runner), str(ROOT), str(offline)],
            capture_output=True, text=True, env=env, timeout=300,
        )
    except FileNotFoundError:
        print("check_ui_states.py: FAIL (node not found on PATH)")
        return 1
    except subprocess.TimeoutExpired:
        print("check_ui_states.py: FAIL (Playwright state pass timed out after 300 seconds)")
        return 1
    if r.returncode != 0 or not (r.stdout or "").strip():
        tail = ((r.stderr or "") + "\n" + (r.stdout or "")).strip().splitlines()
        msg = tail[-1] if tail else "no output"
        print(f"check_ui_states.py: FAIL (runner exit {r.returncode}: {msg[:500]})")
        return 1
    try:
        data = json.loads(r.stdout)
    except json.JSONDecodeError as e:
        print(f"check_ui_states.py: FAIL (cannot parse runner output: {e})")
        return 1
    failures = data.get("failures", [])
    counts = data.get("stateCounts", {})
    for state in counts:
        print(f'check_ui_states.py: state "{state}": PASS ({counts[state]} check(s))')
    for f in failures:
        def q(x):
            return str(x).replace("\n", " ").replace('"', "'")
        print(
            f'  FAIL state="{q(f.get("state"))}" view="{q(f.get("view"))}" '
            f'expected="{q(f.get("expected"))}" actual="{q(f.get("actual"))}" - {q(f.get("why"))}'
        )
    if failures:
        print(f"check_ui_states.py: FAIL ({data.get('passed', 0)} checks passed, {len(failures)} failures, {len(data.get('consoleErrors', []))} console errors)")
        return 1
    ob = data.get("offlineBundle", {})
    print(
        f"check_ui_states.py: PASS ({data.get('passed', 0)} checks across {data.get('views', 16)} views; "
        f"0 console errors; offline bundle loaded over file:// with network off, "
        f"{ob.get('requests', 0)} file request(s), {len(ob.get('externalRequests', []))} external request(s))"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
