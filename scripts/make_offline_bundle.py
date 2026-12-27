#!/usr/bin/env python3
"""Build a single-file offline copy of Smallcap Codex.

Writes dist/smallcap-codex-offline.html with styles.css, app.js and all nine site
data files inlined (including provenance.json and provenance_build.json;
data/link_allowlist.json is check configuration and is not bundled). Opened
through file://, the page makes zero network requests.
The generated file stays out of git (dist/ is ignored).

Run:  python3 scripts/make_offline_bundle.py
"""
import base64
import json
import mimetypes
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEST = ROOT / "dist" / "smallcap-codex-offline.html"
DATA_FILES = [
    "data/site.json",
    "data/companies.json",
    "data/evidence.json",
    "data/assets.geo.json",
    "data/physical_checks.json",
    "data/ipo_pipeline.json",
    "data/freshness.json",
    "data/provenance.json",
    "data/provenance_build.json",
]

FETCH_SHIM = r"""(function () {
  "use strict";
  var cache = null;
  function getBundle() {
    if (!cache) cache = JSON.parse(document.getElementById("offline-data").textContent);
    return cache;
  }
  window.fetch = function (input) {
    var bundle = getBundle();
    var key = String(input).replace(/^\.\//, "");
    if (!Object.prototype.hasOwnProperty.call(bundle, key)) {
      return Promise.reject(new Error("offline bundle has no data file: " + key));
    }
    var value = bundle[key];
    return Promise.resolve({
      ok: true,
      status: 200,
      json: function () { return Promise.resolve(value); },
      text: function () { return Promise.resolve(JSON.stringify(value)); }
    });
  };
})();"""


def fail(msg):
    print(f"make_offline_bundle.py: FAIL ({msg})")
    sys.exit(1)


def escape_script(text):
    return re.sub(r"</(script)", r"<\/\1", text, flags=re.I)


def escape_style(text):
    return re.sub(r"</(style)", r"<\/\1", text, flags=re.I)


def inline_css(css, base):
    if re.search(r"@import\b", css, re.I):
        fail("styles.css uses @import; inline the imported rules first")

    def repl(m):
        raw = m.group(1).strip().strip('"\'')
        if raw.startswith("data:"):
            return m.group(0)
        if re.match(r"^(?:https?:)?//", raw, re.I):
            fail(f"styles.css references an external asset: {raw}")
        clean = raw.split("?", 1)[0].split("#", 1)[0]
        target = (base / clean).resolve()
        try:
            target.relative_to(base.resolve())
        except ValueError:
            fail(f"styles.css asset escapes the project folder: {raw}")
        if not target.is_file():
            fail(f"styles.css asset not found: {raw}")
        mime = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
        encoded = base64.b64encode(target.read_bytes()).decode("ascii")
        return f'url("data:{mime};base64,{encoded}")'

    return re.sub(r"url\(\s*([^)]+?)\s*\)", repl, css, flags=re.I)


def main():
    if DEST.exists():
        DEST.unlink()
    try:
        index = (ROOT / "index.html").read_text(encoding="utf-8")
        styles = inline_css((ROOT / "styles.css").read_text(encoding="utf-8"), ROOT)
        app = (ROOT / "app.js").read_text(encoding="utf-8")
        bundle = {}
        for rel in DATA_FILES:
            bundle[rel] = json.loads((ROOT / rel).read_text(encoding="utf-8"))
    except FileNotFoundError as e:
        fail(f"missing source file {e.filename}")

    data_text = json.dumps(bundle, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")

    link_re = re.compile(r'<link\b[^>]*\bhref=["\']styles\.css["\'][^>]*>', re.I)
    if len(link_re.findall(index)) != 1:
        fail("index.html must link styles.css exactly once")
    html = link_re.sub(lambda m: '<style id="offline-styles">\n' + escape_style(styles) + '\n</style>', index, count=1)

    script_re = re.compile(r'<script\b[^>]*\bsrc=["\']app\.js["\'][^>]*>\s*</script>', re.I)
    if len(script_re.findall(html)) != 1:
        fail("index.html must load app.js exactly once")
    replacement = (
        '<script id="offline-fetch-shim">\n' + FETCH_SHIM + '\n</script>\n'
        '<script id="offline-data" type="application/json">' + data_text + '</script>\n'
        '<script id="offline-app">\n' + escape_script(app) + '\n</script>'
    )
    html = script_re.sub(lambda m: replacement, html, count=1)

    if re.search(r"<script\b[^>]*\bsrc\s*=", html, re.I):
        fail("bundle still has an external script tag")
    if re.search(r"<link\b[^>]*\bhref\s*=", html, re.I):
        fail("bundle still has an external link tag")
    if re.search(r"""(?:src|href)\s*=\s*["']https?://""", html, re.I):
        fail("bundle has an http(s) src or href attribute")

    DEST.parent.mkdir(parents=True, exist_ok=True)
    tmp = DEST.with_name(DEST.name + ".tmp")
    tmp.write_text(html, encoding="utf-8", newline="\n")
    os.replace(tmp, DEST)
    size = DEST.stat().st_size
    print(
        f"make_offline_bundle.py: wrote {DEST.relative_to(ROOT)} ({size} bytes); "
        f"inlined styles.css, app.js and {len(DATA_FILES)} data files; no network assets"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
