#!/usr/bin/env python3
"""Static site checks: local asset references, JS syntax, served smoke test.

Starts a local HTTP server on a free port, fetches the page and every data file,
and checks that the required views and labels are present. Exit 0 = pass.
"""
import json
import re
import socket
import subprocess
import sys
import threading
import urllib.request
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
errors, passed = [], []


def ok(m):
    passed.append(m)


def err(m):
    errors.append(m)


class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def main():
    html = (ROOT / "index.html").read_text(encoding="utf-8")
    js = (ROOT / "app.js").read_text(encoding="utf-8")

    for ref in re.findall(r'(?:src|href)="([^"#]+)"', html):
        if ref.startswith("http"):
            continue
        if not (ROOT / ref).exists():
            err(f"index.html references missing local file: {ref}")
    ok("index.html local references resolve")

    try:
        r = subprocess.run(["node", "--check", str(ROOT / "app.js")], capture_output=True, text=True)
        if r.returncode != 0:
            err(f"node --check app.js failed: {r.stderr.strip()[:300]}")
        else:
            ok("app.js passes node --check")
    except FileNotFoundError:
        err("node not found; cannot syntax-check app.js")

    try:
        r = subprocess.run([sys.executable, str(ROOT / "scripts" / "check_doc_numbers.py")], capture_output=True, text=True)
        if r.returncode != 0:
            detail = (r.stdout or r.stderr).strip().splitlines()
            err("check_doc_numbers.py failed: " + (detail[0] if detail else "no output"))
        else:
            ok("docs/WALKTHROUGH.md figures match the data files")
    except FileNotFoundError:
        err("cannot run scripts/check_doc_numbers.py")

    try:
        r = subprocess.run([sys.executable, str(ROOT / "scripts" / "check_build_commit.py"), "--check-only"], capture_output=True, text=True)
        if r.returncode != 0:
            detail = (r.stdout or r.stderr).strip().splitlines()
            err("check_build_commit.py failed: " + (detail[0] if detail else "no output"))
        else:
            ok("footer build commit matches the latest commit touching the served source files")
    except FileNotFoundError:
        err("cannot run scripts/check_build_commit.py")

    for d in ["Enter", "Hold", "Add", "Trim", "Exit"]:
        if f'key: "{d}"' not in js:
            err(f"app.js missing decision {d}")
    ok("five decision definitions present")
    for needle in ["viewFreshness", "viewChanged", "viewDecision", "viewLedger", "viewUniverse", "viewPipeline", "viewExited", "viewContracts", "viewMonday", "viewExceptions", "viewPhysical", "viewIpoPipeline", "What changed", "Daily exception list", "Monday review pack", "Universe", "Pipeline", "Exited", "Thesis contracts", "Physical Reality", "IPO pipeline", "Freshness"]:
        if needle not in js:
            err(f"app.js missing view marker: {needle}")
    ok("view functions present")

    if re.search(r'<script[^>]+src="https?://', html):
        err("index.html loads a remote script")
    else:
        ok("no remote scripts in index.html")

    port = free_port()
    handler = partial(Quiet, directory=str(ROOT))
    srv = ThreadingHTTPServer(("127.0.0.1", port), handler)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    base = f"http://127.0.0.1:{port}"
    try:
        def get(path):
            with urllib.request.urlopen(base + path, timeout=10) as r:
                return r.status, r.read().decode("utf-8")
        for path in ["/", "/app.js", "/styles.css", "/data/site.json", "/data/companies.json", "/data/evidence.json", "/data/assets.geo.json", "/data/physical_checks.json", "/data/ipo_pipeline.json", "/data/freshness.json"]:
            try:
                st, body = get(path)
                if st != 200:
                    err(f"GET {path} returned {st}")
                if path.endswith(".json"):
                    json.loads(body)
            except Exception as e:  # noqa: BLE001
                err(f"GET {path} failed: {e}")
        ok("served smoke test: page, script, style and 7 data files return 200 and parse")
        st, body = get("/")
        for label in ["Open-source research tool, not investment advice", "MIT licensed", "Max Le"]:
            if label.lower() not in body.lower():
                err(f"served page missing label: {label}")
        ok("served page contains disclaimer and owner name")
    finally:
        srv.shutdown()
        srv.server_close()

    print(f"check_site.py: {len(passed)} checks passed, {len(errors)} errors")
    for e in errors:
        print("  FAIL:", e)
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
