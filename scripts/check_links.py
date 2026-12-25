#!/usr/bin/env python3
"""Online link check for every cited source in the published data.

For each URL in data/evidence.json (row source and extra sources), data/companies.json
and data/assets.geo.json:
  * fetch it with a browser-like user agent and require HTTP 200 (hosts known to block
    command-line clients with 403 are allowlisted and reported as blocked);
  * check that the linked document matches the row: the document date must be within
    7 days of the row date (or the extra source date) where a date is readable from
    the URL file name, PDF metadata, or an HTML page;
  * for HTML pages, at least one significant word of the cited title must appear;
  * for URL file names, a date in the file name must match the row date.

Run:  python3 scripts/check_links.py
Exit code 0 = every non-allowlisted URL returned HTTP 200 and no document mismatch.
"""
import datetime
import html as htmllib
import json
import re
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent.parent
BOT_BLOCKED = {"www.emarketstorage.it", "www.ft.com", "web.fisco.jp", "www.marketscreener.com"}
UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36"
STOP = {"press", "release", "company", "group", "update", "about", "their", "which", "share", "shares", "financial", "annual", "general", "meeting", "from", "with", "this", "that", "report"}
DATE_TOLERANCE_DAYS = 7


def urls():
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
    seen, uniq = set(), []
    for item in out:
        key = (item["url"], item.get("date"), item.get("title"))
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


def main():
    items = urls()
    fails, blocked, good, docfails, infos = [], [], [], [], []
    # Fetch concurrently; keep the original order for output and decisions.
    with ThreadPoolExecutor(max_workers=10) as pool:
        fetched = list(pool.map(lambda item: fetch(item["url"]), items))
    for item, (code, data) in zip(items, fetched):
        label, u = item["label"], item["url"]
        host = urlparse(u).netloc
        if code == "200":
            good.append((label, u))
            if item.get("row") is not None:
                for msg in doc_issues(item, data):
                    if "not a failure" in msg or "not detected" in msg:
                        infos.append((label, u, msg))
                    else:
                        docfails.append((label, u, msg))
        elif code in ("403", "429") and host in BOT_BLOCKED:
            blocked.append((label, u, code))
            # still run the URL file name check on blocked hosts
            for msg in doc_issues(item, b""):
                if "not a failure" not in msg and "not detected" not in msg:
                    docfails.append((label, u, msg))
        else:
            fails.append((label, u, code))
        flag = ""
        if any(f[0] == label for f in docfails):
            flag = "  DOC MISMATCH"
        print(f"{code}  {label:<42} {u}{flag}")
    print()
    print(f"check_links.py: {len(good)} OK, {len(blocked)} known bot-blocked, {len(fails)} FAILED, {len(docfails)} DOC MISMATCH, total {len(items)}")
    for label, u, code in blocked:
        print(f"  BLOCKED (browser-opened during research): {label} -> {u} [{code}]")
    for label, u, msg in fails:
        print(f"  FAIL: {label} -> {u} [{code}]")
    for label, u, msg in docfails:
        print(f"  DOC MISMATCH: {label} -> {u} [{msg}]")
    for label, u, msg in infos:
        print(f"  info: {label} -> {msg}")
    return 1 if (fails or docfails) else 0


if __name__ == "__main__":
    sys.exit(main())
