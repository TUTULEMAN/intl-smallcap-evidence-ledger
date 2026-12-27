#!/usr/bin/env python3
"""Link check for every cited source in the published data, split into two lanes.

Blocking lane (--blocking):
  * run the self-test;
  * validate data/link_allowlist.json;
  * do not use the network.
  This lane gates a merge.

Slow lane (default or --slow):
  * validate the allowlist, fetch every unique cited URL, and report each URL
    and its result;
  * one retry per failing URL after a short pause, with fetch time, HTTP code
    and retry code recorded for every retried URL;
  * a batch HTTP 000 that answers HTTP 200 on the sequential retry is recorded
    as network drift, never as a data failure;
  * this lane is slow and does not gate a merge.

For each unique cited URL in data/evidence.json (row source and extra sources),
data/companies.json and data/assets.geo.json:
  * fetch it once with a browser-like user agent;
  * bot_blocked entries expect 403; an entry may also list accepted_codes,
    but every accepted code must be in SAFE_ACCEPTED_CODES = ("200", "403",
    "418"). Any other value in accepted_codes fails allowlist validation. An
    observed code in accepted_codes is tolerated and still counts toward the
    bot_blocked URL multiset; an observed code outside SAFE_ACCEPTED_CODES is
    always a failure, never a tolerated bot block. 429 rate limits are
    treated apart from a 403 bot block and fail; 404, 410 and 500 fail;
  * tolerated_failures entries pass whether the URL answers 200 or fails with
    an expected code (only 000 or 403 are allowed in expected_codes; 200 may
    be listed in accepted_codes, which must still use SAFE_ACCEPTED_CODES).
    expected_count drift is reported as information, not as an error; the
    slow lane fails only on unexpected failures, document mismatches, or a
    changed bot_blocked set;
  * check that the linked document matches the row: the document date must be
    within 7 days of the row date (or the extra source date) where a date is
    readable from the URL file name, PDF metadata, or an HTML page;
  * for HTML pages, at least one significant word of the cited title must appear;
  * for URL file names, a date in the file name must match the row date.

The allowlist has one entry per exact URL. Each entry names every record that
cites the URL in records and the HTTP codes allowed for it in expected_codes.
An entry may also list accepted_codes; every code in accepted_codes must be
in SAFE_ACCEPTED_CODES = ("200", "403", "418"). Those three are safe because
200 is a normal page answer, 403 is a bot block and 418 is an explicit WAF
block; a timeout (000), rate limit (429), server error or missing document
(404, 410, 5xx) never proves the source is reachable. An observed code in
accepted_codes is tolerated and still counts toward the observed bot_blocked
URL multiset, so an intermittent WAF host that answers 200, 403 or 418 does
not trip the multiset diff. accepted_codes must include every expected code.
Any other code in accepted_codes fails validation, and an observed code
outside SAFE_ACCEPTED_CODES always fails evaluation even if an entry wrongly
lists it in accepted_codes.
expected_count counts URLs, not citations. A listed URL with no valid
hand-checked date, or one older than the 30 day freshness limit, fails blocking
validation. A listed URL that is no longer cited by data fails blocking
validation. A duplicate URL entry or a records list that differs from the
citing records also fails blocking validation. The observed bot_blocked URL
multiset must equal the listed bot_blocked URLs.

Run:  python3 scripts/check_links.py --blocking
      python3 scripts/check_links.py --slow
      python3 scripts/check_links.py --self-test
Exit code 0 = blocking lane clean, or slow lane has zero unexpected failures,
zero document mismatches and a matching bot_blocked multiset.
"""
import datetime
import html as htmllib
import json
import re
import subprocess
import sys
import tempfile
import time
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
# Safe HTTP codes allowed in accepted_codes. 200 is a normal page answer, 403
# is a bot block and 418 is an explicit WAF block. A timeout (000), rate limit
# (429), missing document (404, 410), server error (5xx) or any other code does
# not prove the cited source is reachable, so it is never safe.
SAFE_ACCEPTED_CODES = ("200", "403", "418")
RETRY_PAUSE_SECONDS = 0.5


def expected_codes(entry):
    """Return the allowlisted HTTP codes for one entry."""
    if not isinstance(entry, dict):
        return []
    codes = entry.get("expected_codes")
    if not isinstance(codes, list):
        return []
    return [str(c).strip() for c in codes if isinstance(c, str) and c.strip()]


def accepted_codes(entry):
    """Return the optional accepted HTTP codes for one entry."""
    if not isinstance(entry, dict):
        return []
    codes = entry.get("accepted_codes")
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
                errors.append(f"{where}.url: expected=\"a URL still cited by data/evidence.json, data/companies.json, data/assets.geo.json or data/ipo_pipeline.json\" actual=\"not cited by any record: {url}\"")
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
            accepted = entry.get("accepted_codes")
            if accepted is not None:
                accepted_ok = (
                    isinstance(accepted, list)
                    and accepted
                    and all(isinstance(c, str) and re.fullmatch(r"\d{3}", c) for c in accepted)
                )
                if not accepted_ok:
                    errors.append(
                        f"{where}.accepted_codes: expected=\"a nonempty list of three-digit HTTP code strings\" actual={accepted!r}"
                    )
                else:
                    if len(set(accepted)) != len(accepted):
                        errors.append(
                            f"{where}.accepted_codes: expected=\"one entry per accepted HTTP code\" actual={accepted!r}"
                        )
                    unsafe = [c for c in accepted if c not in SAFE_ACCEPTED_CODES]
                    for bad in unsafe:
                        errors.append(
                            f"{where}.accepted_codes: URL {url} lists code {bad!r}; "
                            f"every accepted code must be in SAFE_ACCEPTED_CODES={SAFE_ACCEPTED_CODES!r} "
                            f"actual={accepted!r}"
                        )
                    if code_ok and codes and not set(codes).issubset(set(accepted)):
                        errors.append(
                            f"{where}.accepted_codes: expected=\"accepted_codes includes every expected code {codes}\" actual={accepted!r}"
                        )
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
        if c.get("lifecycle_state") == "exited" and c.get("exit_source_url"):
            out.append({"label": c["id"] + " exit", "url": c["exit_source_url"], "row": None, "title": c.get("exit_source_title"), "kind": "exit"})
    assets = json.loads((ROOT / "data" / "assets.geo.json").read_text(encoding="utf-8"))
    for a in assets["assets"]:
        out.append({"label": a["id"] + " asset", "url": a["source"], "row": None})
    ipo = json.loads((ROOT / "data" / "ipo_pipeline.json").read_text(encoding="utf-8"))
    for r in ipo["rows"]:
        out.append({"label": r["id"] + " ipo " + str(r.get("company") or ""), "url": r["source_url"], "row": r, "date": r.get("source_date"), "title": r.get("source_title"), "kind": "ipo"})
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


def fetch_timed(url):
    """Fetch one URL and return (http_code, body_bytes, elapsed_seconds)."""
    fd, path = tempfile.mkstemp(prefix="linkcheck_")
    start = time.monotonic()
    try:
        r = subprocess.run(
            ["curl", "-s", "-L", "-m", "30", "-A", UA, "-o", path, "-w", "%{http_code}", url],
            capture_output=True, text=True, timeout=45,
        )
        elapsed = time.monotonic() - start
        code = r.stdout.strip() or "000"
        data = Path(path).read_bytes() if Path(path).exists() else b""
        return code, data, elapsed
    except Exception:  # noqa: BLE001
        return "000", b"", time.monotonic() - start
    finally:
        try:
            Path(path).unlink()
        except OSError:
            pass


def fetch(url):
    code, data, _elapsed = fetch_timed(url)
    return code, data


def classify_retry(batch_code, retry_code):
    """Classify a batch failure after the sequential retry."""
    if batch_code == "000" and retry_code == "200":
        return "drift"
    if retry_code == "200":
        return "ok"
    return "failed"


def fetch_batch(items, pause=RETRY_PAUSE_SECONDS):
    """Fetch concurrently, then retry each failing URL once sequentially.

    Returns (fetched, retry_meta). fetched has one (effective_code, data) tuple
    per item. retry_meta maps the item index to its retry evidence.
    """
    with ThreadPoolExecutor(max_workers=10) as pool:
        batch = list(pool.map(lambda item: fetch_timed(item["url"]), items))
    fetched = []
    retry_meta = {}
    for idx, (item, (code, data, seconds)) in enumerate(zip(items, batch)):
        if code == "200":
            fetched.append((code, data))
            continue
        time.sleep(pause)
        retry_code, retry_data, retry_seconds = fetch_timed(item["url"])
        retry_meta[idx] = {
            "label": item["label"],
            "url": item["url"],
            "fetch_time": round(seconds, 2),
            "http_code": code,
            "retry_code": retry_code,
            "retry_time": round(retry_seconds, 2),
        }
        fetched.append((retry_code, retry_data))
    return fetched, retry_meta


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
        raw_text = data.decode("utf-8", "replace").lower()
        if not any(v in text or v in raw_text for v in variants):
            issues.append(f"stated date {stated.isoformat()} not found on HTML page")
        toks = title_tokens(item.get("title"))
        if len(toks) >= 2 and not any(t in text for t in toks):
            issues.append("none of the cited title words found on HTML page")
    return issues


def evaluate(items, fetched, allow, retry_meta=None):
    """Classify fetched link results and return a structured report."""
    retry_meta = retry_meta or {}
    blocked_list = (allow.get("bot_blocked") or {}).get("links") or []
    tolerated_list = (allow.get("tolerated_failures") or {}).get("links") or []
    blocked_meta = {e["url"]: e for e in blocked_list if isinstance(e, dict) and e.get("url")}
    tolerated_meta = {e["url"]: e for e in tolerated_list if isinstance(e, dict) and e.get("url")}
    fails, blocked, good, docfails, infos = [], [], [], [], []
    allow_fails = []
    failed_expected = {}
    tolerated = []
    accepted_hits = []
    observed_blocked_entries = []
    unexpected_failures = []
    drifts = []
    retry_annotations = []
    notes = []
    for idx, (item, fetched_item) in enumerate(zip(items, fetched)):
        code, data = fetched_item[0], fetched_item[1]
        meta = retry_meta.get(idx)
        if meta:
            retry_annotations.append(meta)
        label, u = item["label"], item["url"]
        b_entry = blocked_meta.get(u)
        t_entry = tolerated_meta.get(u)
        listed = b_entry if b_entry is not None else t_entry
        # Evaluation only honors safe accepted codes, even if an entry wrongly
        # lists another code. This keeps a dead or timing-out URL from passing.
        accept = [c for c in accepted_codes(listed) if c in SAFE_ACCEPTED_CODES]
        if b_entry is not None and (code in expected_codes(b_entry) or code in accept):
            observed_blocked_entries.append(u)
        if code == "200":
            if b_entry is not None and code in accept:
                accepted_hits.append((label, u, code))
            if meta and classify_retry(meta.get("http_code", ""), meta.get("retry_code", "")) == "drift":
                drifts.append(dict(meta, label=label, url=u))
                good.append((label, u))
                continue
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
        elif b_entry is not None and code in accept:
            blocked.append((label, u, code))
            accepted_hits.append((label, u, code))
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
                unexpected_failures.append((label, u, code))
            elif t_entry is not None:
                allowed = expected_codes(t_entry)
                failed_expected[(label, u, code)] = allowed
                if code in allowed or code in accept:
                    tolerated.append((label, u, code))
                else:
                    if code == "429":
                        allow_fails.append(
                            f"listed tolerated URL returned HTTP 429 rate limit, not an expected code: url={u} expected_codes={allowed} actual=\"429\""
                        )
                    else:
                        allow_fails.append(
                            f"listed tolerated URL returned an unexpected HTTP code: url={u} expected_codes={allowed} actual=\"{code}\""
                        )
                    unexpected_failures.append((label, u, code))
            else:
                unexpected_failures.append((label, u, code))
    listed_blocked_urls = [e["url"] for e in blocked_list if isinstance(e, dict) and e.get("url")]
    observed_blocked = Counter(observed_blocked_entries)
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
    expected_tolerated = (allow.get("tolerated_failures") or {}).get("expected_count")
    observed_tolerated = sorted({u for _, u, _ in tolerated})
    if isinstance(expected_tolerated, int) and len(observed_tolerated) != expected_tolerated:
        notes.append(
            "tolerated_failures expected_count drift: "
            f"expected_count={expected_tolerated}, observed={len(observed_tolerated)} tolerated failure(s) "
            "(information only; tolerated URLs may answer or fail)"
        )
    return {
        "good": good, "blocked": blocked, "fails": fails, "docfails": docfails,
        "infos": infos, "allow_fails": allow_fails, "blocked_meta": blocked_meta,
        "failed_expected": failed_expected, "tolerated": tolerated,
        "accepted": accepted_hits,
        "unexpected_failures": unexpected_failures, "drifts": drifts,
        "retry_annotations": retry_annotations, "notes": notes,
    }


def print_report(report):
    for label, u, code in report["blocked"]:
        meta = report["blocked_meta"].get(u) or {}
        print(f"  BLOCKED (listed in data/link_allowlist.json; hand-checked {meta.get('last_hand_checked', 'missing')}): {label} -> {u} [{code}]")
    for label, u, code in report.get("accepted", []):
        meta = report["blocked_meta"].get(u) or {}
        print(
            f"  ACCEPTED (listed in data/link_allowlist.json accepted_codes; hand-checked {meta.get('last_hand_checked', 'missing')}): "
            f"{label} -> {u} [{code}]"
        )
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
    for label, u, code in report.get("tolerated", []):
        print(f"  info: tolerated failure: {label} -> {u} [{code}] (listed expected code; slow lane passes)")
    for meta in report.get("drifts", []):
        print(
            f"  DRIFT: {meta.get('label')} -> {meta.get('url')} fetch_time={meta.get('fetch_time')}s "
            f"http_code={meta.get('http_code')} retry_code={meta.get('retry_code')} retry_time={meta.get('retry_time')}s "
            "(network drift: direct sequential retry returned 200; not a data failure)"
        )
    for meta in report.get("retry_annotations", []):
        print(
            f"  RETRY: {meta.get('label')} -> {meta.get('url')} fetch_time={meta.get('fetch_time')}s "
            f"http_code={meta.get('http_code')} retry_code={meta.get('retry_code')} retry_time={meta.get('retry_time')}s"
        )
    for note in report.get("notes", []):
        print(f"  info: {note}")
    for msg in report["allow_fails"]:
        print(f"  ALLOWLIST FAIL [allowlist]: {msg}")


def slow_main():
    allow, allow_errors = load_allowlist()
    if allow_errors:
        for msg in allow_errors:
            print(f"  ALLOWLIST FAIL [allowlist]: {msg}")
        print(f"check_links.py: FAIL ({len(allow_errors)} allowlist problem(s); no links fetched)")
        return 1
    items = urls()
    fetched, retry_meta = fetch_batch(items)
    report = evaluate(items, fetched, allow, retry_meta=retry_meta)
    docfail_labels = {label for label, _u, _msg in report["docfails"]}
    for idx, (item, (code, _data)) in enumerate(zip(items, fetched)):
        flag = "  DOC MISMATCH" if item["label"] in docfail_labels else ""
        meta = retry_meta.get(idx)
        suffix = ""
        if meta:
            suffix = f"  fetch_time={meta['fetch_time']}s http_code={meta['http_code']} retry_code={meta['retry_code']}"
        print(f"{code}  {item['label']:<42} {item['url']}{flag}{suffix}")
    print()
    print(
        f"check_links.py: {len(report['good'])} OK, {len(report['blocked'])} known bot-blocked, "
        f"{len(report['fails'])} FAILED, {len(report['docfails'])} DOC MISMATCH, total {len(items)}"
    )
    print(
        f"check_links.py: unexpected failures {len(report['unexpected_failures'])}, "
        f"tolerated failures {len(report['tolerated'])}, network drift {len(report['drifts'])}"
    )
    print_report(report)
    return 1 if (report["unexpected_failures"] or report["docfails"] or report["allow_fails"]) else 0


def blocking():
    """Blocking lane: self-test and allowlist validation only, no network."""
    if self_test() != 0:
        return 1
    _allow, allow_errors = load_allowlist()
    if allow_errors:
        for msg in allow_errors:
            print(f"  ALLOWLIST FAIL [allowlist]: {msg}")
        print(f"check_links.py: FAIL blocking ({len(allow_errors)} allowlist problem(s); no links fetched)")
        return 1
    print("check_links.py: PASS blocking (self-test and allowlist validation only; no links fetched)")
    return 0


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    if "--blocking" in args:
        return blocking()
    if "--self-test" in args:
        return self_test()
    return slow_main()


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

    allow_tol = {
        "bot_blocked": {"expected_count": 0, "links": []},
        "tolerated_failures": {
            "expected_count": 1,
            "links": [{"url": "https://example.invalid/tol", "expected_codes": ["000", "403"]}],
        },
    }
    item_tol = {"label": "tolerated", "url": "https://example.invalid/tol", "row": None}
    answered = evaluate([item_tol], [("200", b"")], allow_tol)
    if answered["unexpected_failures"] or answered["allow_fails"]:
        print("FAIL check_links.py self-test: tolerated URL answering 200 must pass")
        return 1
    if not any("expected_count drift" in n for n in answered["notes"]):
        print("FAIL check_links.py self-test: expected_count drift must be reported as information")
        return 1
    failed_ok = evaluate([item_tol], [("000", b"")], allow_tol)
    if failed_ok["unexpected_failures"] or failed_ok["allow_fails"]:
        print("FAIL check_links.py self-test: tolerated URL failing with an expected code must pass")
        return 1
    failed_bad = evaluate([item_tol], [("500", b"")], allow_tol)
    if not failed_bad["unexpected_failures"]:
        print("FAIL check_links.py self-test: unexpected tolerated-failure code must count as an unexpected failure")
        return 1
    if not any("listed tolerated URL returned an unexpected HTTP code" in m for m in failed_bad["allow_fails"]):
        print("FAIL check_links.py self-test: unexpected tolerated-failure code must be named")
        return 1
    if classify_retry("000", "200") != "drift":
        print("FAIL check_links.py self-test: batch 000 retry 200 must classify as drift")
        return 1
    drift = evaluate(
        [{"label": "drift", "url": "https://example.invalid/drift", "row": None}],
        [("200", b"")],
        {"bot_blocked": {"expected_count": 0, "links": []}, "tolerated_failures": {"expected_count": 0, "links": []}},
        retry_meta={0: {"label": "drift", "url": "https://example.invalid/drift", "fetch_time": 1.0, "http_code": "000", "retry_code": "200", "retry_time": 0.5}},
    )
    if len(drift["drifts"]) != 1 or drift["unexpected_failures"] or not drift["retry_annotations"]:
        print("FAIL check_links.py self-test: batch 000 retry 200 drift must not be a data failure and must record retry evidence")
        return 1

    # accepted_codes: an intermittent-WAF entry may list more than one acceptable code.
    allow_acc = {
        "bot_blocked": {
            "expected_count": 1,
            "links": [{
                "url": "https://example.invalid/waf.pdf",
                "expected_codes": ["403"],
                "accepted_codes": ["200", "403", "418"],
            }],
        },
        "tolerated_failures": {"expected_count": 0, "links": []},
    }
    item_acc = {"label": "waf", "url": "https://example.invalid/waf.pdf", "row": None}
    for accepted_code in ("200", "403", "418"):
        rep = evaluate([item_acc], [(accepted_code, b"")], allow_acc)
        if rep["unexpected_failures"] or rep["allow_fails"]:
            print(f"FAIL check_links.py self-test: accepted_codes entry answering {accepted_code} must pass: {rep['allow_fails']}")
            return 1
    rep_bad = evaluate([item_acc], [("500", b"")], allow_acc)
    if not rep_bad["unexpected_failures"] or not rep_bad["allow_fails"]:
        print("FAIL check_links.py self-test: accepted_codes entry answering 500 must fail")
        return 1
    rep_timeout = evaluate([item_acc], [("000", b"")], allow_acc)
    if len(rep_timeout["unexpected_failures"]) != 1 or not rep_timeout["allow_fails"]:
        print("FAIL check_links.py self-test: observed 000 against accepted_codes 200/403/418 must give one unexpected failure")
        return 1
    for bad_code in ("000", "503", "429"):
        allow_unsafe = {
            "bot_blocked": {
                "expected_count": 1,
                "links": [{
                    "url": "https://example.invalid/waf.pdf",
                    "expected_codes": ["403"],
                    "accepted_codes": ["200", "403", "418", bad_code],
                }],
            },
            "tolerated_failures": {"expected_count": 0, "links": []},
        }
        rep_unsafe = evaluate([item_acc], [(bad_code, b"")], allow_unsafe)
        if len(rep_unsafe["unexpected_failures"]) != 1 or not rep_unsafe["allow_fails"]:
            print(f"FAIL check_links.py self-test: observed {bad_code} must give one unexpected failure even if listed in accepted_codes")
            return 1
    allow_two = {
        "bot_blocked": {
            "expected_count": 2,
            "links": [
                allow_acc["bot_blocked"]["links"][0],
                {"url": "https://example.invalid/other.pdf", "expected_codes": ["403"]},
            ],
        },
        "tolerated_failures": {"expected_count": 0, "links": []},
    }
    other_item = {"label": "other", "url": "https://example.invalid/other.pdf", "row": None}
    rep_same = evaluate([item_acc, other_item], [("200", b""), ("403", b"")], allow_two)
    if rep_same["unexpected_failures"] or rep_same["allow_fails"]:
        print(f"FAIL check_links.py self-test: accepted_codes entry plus expected 403 entry must pass: {rep_same['allow_fails']}")
        return 1
    swapped = {"label": "swapped", "url": "https://example.invalid/swapped.pdf", "row": None}
    rep_swapped = evaluate([item_acc, swapped], [("403", b""), ("403", b"")], allow_two)
    if not any("bot_blocked URL multiset" in m for m in rep_swapped["allow_fails"]):
        print("FAIL check_links.py self-test: a genuinely different URL set must still fail the bot_blocked multiset")
        return 1
    print("check_links.py: PASS self-test (timeout FAIL line prints 000, not the previous loop code; tolerated failures pass whether they fail or answer; expected_count drift is information; 000 to 200 retry is network drift; accepted_codes entries tolerate only SAFE_ACCEPTED_CODES 200/403/418 and count toward the bot_blocked multiset; an observed code outside that constant gives one unexpected failure even if listed in accepted_codes, while a different URL set still fails)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
