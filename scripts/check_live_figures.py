#!/usr/bin/env python3
"""Live figure check for the Evidence Ledger demo.

Starts the site locally, loads it in headless Chromium, clicks all 11 views and
collects every visible number with its view and label. Each rendered figure is
traced back to data/*.json through the rendering code in app.js: the script
serves an instrumented copy of app.js that records the source expression and
the data-backed values behind every number. The installed app.js is not changed.

The check fails when:
  * a visible number has no source in data/*.json,
  * a source value and the rendered value differ,
  * a hard-coded number in app.js or index.html appears on screen with no data.

It also checks two standing rules:
  * the owner line reads exactly "Max Le · Chicago, Illinois, USA",
  * the rendered page contains no phone number and no email address.

Ignored elements (names, section numbers, narrative constants) are listed in
this script with a one-line reason and printed as a count on success.

Run:  python3 scripts/check_live_figures.py
Requires Node with Playwright (headless Chromium) and acorn. If the npm packages
are missing, the script installs them once into ~/.cache/lizard-live-node.
"""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RUNNER_JS = r"""/* Scratch runner for scripts/check_live_figures.py. This file is embedded into the Python script. */
const fs = require("fs");
const path = require("path");
const http = require("http");
const acorn = require(process.env.LIVE_ACORN || "acorn");
const { chromium } = require(process.env.LIVE_PLAYWRIGHT || "playwright");

const ROOT = process.argv[2];
const VIEWS = ["changed", "dec-Enter", "dec-Hold", "dec-Add", "dec-Trim", "dec-Exit", "ledger", "contracts", "monday", "exceptions", "physical"];
const VIEW_NAMES = { changed: "What changed", "dec-Enter": "Decision view: Enter", "dec-Hold": "Decision view: Hold", "dec-Add": "Decision view: Add", "dec-Trim": "Decision view: Trim", "dec-Exit": "Decision view: Exit", ledger: "Evidence Ledger", contracts: "Thesis contracts", monday: "Monday pack", exceptions: "Daily exceptions", physical: "Physical Reality" };

function readJson(p) { return JSON.parse(fs.readFileSync(path.join(ROOT, p), "utf8")); }
const site = readJson("data/site.json");
const comp = readJson("data/companies.json");
const ev = readJson("data/evidence.json");
const assets = readJson("data/assets.geo.json");
const checks = readJson("data/physical_checks.json");
const DATA = { site, companies: comp.companies, evidence: ev, assets, checks };

const appSrc = fs.readFileSync(path.join(ROOT, "app.js"), "utf8");
const appAst = acorn.parse(appSrc, { ecmaVersion: 2022, locations: true });

/* ---------- scope names passed to every marker ---------- */
function collectNames(ast, src) {
  const declared = new Map();
  const fnNames = new Set();
  function addPat(p, opts) {
    if (!p) return;
    if (p.type === "Identifier") {
      if (!declared.has(p.name)) declared.set(p.name, []);
      declared.get(p.name).push(opts || {});
    } else if (p.type === "AssignmentPattern") addPat(p.left, opts);
    else if (p.type === "RestElement") addPat(p.argument, opts);
    else if (p.type === "ArrayPattern") p.elements.forEach((x) => addPat(x, opts));
    else if (p.type === "ObjectPattern") p.properties.forEach((pr) => addPat(pr.value || pr.argument, opts));
  }
  function isFnNode(n) { return n && (n.type === "ArrowFunctionExpression" || n.type === "FunctionExpression" || n.type === "FunctionDeclaration"); }
  let iifeBody = null;
  for (const n of ast.body) {
    if (n.type === "ExpressionStatement" && n.expression && n.expression.type === "CallExpression") {
      const c = n.expression.callee;
      if (c && c.type === "FunctionExpression" && c.body) iifeBody = c.body;
    }
  }
  const topNames = new Set();
  function walk(n, topLevel) {
    if (!n || typeof n !== "object") return;
    if (n.type === "VariableDeclaration") {
      for (const d of n.declarations) {
        if (d.id.type === "Identifier") {
          const opts = { top: topLevel, fnInit: isFnNode(d.init), line: d.loc.start.line };
          if (!declared.has(d.id.name)) declared.set(d.id.name, []);
          declared.get(d.id.name).push(opts);
          if (topLevel) topNames.add(d.id.name);
        } else addPat(d.id, { top: topLevel });
      }
    }
    if (n.type === "FunctionDeclaration") {
      if (n.id) { fnNames.add(n.id.name); if (topLevel) topNames.add(n.id.name); }
      n.params.forEach((p) => addPat(p, {}));
    }
    if (n.type === "FunctionExpression" || n.type === "ArrowFunctionExpression") {
      if (n.id) fnNames.add(n.id.name);
      n.params.forEach((p) => addPat(p, {}));
    }
    if (n.type === "CatchClause") addPat(n.param, {});
    for (const k in n) {
      if (["loc", "start", "end"].includes(k)) continue;
      const v = n[k];
      if (Array.isArray(v)) v.forEach((c) => walk(c, false));
      else if (v && typeof v.type === "string") walk(v, false);
    }
  }
  // top-level means directly inside the IIFE body function scope
  if (iifeBody) {
    iifeBody.body.forEach((st) => walk(st, true));
    if (iifeBody.params) iifeBody.params.forEach((p) => addPat(p, { top: true }));
  } else walk(ast, true);
  const excludeExtra = new Set(["h", "html", "obs", "assetBits", "linkRow", "st", "coords", "geoNote", "btn", "tabsHtml", "rest", "kv", "hash", "one"]);
  const names = [];
  for (const [name, opts] of declared) {
    if (excludeExtra.has(name)) continue;
    if (opts.some((o) => o.top || o.fnInit)) continue;
    if (fnNames.has(name)) continue;
    if (!/^[A-Za-z_$][\w$]*$/.test(name)) continue;
    names.push(name);
  }
  return names.sort();
}
const scopeNames = collectNames(appAst, appSrc);
const scopeLiteral = "{" + scopeNames.map((n) => `${n}:function(){return ${n};}`).join(",") + "}";

/* ---------- instrument app.js ---------- */
function instrument(src, ast) {
  const edits = [];
  const skipRanges = [];
  function hasTemplate(n) {
    if (!n || typeof n !== "object") return false;
    if (n.type === "TemplateLiteral") return true;
    for (const k in n) {
      if (["loc", "start", "end"].includes(k)) continue;
      const v = n[k];
      if (Array.isArray(v)) { if (v.some(hasTemplate)) return true; }
      else if (v && typeof v.type === "string" && hasTemplate(v)) return true;
    }
    return false;
  }
  function walk(n) {
    if (!n || typeof n !== "object") return;
    if (skipRanges.some(([a, b]) => n.start >= a && n.end <= b)) return;
    if (n.type === "TemplateLiteral") {
      let inTag = false;
      for (let i = 0; i < n.quasis.length; i++) {
        for (const ch of n.quasis[i].value.raw) { if (ch === "<") inTag = true; else if (ch === ">") inTag = false; }
        if (i < n.expressions.length) {
          const e = n.expressions[i];
          if (inTag) skipRanges.push([e.start, e.end]);
          else if (!hasTemplate(e)) {
            const text = src.slice(e.start, e.end);
            const exprKey = text.replace(/\s+/g, " ");
            edits.push({ start: e.start, end: e.end, repl: `__fig((${text}), ${JSON.stringify(exprKey)}, ${e.loc.start.line}, ${scopeLiteral})` });
          }
        }
      }
    }
    if (n.type === "AssignmentExpression" && n.left && n.left.type === "MemberExpression" && n.left.property && n.left.property.name === "textContent") {
      const objSrc = src.slice(n.left.object.start, n.left.object.end);
      if (objSrc.includes("asof-date") && n.right && n.right.type !== "TemplateLiteral") {
        const text = src.slice(n.right.start, n.right.end);
        edits.push({ start: n.right.start, end: n.right.end, repl: `__fig((${text}), ${JSON.stringify(text)}, ${n.right.loc.start.line}, {})` });
      }
    }
    for (const k in n) {
      if (["loc", "start", "end"].includes(k)) continue;
      const v = n[k];
      if (Array.isArray(v)) v.forEach(walk);
      else if (v && typeof v.type === "string") walk(v);
    }
  }
  walk(ast);
  edits.sort((a, b) => b.start - a.start);
  let out = src;
  for (const ed of edits) out = out.slice(0, ed.start) + ed.repl + out.slice(ed.end);
  out = out.replace(/\.textContent =/g, ".innerHTML =");
  const bootNeedle = "D = { site, companies: comp.companies, evidence: ev, assets, checks };";
  if (!out.includes(bootNeedle)) throw new Error("boot data assignment not found in app.js");
  out = out.replace(bootNeedle, bootNeedle + " window.__lizardData = D; window.__pathIndex = null; window.__idmap = null;");
  const helper = `
window.__figs = [];
window.__pathIndex = null;
window.__idmap = null;
function __ensureIndex() {
  var D = window.__lizardData;
  if (!D || window.__pathIndex) return;
  var wm = new WeakMap();
  function walk(v, segs) {
    if (!v || typeof v !== "object" || wm.has(v)) return;
    wm.set(v, segs);
    if (Array.isArray(v)) { v.forEach(function (x, i) { walk(x, segs.concat([i])); }); }
    else { Object.keys(v).forEach(function (k) { var c = v[k]; if (c && typeof c === "object") walk(c, segs.concat([k])); }); }
  }
  walk(D.site, ["site"]);
  walk(D.companies, ["companies"]);
  walk(D.evidence, ["evidence"]);
  walk(D.assets, ["assets"]);
  walk(D.checks, ["checks"]);
  var idmap = {};
  (D.evidence.rows || []).forEach(function (r, i) { idmap["row:" + r.id] = ["evidence", "rows", i]; });
  (D.companies || []).forEach(function (c, i) { idmap["company:" + c.id] = ["companies", i]; });
  ((D.assets || {}).assets || []).forEach(function (a, i) { idmap["asset:" + a.id] = ["assets", "assets", i]; });
  window.__pathIndex = wm;
  window.__idmap = idmap;
}
function __ann(v, depth) {
  if (v === undefined || v === null) return v;
  var t = typeof v;
  if (t === "string" || t === "number" || t === "boolean") return v;
  if (t === "function") return undefined;
  if (t !== "object") return undefined;
  __ensureIndex();
  if (window.__pathIndex.has(v)) return { k: "ref", p: window.__pathIndex.get(v) };
  if (Array.isArray(v)) {
    if ((depth || 0) > 3) return { k: "arr", v: [] };
    return { k: "arr", v: v.map(function (x) { return __ann(x, (depth || 0) + 1); }) };
  }
  if (typeof Set !== "undefined" && v instanceof Set) return { k: "set", v: Array.from(v).map(function (x) { return __ann(x, (depth || 0) + 1); }) };
  if (v.id && window.__idmap) {
    var ids = ["row:", "company:", "asset:"];
    for (var i = 0; i < ids.length; i++) {
      var p = window.__idmap[ids[i] + v.id];
      if (p) return { k: "row", p: p, score: Object.prototype.hasOwnProperty.call(v, "_score") };
    }
  }
  var vals = Object.values(v);
  if (vals.length && vals.every(function (x) { return typeof x === "number"; })) {
    var o = {};
    Object.keys(v).forEach(function (k) { o[k] = v[k]; });
    return { k: "counts", v: o };
  }
  return undefined;
}
window.__fig = function (v, expr, loc, getters) {
  var s = String(v == null ? "" : v);
  if (s.indexOf("<") !== -1 || !/[0-9]/.test(s)) return s;
  var scope = {};
  if (getters) {
    for (var name in getters) {
      try {
        var val = getters[name]();
        var a = __ann(val, 0);
        if (a !== undefined) {
          if (typeof a === "string" && a.length > 600) continue;
          scope[name] = a;
        }
      } catch (e) { /* name not in this lexical scope, or in temporal dead zone */ }
    }
  }
  var id = window.__figs.length;
  window.__figs.push({ expr: expr, loc: loc, value: s, scope: scope });
  return '<span class="__fig" data-fi="' + id + '">' + s + "</span>";
};
`;
  return helper + out;
}
const instrumented = instrument(appSrc, appAst);

/* ---------- static file server with instrumented app.js ---------- */
const MIME = { ".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8", ".json": "application/json; charset=utf-8" };
const server = http.createServer((req, res) => {
  try {
    const u = new URL(req.url, "http://127.0.0.1");
    let rel = decodeURIComponent(u.pathname);
    if (rel === "/") rel = "/index.html";
    if (rel === "/favicon.ico") { res.writeHead(204); res.end(); return; }
    if (rel === "/app.js") {
      res.writeHead(200, { "Content-Type": MIME[".js"] });
      res.end(instrumented);
      return;
    }
    const fp = path.resolve(ROOT, "." + rel);
    if (!fp.startsWith(path.resolve(ROOT))) { res.writeHead(403); res.end(); return; }
    if (!fs.existsSync(fp) || fs.statSync(fp).isDirectory()) { res.writeHead(404); res.end("not found"); return; }
    res.writeHead(200, { "Content-Type": MIME[path.extname(fp)] || "application/octet-stream" });
    res.end(fs.readFileSync(fp));
  } catch (e) { res.writeHead(500); res.end(String(e)); }
});

/* ---------- browser extraction ---------- */
async function extractView(page, view) {
  return await page.evaluate((view) => {
    const clean = (s) => String(s == null ? "" : s).replace(/\s+/g, " ").trim();
    const fmt = (s) => clean(s).slice(0, 180);
    const TOKEN_RE = /(?:\d{4}-\d{2}-\d{2}(?:T\d{2}:\d{2}:\d{2}Z)?)|(?:\+?\d[\d,]*(?:\.\d+)?%?)/g;
    const reg = window.__figs || [];
    function exprOf(marker) { return marker ? (reg[Number(marker.getAttribute("data-fi"))] || {}).expr || "" : ""; }
    function textBeforeIn(container, node, offset) {
      try {
        const r = document.createRange();
        r.setStart(container, 0);
        r.setEnd(node, offset);
        return r.toString();
      } catch (e) { return ""; }
    }
    function textAfterIn(container, node, offset) {
      try {
        const r = document.createRange();
        r.setStart(node, offset);
        r.setEnd(container, container.childNodes.length);
        return r.toString();
      } catch (e) { return ""; }
    }
    function nearestHeading(el, stop) {
      let cur = el;
      while (cur && cur !== stop && cur !== document.body) {
        let prev = cur.previousElementSibling;
        while (prev) {
          if (/^H[1-4]$/.test(prev.tagName) || prev.querySelector && prev.querySelector("h1,h2,h3,h4")) {
            const h = /^H[1-4]$/.test(prev.tagName) ? prev : prev.querySelector("h1,h2,h3,h4");
            if (h) return clean(h.textContent);
          }
          prev = prev.previousElementSibling;
        }
        cur = cur.parentElement;
      }
      return "";
    }
    function labelFor(el, token, fullText, matchStart, textNode) {
      const marker = el.closest("[data-fi]");
      const expr = exprOf(marker);
      const node = textNode || el;
      const header = el.closest(".asof");
      if (header) return { label: "Header / Data as of", assetName: "", around: clean(fullText) };
      const foot = el.closest("#foot-meta");
      if (foot) {
        const before = textBeforeIn(foot, node, matchStart);
        let lab = "Footer metadata";
        if (/Physical checks\s*:\s*$/.test(before)) lab = "Footer / Physical checks as of";
        else if (/Companies\s*:\s*$/.test(before)) lab = "Footer / Companies count";
        else if (/Evidence rows\s*:\s*$/.test(before)) lab = "Footer / Evidence rows count";
        return { label: lab, assetName: "", around: clean(fullText) };
      }
      if (el.closest(".pack-sec h2 .no") || el.closest(".no") && el.closest(".pack-sec h2")) {
        return { label: "Monday pack / Section number", assetName: "", around: clean(fullText), isSectionNo: true };
      }
      const stat = el.closest(".stat");
      if (stat) {
        const l = stat.querySelector(".l");
        const lab = l ? clean(l.textContent) : "stat";
        return { label: "Stat card / " + lab, assetName: "", around: clean(fullText) + " | " + lab, isStatLabel: !!l && !!el.closest(".l") };
      }
      const obsDiv = el.closest(".obs > div");
      if (obsDiv) {
        const asset = el.closest(".asset");
        const assetName = asset && asset.querySelector(".name") ? clean(asset.querySelector(".name").textContent) : "";
        const kEl = obsDiv.querySelector(".k");
        const key = (kEl ? clean(kEl.textContent) : "Observation").replace(/:$/, "");
        const divText = clean(obsDiv.textContent);
        let qual = "";
        if (/LATEST SCENE|CLEAREST SCENE/.test(key)) {
          if (/cloud/i.test(textBeforeIn(obsDiv, node, matchStart))) qual = "cloud cover";
          else if (/^(?:[\d.]+%?)$/.test(token)) qual = "cloud cover";
          else if (/^S2/i.test(fullText)) qual = "scene id";
          else qual = "date";
          if (/CLEAREST/.test(key) && /^[\d.]+$/.test(token) && !/%/.test(token) && !/^20\d\d-\d\d-\d\d$/.test(token)) qual = "cloud cover";
        } else if (/SCENES IN 90-DAY WINDOW/.test(key)) {
          if (expr.includes("scenes_under_30pct_cloud") || /^30%$/.test(token)) qual = "scenes with cloud cover under threshold";
        } else if (/^WINDOW/.test(key)) {
          const before = clean(textBeforeIn(obsDiv, node, matchStart));
          qual = /to\s*$/.test(before) ? "window end" : (/(?:WINDOW:\s*)$/.test(before) || before === clean(key + ":")) ? "window start" : "window date";
        } else if (/^POINT/.test(key)) {
          const before = clean(textBeforeIn(obsDiv, node, matchStart) + token);
          qual = /,/.test(before.slice(-8)) ? "point longitude" : "point latitude";
        }
        const label = assetName + " / " + key + (qual ? " / " + qual : "");
        return { label, assetName, key, qual, around: divText, before: clean(textBeforeIn(obsDiv, node, matchStart)), after: clean(textAfterIn(obsDiv, node, matchStart + token.length)) };
      }
      const tr = el.closest("tr");
      if (tr) {
        const table = tr.closest("table");
        const cell = el.closest("td,th");
        const idx = cell && cell.parentElement ? Array.from(cell.parentElement.children).indexOf(cell) : -1;
        let hdr = "";
        if (table && table.tHead && idx >= 0) {
          const ths = table.tHead.querySelectorAll("tr:last-child th");
          hdr = ths[idx] ? clean(ths[idx].textContent) : "";
        }
        let tableTitle = "";
        const sec = tr.closest(".pack-sec");
        if (sec) {
          const h2 = sec.querySelector("h2");
          const h3 = tr.closest("div") && tr.closest("div").previousElementSibling && tr.closest("div").previousElementSibling.tagName === "H3" ? tr.closest("div").previousElementSibling : null;
          tableTitle = h3 ? clean(h3.textContent) : (h2 ? clean(h2.textContent) : "");
        }
        if (!tableTitle) {
          const h = el.closest("#view").querySelector("h1");
          tableTitle = h ? clean(h.textContent) : nearestHeading(table, el.closest("#view"));
        }
        const co = tr.querySelector(".co");
        let rowKey = co ? clean(co.textContent) : (tr.querySelector("td") ? clean(tr.querySelector("td").textContent).slice(0, 50) : "");
        if (!rowKey) { const strong = tr.querySelector("td strong"); rowKey = strong ? clean(strong.textContent) : ""; }
        const label = "Table " + tableTitle + (hdr ? " / " + hdr : "") + (rowKey ? " / " + rowKey : "");
        const around = clean((cell ? cell.textContent : tr.textContent));
        return { label, assetName: tr.closest(".contract") ? "" : "", around };
      }
      const rc = el.closest(".rank-card");
      if (rc) {
        const co = rc.querySelector(".co");
        const company = co ? clean(co.textContent) : "";
        let field = "";
        if (el.closest(".rank-num")) field = "List rank number";
        else if (el.closest(".ev-title")) field = "Event title";
        else if (el.closest(".ev-sum")) field = "Summary";
        else if (el.closest(".ev-mag")) field = "MAGNITUDE";
        else if (el.closest(".mono")) field = "Date and as-of";
        else if (el.closest(".tick")) field = "Ticker, exchange and country";
        else if (el.closest("a")) field = "Source link"
        else if (/^rank\s/.test(clean(el.textContent))) field = "Rank score";
        else if (el.closest(".rank-head")) field = clean(el.textContent);
        else if (el.closest(".ev-foot")) field = expr;
        else field = "Event text";
        return { label: "Rank card " + company + " / " + field, assetName: "", around: clean(rc.textContent).slice(0, 260) };
      }
      const contract = el.closest(".contract");
      if (contract) {
        const h3s = contract.querySelectorAll("h3");
        const company = h3s[0] ? clean(h3s[0].textContent) : "";
        const ownH3 = el.closest("h3");
        let field = "";
        if (ownH3 && ownH3 === h3s[0]) field = "Company name";
        else if (ownH3) field = clean(ownH3.textContent).replace(/\d+/g, "#");
        else if (el.closest(".meta")) field = "Contract meta (" + (expr || "field") + ")";
        else if (el.closest(".thesis")) field = "Thesis";
        else if (el.closest("li")) field = "Kill criterion";
        else if (el.closest(".ev-link")) {
          if (el.closest(".d")) field = "Evidence link date";
          else if (expr.includes("s.label")) field = "Extra source label";
          else if (expr.includes("magnitude_text")) field = "Evidence link magnitude";
          else if (expr.includes("event_type")) field = "Evidence link event";
          else if (el.closest("a")) field = "Source link label";
          else field = "Evidence link text";
        } else if (el.closest(".kv")) {
          const kv = el.closest(".kv");
          const txt = clean(kv.textContent);
          if (/^Market cap:/.test(txt)) field = "Market cap";
          else if (/^Free float:/.test(txt)) field = "Free float";
          else if (/^Next review:/.test(txt)) field = "Next review";
          else if (/^Physical assets:/.test(txt)) field = "Physical assets / " + (expr || "value");
        } else field = clean(el.textContent) || expr;
        const kv = el.closest(".kv");
        let assetName = "";
        if (kv && /^Physical assets:/.test(clean(kv.textContent))) {
          const beforeText = clean(textBeforeIn(kv, node, matchStart));
          const m = beforeText.match(/(?:Physical assets:\s*|; )([^;:]+?):\s*free Sentinel-2 scenes available/);
          if (m) assetName = clean(m[1]);
          if (assetName) field = "Physical assets / " + assetName + " / window length (days)";
          else if (/in\s+\d+\s+days/.test(clean(fullText + (textAfterIn(kv, node, matchStart) || "")))) field = "Physical assets / scenes in window";
        }
        return { label: "Contract " + company + " / " + field, assetName, around: clean((el.closest(".kv") || el.closest(".ev-link") || el.closest("li") || el).textContent).slice(0, 240) };
      }
      const asset = el.closest(".asset");
      if (asset) {
        const nmEl = asset.querySelector(".name");
        const assetName = nmEl ? clean(nmEl.textContent) : "";
        let field = "";
        if (el.closest(".where")) field = "Company, ticker, type and location " + (expr ? "(" + expr + ")" : "");
        else if (el.closest(".small")) {
          const a = el.closest("a");
          if (a) field = "Asset source link label";
          else if (/Asset source:/.test(clean(el.parentElement.textContent))) field = "Asset source label";
          else if (expr.includes("matched")) field = "Geocoded place name";
          else field = "Asset note / " + (expr || "text");
        } else if (el.closest(".claim")) field = "Asset claim";
        else field = clean(el.textContent);
        return { label: "Asset " + assetName + " / " + field, assetName, around: clean((el.closest(".ob") || el.closest("div") || el).textContent).slice(0, 240) };
      }
      const h = el.closest("h1,h2,h3,h4");
      if (h && !el.closest("tr")) {
        const ht = clean(h.textContent);
        const before = clean(textBeforeIn(h, node, matchStart));
        return { label: "Heading / " + ht.replace(/\d+/g, "#"), assetName: "", around: ht };
      }
      const kv = el.closest(".kv");
      if (kv) {
        const txt = clean(kv.textContent);
        let field = "Key value";
        if (/^Market cap:/.test(txt)) field = "Market cap";
        else if (/^Free float:/.test(txt)) field = "Free float";
        else if (/^Next review:/.test(txt)) field = "Next review";
        return { label: "KV / " + field, assetName: "", around: txt.slice(0, 200) };
      }
      const sec = el.closest(".pack-sec");
      if (sec) {
        const h2 = sec.querySelector("h2");
        const title = h2 ? clean(h2.textContent) : "Monday pack";
        let sub = "";
        const h3 = el.closest("div") && el.closest("div").previousElementSibling && el.closest("div").previousElementSibling.tagName === "H3" ? el.closest("div").previousElementSibling : null;
        if (h3) sub = clean(h3.textContent);
        const before = clean(textBeforeIn(el.closest(".note, .small, td, p") || sec, node, matchStart));
        return { label: "Monday pack / " + title + (sub ? " / " + sub : ""), assetName: "", around: clean(fullText), before };
      }
      const subEl = el.closest(".sub");
      if (subEl) {
        const h1 = el.closest("#view").querySelector("h1");
        const before = clean(textBeforeIn(subEl, node, matchStart));
        return { label: (h1 ? clean(h1.textContent) + " / " : "") + "Subtitle / " + before.slice(-70), assetName: "", around: clean(fullText), before };
      }
      const note = el.closest(".note, .panel, .small, p, li");
      if (note) {
        const h1 = el.closest("#view") ? el.closest("#view").querySelector("h1") : null;
        const before = clean(textBeforeIn(note, node, matchStart));
        const after = clean(textAfterIn(note, node, matchStart + token.length));
        return { label: (h1 ? clean(h1.textContent) + " / " : "") + "Text / " + (before.slice(-70) || after.slice(0, 70)), assetName: "", around: clean(note.textContent).slice(0, 260), before, after };
      }
      const viewEl = el.closest("#view");
      const vh = viewEl ? viewEl.querySelector("h1") : null;
      return { label: (vh ? clean(vh.textContent) + " / " : "") + "Text / " + clean(fullText).slice(0, 90), assetName: "", around: clean(fullText) };
    }
    const out = [];
    const root = document.querySelector("#app");
    const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
    let node;
    while ((node = walker.nextNode())) {
      const txt = node.nodeValue;
      if (!txt || !/[0-9]/.test(txt)) continue;
      const el = node.parentElement;
      if (!el) continue;
      if (el.closest("#modal") || el.closest("script") || el.closest("style")) continue;
      if (el.getClientRects().length === 0) continue;
      const cs = getComputedStyle(el);
      if (cs.display === "none" || cs.visibility === "hidden") continue;
      TOKEN_RE.lastIndex = 0;
      let m;
      while ((m = TOKEN_RE.exec(txt))) {
        const token = m[0];
        const marker = el.closest("[data-fi]");
        const fi = marker ? Number(marker.getAttribute("data-fi")) : null;
        const info = labelFor(el, token, txt, m.index, node);
        const aroundRaw = txt.slice(Math.max(0, m.index - 14), Math.min(txt.length, m.index + token.length + 14));
        out.push({
          view,
          token,
          fi,
          label: info.label || "Unlabelled",
          assetName: info.assetName || "",
          isSectionNo: !!info.isSectionNo,
          expr: fi != null ? (reg[fi] || {}).expr || "" : "",
          markerValue: fi != null ? (reg[fi] || {}).value || "" : "",
          markerActual: fi != null && marker ? String(marker.textContent || "") : "",
          text: clean(txt).slice(0, 240),
          around: clean(aroundRaw),
          pageAround: clean((info.around || "").slice(0, 260)),
          before: clean(info.before || "").slice(-90),
          after: clean(info.after || "").slice(0, 90),
        });
      }
    }
    return out;
  }, view);
}

/* ---------- resolution against raw data ---------- */
function resolveSegs(segs) {
  let o = DATA;
  for (const s of segs) o = o[s];
  return o;
}
const rawByCountry = {};
const rawByLife = {};
const rawBySector = {};
for (const c of DATA.companies) {
  rawByCountry[c.country] = (rawByCountry[c.country] || 0) + 1;
  rawByLife[c.lifecycle] = (rawByLife[c.lifecycle] || 0) + 1;
  const sec = String(c.sector).split(/[,(]/)[0].trim();
  rawBySector[sec] = (rawBySector[sec] || 0) + 1;
}
function sameCounts(a, b) {
  const ka = Object.keys(a).sort(), kb = Object.keys(b).sort();
  if (ka.length !== kb.length) return false;
  for (let i = 0; i < ka.length; i++) if (ka[i] !== kb[i] || a[ka[i]] !== b[kb[i]]) return false;
  return true;
}
/* rankScore extracted from app.js source, not copied into this checker */
function extractRankScore() {
  let fnSrc = "", daySrc = "", parseSrc = "";
  for (const n of appAst.body) {
    if (n.type === "ExpressionStatement" && n.expression && n.expression.type === "CallExpression" && n.expression.callee && n.expression.callee.body) {
      for (const st of n.expression.callee.body.body) {
        if (st.type === "FunctionDeclaration" && st.id && st.id.name === "rankScore") fnSrc = appSrc.slice(st.start, st.end);
        if (st.type === "VariableDeclaration") for (const d of st.declarations) {
          if (d.id.name === "dayMs") daySrc = appSrc.slice(st.start, st.end);
          if (d.id.name === "parseDate") parseSrc = appSrc.slice(st.start, st.end);
        }
      }
    }
  }
  if (!fnSrc) return null;
  const factory = new Function("D", `${daySrc}\n${parseSrc}\n${fnSrc}\nreturn rankScore;`);
  return factory(DATA);
}
const rankScore = extractRankScore();
/* variable declaration map for tracing local derived numbers back to raw data */
const declarations = [];
(function collectDecls() {
  function walk(n) {
    if (!n || typeof n !== "object") return;
    if (n.type === "VariableDeclarator" && n.id && n.id.type === "Identifier" && n.init) {
      declarations.push({ name: n.id.name, line: n.loc.start.line, init: appSrc.slice(n.init.start, n.init.end) });
    }
    for (const k in n) {
      if (["loc", "start", "end"].includes(k)) continue;
      const v = n[k];
      if (Array.isArray(v)) v.forEach(walk);
      else if (v && typeof v.type === "string") walk(v);
    }
  }
  walk(appAst);
})();
function collectStringLeaves(v, out, depth) {
  if (depth > 8 || v == null) return;
  if (typeof v === "string") { out.push(v); return; }
  if (typeof v !== "object") return;
  if (Array.isArray(v)) { for (const x of v) collectStringLeaves(x, out, depth + 1); return; }
  for (const k of Object.keys(v)) collectStringLeaves(v[k], out, depth + 1);
}
const stringLeaves = [];
collectStringLeaves(DATA, stringLeaves, 0);
function valueInData(val) {
  if (typeof val !== "string" || !val) return false;
  for (const s of stringLeaves) if (s === val || s.includes(val)) return true;
  return false;
}
function helpers() {
  const company = (id) => DATA.companies.find((c) => c.id === id);
  const asset = (id) => DATA.assets.assets.find((a) => a.id === id);
  const check = (id) => (DATA.checks.assets || {})[id] || null;
  const esc = (x) => String(x == null ? "" : x);
  return { company, asset, check, esc };
}
function rawFromAnn(a) {
  if (a === null || a === undefined) return a;
  if (typeof a !== "object") return a;
  if (a.k === "ref") return resolveSegs(a.p);
  if (a.k === "row") {
    const raw = resolveSegs(a.p);
    const obj = Object.assign({}, raw);
    if (a.score) {
      if (!rankScore) throw new Error("rankScore function not found in app.js");
      obj._score = rankScore(Object.assign({}, raw));
    }
    return obj;
  }
  if (a.k === "arr") return a.v.map((x) => rawFromAnn(x));
  if (a.k === "set") return new Set(a.v.map((x) => rawFromAnn(x)));
  if (a.k === "counts") {
    if (sameCounts(a.v, rawByCountry)) return Object.assign({}, rawByCountry);
    if (sameCounts(a.v, rawByLife)) return Object.assign({}, rawByLife);
    if (sameCounts(a.v, rawBySector)) return Object.assign({}, rawBySector);
    throw new Error("derived count table " + JSON.stringify(a.v) + " matches neither country nor lifecycle counts in data/companies.json");
  }
  return undefined;
}
function buildRawScope(scope, marker) {
  const raw = {};
  const primitives = {};
  for (const k of Object.keys(scope || {})) {
    const a = scope[k];
    if (a !== null && typeof a === "object") raw[k] = rawFromAnn(a);
    else { raw[k] = a; primitives[k] = a; }
  }
  return { raw, primitives };
}
function traceLocal(name, line, rawScope) {
  const cands = declarations.filter((d) => d.name === name && d.line <= line).sort((a, b) => b.line - a.line);
  const h = helpers();
  for (const d of cands) {
    try {
      const keys = Object.keys(rawScope);
      const fn = new Function(...keys, "D", "esc", "company", "asset", "check", `return (${d.init});`);
      const v = fn(...keys.map((k) => rawScope[k]), DATA, h.esc, h.company, h.asset, h.check);
      if (v !== undefined && v !== null && (typeof v === "number" || typeof v === "string")) return String(v);
      if (Array.isArray(v) || (typeof v === "object" && v)) return null; // not a primitive declaration
    } catch (e) { /* try earlier declaration of the same name */ }
  }
  return null;
}
function resolveMarker(entry, actualText) {
  const expr = entry.expr;
  const loc = entry.loc;
  const actual = actualText != null ? actualText : entry.value;
  if (/String\(\s*(?:idx|i)\s*\+\s*1\s*\)/.test(expr)) return { ignored: true, reason: "list rank number computed from row index, not a data figure" };
  const { raw, primitives } = buildRawScope(entry.scope || {}, entry);
  const h = helpers();
  // A render expression must read at least one data-backed name. A literal or
  // non-data expression (for example __fig((5), "5", ...)) is a hard-coded number.
  (function () {
    const stripped = expr.replace(/"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|`(?:\\.|[^`\\])*`/g, " ");
    const ids = [];
    const rx = /(^|[^.\w$])([A-Za-z_$][\w$]*)/g;
    let m;
    while ((m = rx.exec(stripped))) ids.push(m[2]);
    const allowed = new Set(Object.keys(raw).concat(["D", "company", "asset", "check"]));
    if (!ids.some((x) => allowed.has(x))) {
      entry.__noData = true;
    }
  })();
  if (entry.__noData) return { ok: false, expected: "a value from data/*.json", actual, why: "render expression is a literal or has no data-backed name (hard-coded number)" };
  // primitive strings from arrow parameters or outer closures must exist in data
  for (const k of Object.keys(primitives)) {
    const v = primitives[k];
    if (typeof v === "string" && /[0-9]/.test(v) && !valueInData(v)) {
      return { ok: false, expected: "a value present in data/*.json", actual: v, why: `local value ${k} has no source in data` };
    }
  }
  // arrays/sets of plain strings that carry digits must exist in data too
  function checkPlainStrings(a, name) {
    if (!a || typeof a !== "object") return null;
    if (a.k === "arr" || a.k === "set") {
      for (const x of a.v) {
        if (typeof x === "string" && /[0-9]/.test(x) && !valueInData(x)) return `array value in ${name} has no source in data: ${x}`;
        if (x && typeof x === "object") { const e = checkPlainStrings(x, name); if (e) return e; }
      }
    }
    return null;
  }
  for (const k of Object.keys(entry.scope || {})) {
    const e = checkPlainStrings(entry.scope[k], k);
    if (e) return { ok: false, expected: "a value present in data/*.json", actual: e, why: e };
  }
  let expected;
  const bare = /^[A-Za-z_$][\w$]*$/.test(expr);
  if (bare && Object.prototype.hasOwnProperty.call(primitives, expr)) {
    const traced = traceLocal(expr, loc, raw);
    if (traced !== null) expected = traced;
    else if (typeof primitives[expr] === "string" && valueInData(primitives[expr])) expected = primitives[expr];
    else return { ok: false, expected: "a value computed from data/*.json", actual: String(primitives[expr]), why: `local value ${expr} is not traceable to data` };
  } else {
    try {
      const keys = Object.keys(raw);
      const fn = new Function(...keys, "D", "esc", "company", "asset", "check", `return (${expr});`);
      const v = fn(...keys.map((k) => raw[k]), DATA, h.esc, h.company, h.asset, h.check);
      if (v === undefined || v === null || (typeof v === "number" && !isFinite(v))) {
        return { ok: false, expected: "a value from data/*.json", actual, why: "expression did not resolve to a data value" };
      }
      expected = String(v);
    } catch (e) {
      return { ok: false, expected: "a value from data/*.json", actual, why: "cannot resolve expression against data: " + e.message };
    }
  }
  if (expected !== actual) return { ok: false, expected, actual, why: "rendered value differs from data" };
  return { ok: true, expected };
}

/* ---------- constants that are in app.js prose but tied to data/fields ---------- */
function dateSpanDays(assetName) {
  const a = DATA.assets.assets.find((x) => x.name === assetName);
  if (!a) return null;
  const ch = (DATA.checks.assets || {})[a.id];
  if (!ch || ch.status !== "checked" || !ch.stac) return null;
  const s = ch.stac.window_start, e = ch.stac.window_end;
  if (!s || !e) return null;
  return Math.round((new Date(e + "T00:00:00Z") - new Date(s + "T00:00:00Z")) / 86400000);
}
function methodNumber(re) {
  const m = String(DATA.checks.method || "").match(re);
  return m ? Number(m[1]) : null;
}

/* ---------- render in Chromium and resolve ---------- */
(async () => {
  await new Promise((res) => server.listen(0, "127.0.0.1", res));
  const port = server.address().port;
  const base = `http://127.0.0.1:${port}/`;
  const browser = await chromium.launch({ headless: true, executablePath: process.env.LIVE_CHROMIUM || undefined, args: ["--no-sandbox", "--disable-dev-shm-usage"] });
  const page = await browser.newPage({ viewport: { width: 1440, height: 1000 } });
  const pageErrors = [];
  page.on("pageerror", (e) => pageErrors.push(String(e)));
  page.on("console", (m) => { if (m.type() === "error") pageErrors.push(m.text()); });
  await page.goto(base, { waitUntil: "networkidle" });
  await page.waitForSelector("#tabs button");
  const allTokens = [];
  const viewsSeen = [];
  for (const v of VIEWS) {
    await page.click(`#tabs button[data-view="${v}"]`);
    await page.waitForTimeout(60);
    const tokens = await extractView(page, v);
    allTokens.push(...tokens);
    viewsSeen.push(v);
  }
  const registry = await page.evaluate(() => window.__figs || []);
  const rules = await page.evaluate(() => {
    const bodyText = document.body.innerText;
    const owner = (document.querySelector("#owner-line") || {}).textContent || "";
    const html = document.documentElement.outerHTML;
    return { bodyText, owner: owner.trim(), html };
  });
  await browser.close();
  server.close();

  const resolved = new Map();
  const actualByFi = new Map();
  for (const t of allTokens) if (t.fi != null && !actualByFi.has(t.fi)) actualByFi.set(t.fi, t.markerActual);
  function markerResult(fi) {
    if (resolved.has(fi)) return resolved.get(fi);
    const entry = registry[fi];
    let r;
    if (!entry) r = { ok: false, expected: "a rendered marker backed by data/*.json", actual: "missing marker", why: "marker was not recorded" };
    else r = resolveMarker(entry, actualByFi.get(fi));
    r.expr = entry ? entry.expr : "";
    r.loc = entry ? entry.loc : null;
    r.markerValue = entry ? entry.value : "";
    resolved.set(fi, r);
    return r;
  }
  const failures = [];
  const ignored = [];
  let matched = 0;
  for (const t of allTokens) {
    const where = `${VIEW_NAMES[t.view] || t.view} :: ${t.label}`;
    if (t.fi != null) {
      const r = markerResult(t.fi);
      if (r.ignored) { ignored.push({ rule: "List rank numbers", reason: r.reason, where, view: t.view }); continue; }
      if (r.ok) { matched++; continue; }
      failures.push({ kind: "figure", view: t.view, viewName: VIEW_NAMES[t.view] || t.view, label: t.label, expected: r.expected, actual: r.actual, why: r.why, expr: r.expr, loc: r.loc, token: t.token });
      continue;
    }
    // unmarked visible number: static text from app.js / index.html
    const around = t.around || "";
    const pageAround = t.pageAround || "";
    const context = [around, t.text, pageAround, t.before, t.after].join(" | ");
    // ignored list (short, explicit, printed as a count on success)
    if ((t.token === "2" && /(?:Sentinel-2|L2A)/.test(around + " " + t.text)) || (t.token === "28" && /P28/.test(around))) {
      ignored.push({ rule: "Name digits", reason: "digits inside a product or programme name (Sentinel-2, L2A, P28), not a figure", where, view: t.view }); continue;
    }
    if (t.isSectionNo) {
      ignored.push({ rule: "Section numbers", reason: "Monday pack section number 01 to 09, not a figure", where, view: t.view }); continue;
    }
    if (t.token === "0" && /Physical changes claimed/.test(context)) {
      ignored.push({ rule: "Zero physical changes statement", reason: "scope statement that change detection was not run, not a measured value (needs Max decision if a data field is wanted)", where, view: t.view }); continue;
    }
    if (/^30%?$/.test(t.token) && /under\s+30%/.test(context)) {
      ignored.push({ rule: "Cloud cover threshold", reason: "30 is the threshold in the data field name scenes_under_30pct_cloud, not a stored data value", where, view: t.view }); continue;
    }
    if (/^5$/.test(t.token) && /about\s+5\s+days/.test(context)) {
      ignored.push({ rule: "Revisit note", reason: "explanatory note on satellite revisit (about 5 days); no such value is stored in data/", where, view: t.view }); continue;
    }
    // sourced constants
    if (/650\s*m\b/.test(context) && t.token === "650") {
      const exp = methodNumber(/~?(\d+)\s*m\b/);
      if (exp != null && String(exp) === t.token) { matched++; continue; }
      failures.push({ kind: "constant", view: t.view, viewName: VIEW_NAMES[t.view], label: t.label, expected: exp == null ? "a radius in data/physical_checks.json method" : String(exp), actual: t.token, why: "method radius differs from data method text", token: t.token });
      continue;
    }
    if (/^90$/.test(t.token) && /90[\s-]*(?:day|DAYS)|last\s+90\s+days/i.test(context)) {
      let exp = null, src = "";
      if (t.assetName) { exp = dateSpanDays(t.assetName); src = "window dates for " + t.assetName; }
      if (exp == null) { exp = methodNumber(/last\s+(\d+)\s+days/i); src = "data/physical_checks.json method"; }
      if (exp != null && String(exp) === t.token) { matched++; continue; }
      failures.push({ kind: "constant", view: t.view, viewName: VIEW_NAMES[t.view], label: t.label, expected: exp == null ? "a window length from data/physical_checks.json" : String(exp), actual: t.token, why: "window length in app.js text differs from " + (src || "data"), token: t.token });
      continue;
    }
    failures.push({ kind: "unsourced", view: t.view, viewName: VIEW_NAMES[t.view], label: t.label, expected: "a value from data/*.json", actual: t.token, why: "visible number has no data source (hard-coded text in app.js or index.html)", token: t.token, context });
  }
  const ownerExpected = "Max Le \u00b7 Chicago, Illinois, USA";
  const ownerLine = {
    pass: rules.owner === ownerExpected,
    expected: ownerExpected,
    actual: rules.owner,
  };
  const EMAIL = /[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}/;
  const PHONE = /(?:\+\d{1,3}[\s.-]?)?(?:\(\d{2,4}\)[\s.-]?)?\d{3}[\s.-]\d{3}[\s.-]\d{4}\b/g;
  const PHONE_JPKR = /(?<!\d)(?:\+?81[\s-]?\d{1,4}[\s-]\d{1,4}[\s-]\d{3,4}|0\d{1,4}-\d{1,4}-\d{3,4}|0\d{1,4}\(\d{1,4}\)\d{3,4}|\+?82[\s-]?(?:0)?\d{1,2}[\s-]\d{3,4}[\s-]\d{4}|0\d{1,2}-\d{3,4}-\d{4})(?!\d)/g;
  const emailHits = [];
  const phoneHits = [];
  const bm = rules.bodyText.match(EMAIL);
  if (bm) emailHits.push(...bm);
  const hm = rules.html.match(/mailto:[^"'\s<]+/g);
  if (hm) emailHits.push(...hm);
  let pm;
  while ((pm = PHONE.exec(rules.bodyText))) phoneHits.push(pm[0]);
  while ((pm = PHONE_JPKR.exec(rules.bodyText))) phoneHits.push(pm[0]);
  const out = {
    viewsSeen,
    expectedViews: VIEWS,
    totalTokens: allTokens.length,
    matched,
    ignoredCount: ignored.length,
    ignoredRules: ignored.reduce((acc, x) => { const k = x.rule + " :: " + x.reason; acc[k] = (acc[k] || 0) + 1; return acc; }, {}),
    failures,
    ownerLine,
    phoneHits,
    emailHits,
    pageErrors,
    registryCount: registry.length,
  };
  process.stdout.write(JSON.stringify(out));
})().catch((e) => {
  try { server.close(); } catch (x) {}
  process.stderr.write("live runner failed: " + (e && e.stack || e) + "\n");
  process.exit(1);
});
"""


def find_module(dirs, name):
    for d in dirs:
        p = Path(d) / name
        if p.is_dir() and (p / "package.json").exists():
            return p
        if p.with_suffix(".js").exists():
            return p.with_suffix(".js")
    return None


def module_dirs():
    out = []
    for part in os.environ.get("NODE_PATH", "").split(os.pathsep):
        if part:
            out.append(part)
    out += [str(ROOT / "node_modules"),
            str(Path.home() / ".cache" / "lizard-demo-node" / "node_modules"),
            str(Path.home() / ".cache" / "lizard-live-node" / "node_modules")]
    return out


def ensure_modules():
    dirs = module_dirs()
    pw = find_module(dirs, "playwright")
    acorn = find_module(dirs, "acorn")
    if pw and acorn:
        return pw, acorn
    cache = Path.home() / ".cache" / "lizard-live-node"
    print(f"check_live_figures.py: installing playwright and acorn once into {cache}", flush=True)
    env = os.environ.copy()
    env["PLAYWRIGHT_SKIP_BROWSER_DOWNLOAD"] = "1"
    try:
        subprocess.run(
            ["npm", "install", "--prefix", str(cache), "--no-audit", "--no-fund", "playwright", "acorn"],
            capture_output=True, text=True, timeout=300, env=env,
        )
    except Exception as e:  # noqa: BLE001
        print(f"check_live_figures.py: FAIL install failed: {e}")
        return None, None
    dirs = [str(cache / "node_modules")] + module_dirs()
    return find_module(dirs, "playwright"), find_module(dirs, "acorn")


def find_chromium():
    env = os.environ.get("LIZARD_CHROMIUM")
    if env and Path(env).is_file():
        return env
    home_cache = Path(os.environ.get("PLAYWRIGHT_BROWSERS_PATH") or (Path.home() / ".cache" / "ms-playwright"))
    patterns = [
        "chromium-*/chrome-linux64/chrome",
        "chromium-*/chrome-linux/chrome",
        "chromium_headless_shell-*/chrome-headless-shell-linux64/chrome-headless-shell",
        "chromium_headless_shell-*/chrome-headless-shell-linux/chrome-headless-shell",
    ]
    found = []
    for pat in patterns:
        found.extend(home_cache.glob(pat))
    return str(sorted(found)[-1]) if found else ""


def build_env(pw, acorn):
    env = os.environ.copy()
    env["LIVE_PLAYWRIGHT"] = str(pw)
    env["LIVE_ACORN"] = str(acorn)
    chrome = find_chromium()
    if chrome:
        env["LIVE_CHROMIUM"] = chrome
    libs = [Path("/tmp/apt/sysroot/usr/lib/x86_64-linux-gnu"), Path("/tmp/apt/sysroot/lib/x86_64-linux-gnu")]
    libs = [str(p) for p in libs if p.is_dir()]
    if libs:
        old = env.get("LD_LIBRARY_PATH", "")
        env["LD_LIBRARY_PATH"] = os.pathsep.join(libs + ([old] if old else []))
    if Path("/tmp/fonts.conf").is_file():
        env["FONTCONFIG_FILE"] = "/tmp/fonts.conf"
    return env


def q(s, limit=180):
    s = str(s if s is not None else "").replace("\n", " ").replace("\r", " ").replace('"', "'")
    return s if len(s) <= limit else s[:limit - 3] + "..."


def main():
    pw, acorn = ensure_modules()
    if not pw or not acorn:
        print("check_live_figures.py: FAIL (Node packages playwright and acorn are not available)")
        return 1
    env = build_env(pw, acorn)
    with tempfile.TemporaryDirectory(prefix="lizard-live-") as tmp:
        runner = Path(tmp) / "live_runner.js"
        runner.write_text(RUNNER_JS, encoding="utf-8")
        try:
            r = subprocess.run(["node", str(runner), str(ROOT)], capture_output=True, text=True, env=env, timeout=240)
        except FileNotFoundError:
            print("check_live_figures.py: FAIL (node not found on PATH)")
            return 1
        except subprocess.TimeoutExpired:
            print("check_live_figures.py: FAIL (headless Chromium check timed out after 240 seconds)")
            return 1
    if r.returncode != 0 or not r.stdout.strip():
        tail = (r.stderr or r.stdout or "").strip().splitlines()
        msg = tail[-1] if tail else "no output"
        if "error while loading shared libraries" in (r.stderr or "") or "libnss" in (r.stderr or ""):
            msg += " (Chromium libraries missing; install Playwright system dependencies)"
        print(f"check_live_figures.py: FAIL (runner exit {r.returncode}: {msg[:400]})")
        return 1
    try:
        data = json.loads(r.stdout)
    except json.JSONDecodeError as e:
        print(f"check_live_figures.py: FAIL (cannot parse runner output: {e})")
        return 1

    failures = list(data.get("failures", []))
    owner = data.get("ownerLine", {})
    phone_hits = data.get("phoneHits", [])
    email_hits = data.get("emailHits", [])
    page_errors = data.get("pageErrors", [])
    views_seen = data.get("viewsSeen", [])
    expected_views = data.get("expectedViews", [])
    total = data.get("totalTokens", 0)
    matched = data.get("matched", 0)
    ignored = data.get("ignoredCount", 0)

    if views_seen != expected_views:
        missing = [v for v in expected_views if v not in views_seen]
        failures.append({
            "view": "all views", "viewName": "All views", "label": "Views clicked",
            "expected": f"{len(expected_views)} views", "actual": f"{len(views_seen)} views" + (f", missing {missing}" if missing else ""),
            "why": "not every view rendered in headless Chromium",
        })
    for err in page_errors:
        failures.append({
            "view": "page", "viewName": "Page console", "label": "Browser error",
            "expected": "no console or page errors", "actual": err, "why": "browser reported an error while rendering",
        })
    owner_ok = bool(owner.get("pass"))
    contact_ok = not phone_hits and not email_hits
    n_fail = len(failures) + (0 if owner_ok else 1) + (0 if contact_ok else 1)

    print(f"check_live_figures.py: {len(views_seen)} views loaded in headless Chromium; {total} visible numbers collected")
    for f in failures:
        print(f"  FAIL view=\"{q(f.get('viewName') or f.get('view'))}\" label=\"{q(f.get('label'))}\" expected=\"{q(f.get('expected'))}\" actual=\"{q(f.get('actual'))}\" - {q(f.get('why'), 200)}")
    if owner_ok:
        print("check_live_figures.py: owner line: PASS (reads exactly \"Max Le · Chicago, Illinois, USA\")")
    else:
        print(f"check_live_figures.py: owner line: FAIL (expected \"Max Le · Chicago, Illinois, USA\", actual \"{q(owner.get('actual'))}\")")
    if contact_ok:
        print("check_live_figures.py: contact rule: PASS (no phone number and no email address on the rendered page)")
    else:
        bits = []
        if phone_hits:
            bits.append("phone: " + ", ".join(sorted(set(phone_hits))))
        if email_hits:
            bits.append("email: " + ", ".join(sorted(set(email_hits))))
        print("check_live_figures.py: contact rule: FAIL (" + "; ".join(bits) + ")")
    rules = data.get("ignoredRules", {})
    print(f"check_live_figures.py: ignored elements: {ignored} ({len(rules)} rules)")
    for key, count in sorted(rules.items(), key=lambda kv: (-kv[1], kv[0])):
        if " :: " in key:
            name, reason = key.split(" :: ", 1)
        else:
            name, reason = key, ""
        print(f"  ignored {count:>3}: {name} - {reason}")
    if n_fail:
        print(f"check_live_figures.py: FAIL ({len(views_seen)} views, {matched} figures matched, {ignored} ignored elements, {n_fail} failures)")
        return 1
    print(f"check_live_figures.py: PASS ({len(views_seen)} views, {matched} figures matched, {ignored} ignored elements, 0 failures)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
