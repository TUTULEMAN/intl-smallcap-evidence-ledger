#!/usr/bin/env python3
"""Online link check for every cited source in the published data.

For each unique cited URL in data/evidence.json (row source and extra sources),
data/companies.json and data/assets.geo.json:
  * fetch it once with a browser-like user agent and require HTTP 200;
  * a response is allowed on a listed link only when its HTTP code is in that
    entry's expected_codes: bot_blocked entries allow only 403; 429 rate limits
    are treated apart from a 403 bot block and always fail; 404, 410 and 500
    always fail. An unlisted URL that fails is a failure, even on a listed host;
  * check that the linked document matches the row: the document date must be within
    7 days of the row date (or the extra source date) where a date is readable from
    the URL file name, PDF metadata, or an HTML page;
  * for HTML pages, at least one significant word of the cited title must appear;
  * for URL file names, a date in the file name must match the row date.

The allowlist has one entry per exact URL. Each entry names every record that
cites the URL in records and the HTTP codes allowed for it in expected_codes.
expected_count counts URLs, not citations. A listed URL with no valid
hand-checked date, or one older than the 30 day freshness limit, fails. A
listed URL that is no longer cited by data fails. A duplicate URL entry fails,
a records list that differs from the actual citing records fails, a count that
differs from the listed URLs fails, and the observed bot_blocked URL multiset
must equal the listed bot_blocked URLs.

Run:  python3 scripts/check_links.py
Exit code 0 = every non-allowlisted URL returned HTTP 200, no document mismatch,
and every allowlist count matches the observed result.
"""
import datetime
import html as htmllib
import json
import re
import subprocess
import sys
import tempfile
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent.parent
ALLOWLIST_PATH = ROOT / "data" / "link_allowlist.json"
UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36"
STOP = {"press", "release", "company", "group", "update", "about", "their", "which", "share", "shares", "financial", "annual", "general", "meeting", "from", "with", "this", "that", "report"}
DATE_TOLERANCE_DAYS = 7
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
MAX_HAND_CHECK_AGE_DAYS = 30
FORBIDDEN_CODES = {"404", "410", "500"}


def expected_codes(entry):
    """Return the allowlisted HTTP codes for one entry."""
    if not isinstance(entry, dict):
        return []
    codes = entry.get("expected_codes")
    if not isinstance(codes, list):
        return []
    return [str(c).strip() for c in codes if isinstance(c, str) and c.strip()]


def load_allowlist(path=None):
    """Load and validate data/link_allowlist.json. Return (allowlist, errors)."""
    p = Path(path) if path else ALLOWLIST_PATH
    errors = []
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}, [f"allowlist file not found: {p}"]
    except Exception as e:  # noqa: BLE001
        return {}, [f"cannot parse allowlist {p}: {e}"]
    if not isinstance(data, dict):
        return {}, ["allowlist root must be a JSON object"]
    today = datetime.date.today()
    citations = url_citations()
    seen_urls = {}
    for group in ("bot_blocked", "tolerated_failures"):
        block = data.get(group)
        if not isinstance(block, dict):
            errors.append(f"{group}: expected=\"an object\" actual=\"missing\"")
            continue
        expected = block.get("expected_count")
        links = block.get("links")
        if not isinstance(expected, int) or isinstance(expected, bool) or expected < 0:
            errors.append(f"{group}.expected_count: expected=\"a non-negative integer\" actual={expected!r}")
        if not isinstance(links, list):
            errors.append(f"{group}.links: expected=\"an array\" actual=\"missing or not an array\"")
            links = []
        if isinstance(expected, int) and not isinstance(expected, bool) and len(links) != expected:
            errors.append(f"{group}: expected=\"expected_count matches listed URLs (listed={len(links)})\" actual=\"expected_count={expected}\"")
        for i, entry in enumerate(links):
            where = f"{group}.links[{i}]"
            if not isinstance(entry, dict):
                errors.append(f"{where}: expected=\"an object\" actual={type(entry).__name__!r}")
                continue
            url = entry.get("url")
            if not isinstance(url, str) or not url.startswith("https://"):
                errors.append(f"{where}.url: expected=\"an https URL\" actual={url!r}")
                continue
            if url in seen_urls:
                errors.append(f"{where}.url: expected=\"one entry per exact URL\" actual=\"duplicate URL {url} (first listed at {seen_urls[url]})\"")
            else:
                seen_urls[url] = where
            if url not in citations:
                errors.append(f"{where}.url: expected=\"a URL still cited by data/evidence.json, data/companies.json or data/assets.geo.json\" actual=\"not cited by any record: {url}\"")
            host = entry.get("host")
            actual_host = urlparse(url).netloc
            if not isinstance(host, str) or not host:
                errors.append(f"{where}.host: expected=\"host {actual_host!r} from URL\" actual=\"missing\"")
            elif host != actual_host:
                errors.append(f"{where}.host: expected={actual_host!r} actual={host!r}")
            reason = entry.get("reason")
            if not isinstance(reason, str) or len(reason.strip()) < 8:
                errors.append(f"{where}.reason: expected=\"a reason string of at least 8 chars\" actual={reason!r}")
            codes = entry.get("expected_codes")
            code_ok = isinstance(codes, list) and codes and all(isinstance(c, str) and re.fullmatch(r"\d{3}", c) for c in codes)
            if not code_ok:
                errors.append(f"{where}.expected_codes: expected=\"a nonempty list of three-digit HTTP code strings\" actual={codes!r}")
            else:
                if len(set(codes)) != len(codes):
                    errors.append(f"{where}.expected_codes: expected=\"one entry per allowed HTTP code\" actual={codes!r}")
                if group == "bot_blocked" and codes != ["403"]:
                    errors.append(f"{where}.expected_codes: expected=\"bot_blocked allows only ['403'] (429 is a rate limit, not a 403 bot block)\" actual={codes!r}")
                if group == "tolerated_failures":
                    forbidden = sorted(set(codes) & (FORBIDDEN_CODES | {"429"}))
                    if forbidden:
                        errors.append(f"{where}.expected_codes: expected=\"no 404, 410, 500 or 429 code listed\" actual={forbidden!r}")
                    other = sorted(set(codes) - {"000", "403"})
                    if other:
                        errors.append(f"{where}.expected_codes: expected=\"only timeout 000 or bot block 403 for tolerated failures\" actual={other!r}")
            records = entry.get("records")
            actual_records = sorted(citations.get(url, []))
            if not isinstance(records, list) or not records or not all(isinstance(x, str) and x for x in records):
                errors.append(f"{where}.records: expected=\"a nonempty list of citing record names\" actual={records!r}")
            else:
                expected_records = sorted(set(records))
                if len(expected_records) != len(records):
                    errors.append(f"{where}.records: expected=\"one entry per citing record\" actual={records!r}")
                if sorted(set(records)) != actual_records:
                    errors.append(f"{where}.records: expected=\"{actual_records!r}\" actual=\"{sorted(set(records))!r}\"")
            checked = entry.get("last_hand_checked")
            if not isinstance(checked, str) or not DATE_RE.fullmatch(checked):
                errors.append(f"{where}.last_hand_checked: expected=\"a valid YYYY-MM-DD date\" actual={checked!r}")
            else:
                try:
                    d = datetime.date.fromisoformat(checked)
                    if d > today:
                        errors.append(f"{where}.last_hand_checked: expected=\"date not in the future\" actual={checked!r}")
                    else:
                        age = (today - d).days
                        if age > MAX_HAND_CHECK_AGE_DAYS:
                            errors.append(
                                f"{where}.last_hand_checked: expected=\"hand check within {MAX_HAND_CHECK_AGE_DAYS} days of {today.isoformat()} (freshness limit)\" "
                                f"actual=\"{checked} ({age} days old)\""
                            )
                except ValueError:
                    errors.append(f"{where}.last_hand_checked: expected=\"a valid YYYY-MM-DD date\" actual={checked!r}")
    return data, errors


def _all_citations():
    out = []
    ev = json.loads((ROOT / "data" / "evidence.json").read_text(encoding="utf-8"))
    for r in ev["rows"]:
        out.append({"label": r["id"] + " " + r["company_id"], "url": r["source_url"], "row": r, "date": r["date"], "title": r["title_original"], "kind": "row"})
        for s in r.get("extra_sources") or []:
            out.append({"label": r["id"] + " extra", "url": s["url"], "row": r, "date": s.get("date") or r["date"], "title": s.get("label"), "kind": "extra"})
    comp = json.loads((ROOT / "data" / "companies.json").read_text(encoding="utf-8"))
    for c in comp["companies"]:
        mc = c.get("market_cap") or {}
        if mc.get("source"):
            out.append({"label": c["id"] + " market_cap", "url": mc["source"], "row": None})
        ff = c.get("free_float") or {}
        if ff.get("source"):
            out.append({"label": c["id"] + " free_float", "url": ff["source"], "row": None})
    assets = json.loads((ROOT / "data" / "assets.geo.json").read_text(encoding="utf-8"))
    for a in assets["assets"]:
        out.append({"label": a["id"] + " asset", "url": a["source"], "row": None})
    return out


def url_citations():
    """Map each exact URL to every record name that cites it."""
    out = {}
    for item in _all_citations():
        out.setdefault(item["url"], set()).add(item["label"])
    return {u: sorted(v) for u, v in out.items()}


def urls():
    """Unique URL items to fetch; one item per exact URL, not per citation."""
    seen, uniq = set(), []
    for item in _all_citations():
        key = item["url"]
        if key not in seen:
            seen.add(key)
            uniq.append(item)
    return uniq


def fetch(url):
    fd, path = tempfile.mkstemp(prefix="linkcheck_")
    try:
        r = subprocess.run(
            ["curl", "-s", "-L", "-m", "30", "-A", UA, "-o", path, "-w", "%{http_code}", url],
            capture_output=True, text=True, timeout=45,
        )
        code = r.stdout.strip() or "000"
        data = Path(path).read_bytes() if Path(path).exists() else b""
        return code, data
    except Exception:  # noqa: BLE001
        return "000", b""
    finally:
        try:
            Path(path).unlink()
        except OSError:
            pass


def date_variants(iso):
    d = datetime.date.fromisoformat(iso)
    out = []
    for f in ["%Y-%m-%d", "%Y%m%d", "%d/%m/%Y", "%d %B %Y", "%d %b %Y", "%B %d, %Y", "%b %d, %Y", "%Y.%m.%d", "%d.%m.%Y", "%Y/%m/%d"]:
        out.append(d.strftime(f))
        out.append(d.strftime(f).replace(" 0", " ") if f.startswith("%d") else d.strftime(f))
    out.append(f"{d.year}年{d.month}月{d.day}日")
    out.append(f"{d.year}년 {d.month}월 {d.day}일")
    out.append(d.strftime("%m/%d/%Y"))
    out.append(f"{d.month}/{d.day}/{d.year}")
    out.append(f"{d.month}/{d.day}/{d.strftime('%y')}")
    return {x.lower() for x in out}


def dates_in_url(url):
    name = urlparse(url).path.rsplit("/", 1)[-1]
    found = []
    for m in re.finditer(r"(20\d{2})(0[1-9]|1[0-2])(0[1-9]|[12]\d|3[01])", name):
        try:
            found.append(datetime.date(int(m.group(1)), int(m.group(2)), int(m.group(3))))
        except ValueError:
            pass
    if not found:
        for m in re.finditer(r"(?<!\d)(2\d)(0[1-9]|1[0-2])(0[1-9]|[12]\d|3[01])(?!\d)", name):
            try:
                found.append(datetime.date(2000 + int(m.group(1)), int(m.group(2)), int(m.group(3))))
            except ValueError:
                pass
    return found


def pdf_meta_dates(data):
    out = []
    for key in (b"CreationDate", b"ModDate"):
        for m in re.finditer(rb"/" + key + rb"\s*\(D:(\d{4})(\d{2})(\d{2})", data):
            try:
                out.append(datetime.date(int(m.group(1)), int(m.group(2)), int(m.group(3))))
            except ValueError:
                pass
    return out


def html_text(data):
    t = data.decode("utf-8", "replace")
    t = re.sub(r"(?is)<(script|style|noscript)[^>]*>.*?</\1>", " ", t)
    t = re.sub(r"<[^>]+>", " ", t)
    return re.sub(r"\s+", " ", htmllib.unescape(t))


def title_tokens(title):
    return [w.lower() for w in re.findall(r"[A-Za-z]{5,}", title or "") if w.lower() not in STOP]


def doc_issues(item, data):
    """Return a list of mismatch messages for the linked document."""
    issues = []
    if not item.get("date"):
        return issues
    stated = datetime.date.fromisoformat(item["date"])

    url_dates = dates_in_url(item["url"])
    if url_dates:
        best = min(abs((d - stated).days) for d in url_dates)
        if best > DATE_TOLERANCE_DAYS:
            issues.append(f"URL date {url_dates[0].isoformat()} is {best} days from stated date {stated.isoformat()}")

    if not data:
        return issues
    if data[:4] == b"%PDF":
        meta = pdf_meta_dates(data)
        if meta:
            best = min(abs((d - stated).days) for d in meta)
            if best > DATE_TOLERANCE_DAYS:
                issues.append(f"PDF metadata date {meta[0].isoformat()} is {best} days from stated date {stated.isoformat()}")
        else:
            issues.append("date not detected in PDF metadata (not a failure)")
    else:
        text = html_text(data).lower()
        if len(text) < 400:
            return issues
        variants = date_variants(item["date"])
        if not any(v in text for v in variants):
            issues.append(f"stated date {stated.isoformat()} not found on HTML page")
        toks = title_tokens(item.get("title"))
        if len(toks) >= 2 and not any(t in text for t in toks):
            issues.append("none of the cited title words found on HTML page")
    return issues


def evaluate(items, fetched, allow):
    """Classify fetched link results and return a structured report."""
    blocked_list = (allow.get("bot_blocked") or {}).get("links") or []
    tolerated_list = (allow.get("tolerated_failures") or {}).get("links") or []
    blocked_meta = {e["url"]: e for e in blocked_list if isinstance(e, dict) and e.get("url")}
    tolerated_meta = {e["url"]: e for e in tolerated_list if isinstance(e, dict) and e.get("url")}
    fails, blocked, good, docfails, infos = [], [], [], [], []
    allow_fails = []
    failed_expected = {}
    for item, (code, data) in zip(items, fetched):
        label, u = item["label"], item["url"]
        b_entry = blocked_meta.get(u)
        t_entry = tolerated_meta.get(u)
        if code == "200":
            good.append((label, u))
            if item.get("row") is not None:
                for msg in doc_issues(item, data):
                    if "not a failure" in msg or "not detected" in msg:
                        infos.append((label, u, msg))
                    else:
                        docfails.append((label, u, msg))
        elif b_entry is not None and code in expected_codes(b_entry):
            blocked.append((label, u, code))
            # still run the URL file name check on blocked links
            for msg in doc_issues(item, b""):
                if "not a failure" not in msg and "not detected" not in msg:
                    docfails.append((label, u, msg))
        else:
            fails.append((label, u, code))
            if b_entry is not None:
                allowed = expected_codes(b_entry)
                failed_expected[(label, u, code)] = allowed
                if code == "429":
                    allow_fails.append(
                        f"listed bot_blocked URL returned HTTP 429 rate limit, not a 403 bot block: url={u} expected_codes={allowed} actual=\"429\""
                    )
                else:
                    allow_fails.append(
                        f"listed bot_blocked URL returned an unexpected HTTP code: url={u} expected_codes={allowed} actual=\"{code}\""
                    )
            elif t_entry is not None:
                allowed = expected_codes(t_entry)
                failed_expected[(label, u, code)] = allowed
                if code not in allowed:
                    if code == "429":
                        allow_fails.append(
                            f"listed tolerated URL returned HTTP 429 rate limit, not an expected code: url={u} expected_codes={allowed} actual=\"429\""
                        )
                    else:
                        allow_fails.append(
                            f"listed tolerated URL returned an unexpected HTTP code: url={u} expected_codes={allowed} actual=\"{code}\""
                        )
    listed_blocked_urls = [e["url"] for e in blocked_list if isinstance(e, dict) and e.get("url")]
    observed_blocked = Counter(u for _, u, _ in blocked)
    expected_blocked = Counter(listed_blocked_urls)
    expected_count = (allow.get("bot_blocked") or {}).get("expected_count")
    if isinstance(expected_count, int) and len(listed_blocked_urls) != expected_count:
        allow_fails.append(
            f"bot_blocked expected_count mismatch: expected=\"expected_count {expected_count} matching listed URLs\" actual=\"listed {len(listed_blocked_urls)} URL(s)\""
        )
    if observed_blocked != expected_blocked:
        extra = sorted((observed_blocked - expected_blocked).elements())
        missing = sorted((expected_blocked - observed_blocked).elements())
        detail = []
        if extra:
            detail.append("blocked URL(s) not in expected multiset: " + ", ".join(extra))
        if missing:
            detail.append("listed bot_blocked URL(s) not observed blocked: " + ", ".join(missing))
        allow_fails.append(
            "bot_blocked URL multiset differs from allowlist: expected=" + str(sorted(expected_blocked.elements()))
            + " actual=" + str(sorted(observed_blocked.elements()))
            + " (" + ("; ".join(detail) or "multiset differs") + ")"
        )
    listed_tolerated = sorted({e["url"] for e in tolerated_list if isinstance(e, dict) and e.get("url")})
    expected_tolerated = (allow.get("tolerated_failures") or {}).get("expected_count")
    observed_tolerated = sorted({u for _, u, _ in fails})
    if isinstance(expected_tolerated, int) and len(observed_tolerated) != expected_tolerated:
        allow_fails.append(
            f"tolerated_failures count mismatch: expected=\"expected_count {expected_tolerated} matching unique failed URLs\" actual=\"observed {len(observed_tolerated)} unique failed URL(s)\""
        )
    if observed_tolerated != listed_tolerated:
        extra = sorted(set(observed_tolerated) - set(listed_tolerated))
        missing = sorted(set(listed_tolerated) - set(observed_tolerated))
        detail = []
        if extra:
            detail.append("unlisted failed URL(s): " + ", ".join(extra))
        if missing:
            detail.append("listed failed URL(s) that did not fail: " + ", ".join(missing))
        allow_fails.append(
            "tolerated_failures URL set differs from allowlist: expected=\"URL set " + str(listed_tolerated) + "\" actual=\"URL set " + str(observed_tolerated) + "\" (" + ("; ".join(detail) or "multiset differs") + ")"
        )
    return {
        "good": good, "blocked": blocked, "fails": fails, "docfails": docfails,
        "infos": infos, "allow_fails": allow_fails, "blocked_meta": blocked_meta,
        "failed_expected": failed_expected,
    }


def print_report(report):
    for label, u, code in report["blocked"]:
        meta = report["blocked_meta"].get(u) or {}
        print(f"  BLOCKED (listed in data/link_allowlist.json; hand-checked {meta.get('last_hand_checked', 'missing')}): {label} -> {u} [{code}]")
    for label, u, fail_code in report["fails"]:
        exp = (report.get("failed_expected") or {}).get((label, u, fail_code))
        if fail_code == "429":
            actual = "HTTP 429 rate limited, not a 403 bot block"
        elif exp:
            actual = f"HTTP {fail_code} for a listed URL with expected_codes={exp}"
        else:
            actual = f"HTTP {fail_code} for an unlisted URL"
        print(f"  FAIL: {label} -> {u} [{fail_code}] expected=\"HTTP 200 or an allowlisted expected code\" actual=\"{actual}\"")
    for label, u, msg in report["docfails"]:
        print(f"  DOC MISMATCH: {label} -> {u} [{msg}]")
    for label, u, msg in report["infos"]:
        print(f"  info: {label} -> {msg}")
    for msg in report["allow_fails"]:
        print(f"  ALLOWLIST FAIL [allowlist]: {msg}")


def main():
    allow, allow_errors = load_allowlist()
    if allow_errors:
        for msg in allow_errors:
            print(f"  ALLOWLIST FAIL [allowlist]: {msg}")
        print(f"check_links.py: FAIL ({len(allow_errors)} allowlist problem(s); no links fetched)")
        return 1
    items = urls()
    # Fetch concurrently; keep the original order for output and decisions.
    with ThreadPoolExecutor(max_workers=10) as pool:
        fetched = list(pool.map(lambda item: fetch(item["url"]), items))
    report = evaluate(items, fetched, allow)
    docfail_labels = {label for label, _u, _msg in report["docfails"]}
    for item, (code, _data) in zip(items, fetched):
        flag = "  DOC MISMATCH" if item["label"] in docfail_labels else ""
        print(f"{code}  {item['label']:<42} {item['url']}{flag}")
    print()
    print(
        f"check_links.py: {len(report['good'])} OK, {len(report['blocked'])} known bot-blocked, "
        f"{len(report['fails'])} FAILED, {len(report['docfails'])} DOC MISMATCH, total {len(items)}"
    )
    print_report(report)
    return 1 if (report["fails"] or report["docfails"] or report["allow_fails"]) else 0


def self_test():
    """Verify a timeout prints its own code 000 on the FAIL detail line."""
    import io
    from contextlib import redirect_stdout

    items = [
        {"label": "first timeout", "url": "https://example.invalid/timeout", "row": None},
        {"label": "last 200", "url": "https://example.invalid/ok", "row": None},
    ]
    fetched = [("000", b""), ("200", b"")]
    allow = {
        "bot_blocked": {"expected_count": 0, "links": []},
        "tolerated_failures": {"expected_count": 1, "links": [{"url": "https://example.invalid/timeout", "expected_codes": ["000"]}]},
    }
    report = evaluate(items, fetched, allow)
    if len(report["fails"]) != 1 or report["fails"][0][2] != "000":
        print("FAIL check_links.py self-test: timeout was not recorded as code 000")
        return 1
    buf = io.StringIO()
    with redirect_stdout(buf):
        print_report(report)
    out = buf.getvalue()
    want = "FAIL: first timeout -> https://example.invalid/timeout [000]"
    if want not in out:
        print(f"FAIL check_links.py self-test: expected line {want!r}, actual {out!r}")
        return 1
    if "FAIL: first timeout -> https://example.invalid/timeout [200]" in out:
        print("FAIL check_links.py self-test: stale loop code leaked into FAIL line")
        return 1
    print("check_links.py: PASS self-test (timeout FAIL line prints 000, not the previous loop code)")
    return 0


if __name__ == "__main__":
    sys.exit(self_test() if "--self-test" in sys.argv[1:] else main())
