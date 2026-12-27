/* Scratch runner for scripts/check_live_figures.py. This file is embedded into the Python script. */
const fs = require("fs");
const path = require("path");
const http = require("http");
const acorn = require(process.env.LIVE_ACORN || "acorn");
const { chromium } = require(process.env.LIVE_PLAYWRIGHT || "playwright");

const ROOT = process.argv[2];
const OFFLINE_PATH = process.argv[3] || "";
const PROVENANCE_BOOTSTRAP = process.env.LIVE_PROVENANCE_BOOTSTRAP || "";
const DATA_FILES = ["data/site.json", "data/companies.json", "data/evidence.json", "data/assets.geo.json", "data/physical_checks.json", "data/ipo_pipeline.json", "data/freshness.json"];
const VIEWS = ["changed", "dec-Enter", "dec-Hold", "dec-Add", "dec-Trim", "dec-Exit", "ledger", "universe", "pipeline", "exited", "contracts", "monday", "exceptions", "physical", "ipo-pipeline", "freshness"];
const VIEW_NAMES = { changed: "What changed", "dec-Enter": "Decision view: Enter", "dec-Hold": "Decision view: Hold", "dec-Add": "Decision view: Add", "dec-Trim": "Decision view: Trim", "dec-Exit": "Decision view: Exit", ledger: "Evidence Ledger", universe: "Universe", pipeline: "Pipeline", exited: "Exited", "ledger-filtered-Enter": "Evidence Ledger (filtered Enter)", "ledger-filtered-country": "Evidence Ledger (filtered country)", "ledger-filtered-text": "Evidence Ledger (filtered text)", "ledger-filtered-decision-country": "Evidence Ledger (filtered decision and country)", "ledger-filtered-decision-text": "Evidence Ledger (filtered decision and text)", "ledger-filtered-country-text": "Evidence Ledger (filtered country and text)", "ledger-filtered-combined": "Evidence Ledger (filtered decision, country and text)", contracts: "Thesis contracts", monday: "Monday pack", exceptions: "Daily exceptions", physical: "Physical Reality", "ipo-pipeline": "IPO pipeline", freshness: "Freshness" };
const FILTER_STATES = [
  { name: "Enter", view: "ledger-filtered-Enter", decision: "Enter", country: "All", text: "" },
  { name: "country", view: "ledger-filtered-country", decision: "All", country: "India", text: "" },
  { name: "text", view: "ledger-filtered-text", decision: "All", country: "All", text: "Heidelberg" },
  { name: "decision-country", view: "ledger-filtered-decision-country", decision: "Enter", country: "Japan", text: "" },
  { name: "decision-text", view: "ledger-filtered-decision-text", decision: "Enter", country: "All", text: "buyback" },
  { name: "country-text", view: "ledger-filtered-country-text", decision: "All", country: "Japan", text: "zinc" },
  { name: "combined", view: "ledger-filtered-combined", decision: "Add", country: "India", text: "MOIL" },
];
function filterSlug(value) {
  return String(value == null ? "" : value).toLowerCase().replace(/&/g, " and ").replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "");
}
function expectedFilterField(filters, visibleRowIds) {
  const d = (filters && filters.decision) || "All";
  const c = (filters && filters.country) || "All";
  const hasText = Boolean(String((filters && filters.text) || "").trim());
  if (d === "All" && c === "All" && !hasText) return "rows.visible.length";
  if (d !== "All" && c === "All" && !hasText) return `rows.decisions.${d}.length`;
  const parts = ["rows", "filters"];
  if (d !== "All") parts.push("decision", d);
  if (c !== "All") parts.push("country", filterSlug(c));
  if (hasText) {
    const ids = Array.from(new Set(visibleRowIds || [])).sort().map((id) => String(id).toLowerCase());
    parts.push("text", ids.length ? ids.join("-") : "none");
  }
  parts.push("length");
  return parts.join(".");
}

function readJson(p) { return JSON.parse(fs.readFileSync(path.join(ROOT, p), "utf8")); }
function extractTagged(html, id, tag) {
  const rx = new RegExp("<" + tag + "[^>]*\\bid=[\"']" + id + "[\"'][^>]*>([\\s\\S]*?)<\\/" + tag + ">", "i");
  const m = html.match(rx);
  if (!m) throw new Error("offline bundle missing <" + tag + " id=\"" + id + "\">");
  return m[1];
}
function deepDiff(a, b, p, out) {
  if (out.length >= 40) return;
  if (a === b) return;
  const ao = a !== null && typeof a === "object";
  const bo = b !== null && typeof b === "object";
  if (!ao || !bo) {
    if (JSON.stringify(a) !== JSON.stringify(b)) out.push({ path: p, expected: a, actual: b });
    return;
  }
  const aa = Array.isArray(a), ba = Array.isArray(b);
  if (aa !== ba) { out.push({ path: p, expected: a, actual: b }); return; }
  if (aa) {
    if (a.length !== b.length) out.push({ path: p + ".length", expected: a.length, actual: b.length });
    const n = Math.min(a.length, b.length);
    for (let i = 0; i < n; i++) deepDiff(a[i], b[i], p + "[" + i + "]", out);
    return;
  }
  const keys = Array.from(new Set(Object.keys(a).concat(Object.keys(b)))).sort();
  for (const k of keys) {
    if (!(k in a)) { out.push({ path: p + "." + k, expected: "(missing in data/*.json)", actual: b[k] }); continue; }
    if (!(k in b)) { out.push({ path: p + "." + k, expected: a[k], actual: "(missing in bundle)" }); continue; }
    deepDiff(a[k], b[k], p + "." + k, out);
  }
}
const canonicalBundle = {};
for (const key of DATA_FILES) canonicalBundle[key] = readJson(key);
let bundle = canonicalBundle;
let offlineHtml = "";
let appSrc;
if (OFFLINE_PATH) {
  offlineHtml = fs.readFileSync(OFFLINE_PATH, "utf8");
  bundle = JSON.parse(extractTagged(offlineHtml, "offline-data", "script"));
  for (const key of DATA_FILES) if (!Object.prototype.hasOwnProperty.call(bundle, key)) throw new Error("offline bundle missing data file " + key);
  appSrc = extractTagged(offlineHtml, "offline-app", "script");
  appSrc = appSrc.replace(/<\\\/script/gi, "</script");
} else {
  appSrc = fs.readFileSync(path.join(ROOT, "app.js"), "utf8");
}
const DATA = {
  site: bundle["data/site.json"],
  companies: bundle["data/companies.json"].companies,
  evidence: bundle["data/evidence.json"],
  assets: bundle["data/assets.geo.json"],
  checks: bundle["data/physical_checks.json"],
  ipo: bundle["data/ipo_pipeline.json"],
  freshness: bundle["data/freshness.json"],
};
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
  const excludeExtra = new Set(["h", "html", "obs", "assetBits", "linkRow", "st", "coords", "geoNote", "pointHtml", "matchedHtml", "btn", "tabsHtml", "rest", "kv", "hash", "one", "checkedCount", "commit", "companies", "companyId", "companyIds", "hits", "link", "list", "listed", "local", "pipelineCount", "query", "sf", "si", "sr", "ss", "ticker", "w"]);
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
const scopeLiteral = "{" + scopeNames.map((n) => `${n}:function(){return typeof ${n}==="undefined"?undefined:${n};}`).join(",") + "}";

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
  const bootNeedle = 'D = { site, companies: comp.companies, evidence: ev, assets, checks, ipo: ipoRaw || { as_of: "", note: "", rows: [] }, provenance: prov || null, provenanceBuild: build || null };';
  if (!out.includes(bootNeedle)) throw new Error("boot data assignment not found in app.js");
  out = out.replace(bootNeedle, bootNeedle + " window.__smallcapData = D; window.__pathIndex = null; window.__idmap = null;");
  const helper = `
window.__figs = [];
window.__pathIndex = null;
window.__idmap = null;
function __ensureIndex() {
  var D = window.__smallcapData;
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
  walk(D.ipo, ["ipo"]);
  walk(D.freshness, ["freshness"]);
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
let offlineInstrumentedHtml = "";
if (OFFLINE_PATH) {
  const rx = /<script[^>]*\bid=["']offline-app["'][^>]*>[\s\S]*?<\/script>/i;
  if (!rx.test(offlineHtml)) throw new Error("offline-app script tag not found in offline bundle");
  offlineInstrumentedHtml = offlineHtml.replace(rx, () => '<script id="offline-app">' + instrumented + '</script>');
}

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
    if (rel === "/data/provenance.json" && PROVENANCE_BOOTSTRAP) {
      res.writeHead(200, { "Content-Type": MIME[".json"] });
      res.end(fs.readFileSync(PROVENANCE_BOOTSTRAP));
      return;
    }
    const fp = path.resolve(ROOT, "." + rel);
    if (!fp.startsWith(path.resolve(ROOT))) { res.writeHead(403); res.end(); return; }
    if (!fs.existsSync(fp) || fs.statSync(fp).isDirectory()) { res.writeHead(404); res.end("not found"); return; }
    res.writeHead(200, { "Content-Type": MIME[path.extname(fp)] || "application/octet-stream" });
    res.end(fs.readFileSync(fp));
  } catch (e) { res.writeHead(500); res.end(String(e)); }
});

/* Browser-side extraction lives in scripts/live_figures_extract.js. */
const extractView = require(process.env.LIVE_EXTRACT || "./live_figures_extract.js");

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

/* ---------- ordered string-field bindings ---------- */
function resolveFieldPath(doc, fieldPath) {
  if (!fieldPath || typeof fieldPath !== "string") return undefined;
  let cur = doc;
  for (const seg of fieldPath.split(".")) {
    const m = seg.match(/^([^\[\]]+)((?:\[\d+\])*)$/);
    if (!m) return undefined;
    if (cur === null || typeof cur !== "object" || !(m[1] in cur)) return undefined;
    cur = cur[m[1]];
    for (const mm of m[2].matchAll(/\[(\d+)\]/g)) {
      const idx = Number(mm[1]);
      if (!Array.isArray(cur) || idx < 0 || idx >= cur.length) return undefined;
      cur = cur[idx];
    }
  }
  return cur;
}
function tokenizeText(text) {
  const rx = /(?:\d{4}-\d{2}-\d{2}(?:T\d{2}:\d{2}:\d{2}Z)?)|(?:(?<![\w%.])-\d[\d,]*(?:\.\d+)?%?|\+?\d[\d,]*(?:\.\d+)?%?)/g;
  const out = [];
  let m;
  while ((m = rx.exec(String(text == null ? "" : text)))) out.push(m[0]);
  return out;
}
async function collectStringBindings(page, viewName) {
  return await page.evaluate((viewName) => {
    const clean = (s) => String(s == null ? "" : s).replace(/\s+/g, " ").trim();
    const tokenize = (text) => {
      const rx = /(?:\d{4}-\d{2}-\d{2}(?:T\d{2}:\d{2}:\d{2}Z)?)|(?:(?<![\w%.])-\d[\d,]*(?:\.\d+)?%?|\+?\d[\d,]*(?:\.\d+)?%?)/g;
      const out = [];
      let m;
      const s = String(text == null ? "" : text);
      while ((m = rx.exec(s))) out.push(m[0]);
      return out;
    };
    const out = [];
    document.querySelectorAll("#app [data-pf][data-pd]").forEach((el) => {
      if (el.closest("#modal,script,style,.pv")) return;
      if (el.getClientRects().length === 0) return;
      const cs = getComputedStyle(el);
      if (cs.display === "none" || cs.visibility === "hidden") return;
      const nested = Array.from(el.querySelectorAll("[data-pf][data-pd]")).some((d) => !d.classList.contains("pv"));
      if (nested) return;
      const text = clean(el.textContent);
      if (!text) return;
      const tokens = tokenize(text);
      out.push({ view: viewName, file: el.getAttribute("data-pf") || "", field: el.getAttribute("data-pd") || "", tokens, text });
    });
    return out;
  }, viewName);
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
function escapeRegExp(s) {
  return String(s).replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

/* ---------- render in Chromium and resolve ---------- */
(async () => {
  let base;
  let offlineTempDir = "";
  if (OFFLINE_PATH) {
    offlineTempDir = fs.mkdtempSync(path.join(require("os").tmpdir(), "smallcap-codex-offline-audit-"));
    const tmpHtml = path.join(offlineTempDir, "smallcap-codex-offline.html");
    fs.writeFileSync(tmpHtml, offlineInstrumentedHtml, "utf8");
    base = require("url").pathToFileURL(tmpHtml).href;
  } else {
    await new Promise((res) => server.listen(0, "127.0.0.1", res));
    const port = server.address().port;
    base = `http://127.0.0.1:${port}/`;
  }
  const browser = await chromium.launch({ headless: true, executablePath: process.env.LIVE_CHROMIUM || undefined, args: ["--no-sandbox", "--disable-dev-shm-usage"] });
  const page = await browser.newPage({ viewport: { width: 1440, height: 1000 } });
  const pageErrors = [];
  const requestUrls = [];
  const failedRequests = [];
  page.on("request", (req) => requestUrls.push(req.url()));
  page.on("requestfailed", (req) => failedRequests.push(req.url() + " :: " + ((req.failure() && req.failure().errorText) || "failed")));
  page.on("pageerror", (e) => pageErrors.push(String(e)));
  page.on("console", (m) => { if (m.type() === "error") pageErrors.push(m.text()); });
  await page.goto(base, { waitUntil: "networkidle" });
  await page.waitForSelector("#tabs button");
  const allTokens = [];
  const allBindings = [];
  const viewsSeen = [];
  const sentenceCandidates = [];
  let sentencesChecked = 0;
  const contactSamples = [];
  let contractCards = [];
  let assetSceneLines = {};
  for (const v of VIEWS) {
    await page.click(`#tabs button[data-view="${v}"]`);
    await page.waitForTimeout(60);
    const tokens = await extractView(page, v);
    allTokens.push(...tokens);
    allBindings.push(...(await collectStringBindings(page, v)));
    viewsSeen.push(v);
    const sentenceScan = await page.evaluate(() => {
      const clean = (s) => String(s == null ? "" : s).replace(/\s+/g, " ").trim();
      let total = 0;
      const out = [];
      const seen = new Set();
      const scanned = new Set();
      const root = document.querySelector("#view");
      if (!root) return { total: 0, candidates: out };
      const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
      let node;
      while ((node = walker.nextNode())) {
        const el = node.parentElement;
        if (!el || el.closest("script,style") || el.getClientRects().length === 0) continue;
        const cs = getComputedStyle(el);
        if (cs.display === "none" || cs.visibility === "hidden") continue;
        if (!/[0-9]/.test(node.nodeValue || "")) continue;
        const evLink = el.closest(".ev-link");
        let block = el;
        let label = "Text";
        if (evLink) {
          block = Array.from(evLink.children).find((x) => x.tagName === "SPAN" && !x.classList.contains("d") && !x.classList.contains("chip")) || evLink;
          const contract = evLink.closest(".contract");
          const h3 = contract ? contract.querySelector("h3") : null;
          label = "Thesis contracts / " + (h3 ? clean(h3.textContent) : "contract") + " / Evidence link text";
        } else if (el.closest(".ev-mag")) {
          block = el.closest(".ev-mag");
          const rc = block.closest(".rank-card");
          const co = rc ? rc.querySelector(".co") : null;
          label = (co ? "Rank card " + clean(co.textContent) : "Rank card") + " / MAGNITUDE";
        } else if (el.closest(".obs > div")) {
          block = el.closest(".obs > div");
          const asset = block.closest(".asset");
          const nm = asset ? asset.querySelector(".name") : null;
          label = "Physical Reality / " + (nm ? clean(nm.textContent) : "asset") + " / Observation";
        } else if (el.closest(".kv")) {
          block = el.closest(".kv");
          const contract = block.closest(".contract");
          const h3 = contract ? contract.querySelector("h3") : null;
          label = "Thesis contracts / " + (h3 ? clean(h3.textContent) : "contract") + " / Key value";
        } else if (el.closest("td")) {
          block = el.closest("td");
        } else if (el.closest("li")) {
          block = el.closest("li");
        } else if (el.closest(".note")) {
          block = el.closest(".note");
        } else if (el.closest(".stat")) {
          block = el.closest(".stat");
        } else if (el.closest(".small")) {
          block = el.closest(".small");
        }
        if (scanned.has(block)) continue;
        scanned.add(block);
        const raw = clean(block.textContent);
        if (!raw || raw.length > 800) continue;
        for (const piece of raw.split(/(?<![Nn]o\.)(?<=[.!?])\s+/)) {
          const s = piece.trim();
          if (!s || !/[0-9]/.test(s)) continue;
          total++;
          const endsDigitPeriod = /[\d,]\.$/.test(s);
          const danglingOp = /[=+\-*/×÷<>~≈(]\s*\.?$/.test(s);
          if (!endsDigitPeriod && !danglingOp) continue;
          const key = label + " :: " + s;
          if (seen.has(key)) continue;
          seen.add(key);
          out.push({ text: s.slice(0, 320), label, kind: endsDigitPeriod ? "decimal" : "operator" });
        }
      }
      return { total, candidates: out };
    });
    sentencesChecked += sentenceScan.total;
    for (const s of sentenceScan.candidates) sentenceCandidates.push(Object.assign({ view: v }, s));
    const contact = await page.evaluate(() => {
      const text = document.body ? document.body.innerText : "";
      const links = Array.from(document.querySelectorAll("a[href]")).map((a) => a.getAttribute("href") || "").filter((h) => /^(?:tel|mailto):/i.test(h));
      return { text, links };
    });
    contactSamples.push({ view: v, text: contact.text, links: contact.links });
    if (v === "contracts") {
      contractCards = await page.evaluate(() => {
        const clean = (s) => String(s == null ? "" : s).replace(/\s+/g, " ").trim();
        const visible = (el) => {
          if (!el || el.nodeType !== 1) return false;
          const cs = getComputedStyle(el);
          if (cs.display === "none" || cs.visibility === "hidden" || Number(cs.opacity) === 0) return false;
          if (!el.getClientRects().length) return false;
          const r = el.getBoundingClientRect();
          return r.width > 0 && r.height > 0;
        };
        const visibleText = (el) => {
          if (!el || !visible(el)) return "";
          const walker = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
          const parts = [];
          let node;
          while ((node = walker.nextNode())) {
            const parent = node.parentElement;
            if (!parent || !visible(parent)) continue;
            parts.push(node.nodeValue || "");
          }
          return clean(parts.join(""));
        };
        return Array.from(document.querySelectorAll("#view .contract")).map((card) => {
          const h3 = card.querySelector("h3");
          const kv = Array.from(card.querySelectorAll(".kv > span")).filter(visible).map(visibleText);
          return {
            name: h3 ? clean(h3.textContent) : "",
            marketCap: kv.find((t) => /^Market cap:/.test(t)) || "",
            freeFloat: kv.find((t) => /^Free float:/.test(t)) || "",
            physicalAssets: kv.find((t) => /^Physical assets:/.test(t)) || "",
            derivedLabels: Array.from(card.querySelectorAll(".kv .derived-label")).filter(visible).map(visibleText),
          };
        });
      });
    }
    if (v === "physical") {
      assetSceneLines = await page.evaluate(() => {
        const clean = (s) => String(s == null ? "" : s).replace(/\s+/g, " ").trim();
        const out = {};
        document.querySelectorAll("#view .asset").forEach((card) => {
          const nm = card.querySelector(".name");
          const line = Array.from(card.querySelectorAll(".obs > div")).map((d) => clean(d.textContent)).find((t) => /^SCENES IN 90-DAY WINDOW:/.test(t)) || "";
          if (nm) out[clean(nm.textContent)] = line;
        });
        return out;
      });
    }
  }
  /* ---------- drive every ledger filter state and click its count ---------- */
  const filteredStates = [];
  for (const st of FILTER_STATES) {
    await page.click(`#tabs button[data-view="ledger"]`);
    await page.waitForTimeout(40);
    await page.fill("#f-text", "");
    await page.selectOption("#f-dec", st.decision);
    await page.selectOption("#f-country", st.country);
    if (st.text) await page.fill("#f-text", st.text);
    await page.waitForTimeout(100);
    const stateTokens = await extractView(page, st.view);
    allTokens.push(...stateTokens);
    allBindings.push(...(await collectStringBindings(page, st.view)));
    const fs = await page.evaluate(({ st }) => {
      const clean = (s) => String(s == null ? "" : s).replace(/\s+/g, " ").trim();
      const strong = document.querySelector("#view .filters .small strong");
      const ids = Array.from(document.querySelectorAll("#view tbody tr[data-row]")).map((tr) => tr.getAttribute("data-row")).filter(Boolean).sort();
      const out = {
        name: st.name, filters: { decision: st.decision, country: st.country, text: st.text },
        shown: strong ? clean(strong.textContent) : "",
        rowCount: document.querySelectorAll("#view tbody tr").length,
        visibleRowIds: ids,
        hasStamp: false, field: "", provId: "", modalHidden: true, modalText: "",
        recordFound: false, recordValue: "", recordField: "",
      };
      if (!strong) return out;
      const pv = strong.querySelector(".pv[data-prov]");
      if (!pv) return out;
      out.hasStamp = true;
      out.field = pv.getAttribute("data-field") || "";
      out.provId = pv.getAttribute("data-prov") || "";
      const Dx = window.__smallcapData;
      const rec = (Dx && Dx.provenance && Dx.provenance.figures) ? Dx.provenance.figures[out.provId] : null;
      if (rec && typeof rec === "object") {
        out.recordFound = rec.id === out.provId;
        out.recordValue = String(rec.value == null ? "" : rec.value);
        out.recordField = String(rec.field || "");
      }
      return out;
    }, { st });
    if (fs.hasStamp) {
      await page.click("#view .filters .small strong .pv");
      await page.waitForTimeout(60);
      const modal = await page.evaluate(() => {
        const m = document.querySelector("#modal");
        const body = document.querySelector("#modal-body");
        return {
          hidden: m ? m.hidden : true,
          text: body ? String(body.innerText || body.textContent || "").replace(/\s+/g, " ").trim() : "",
        };
      });
      fs.modalHidden = modal.hidden;
      fs.modalText = modal.text;
      await page.evaluate(() => { const m = document.querySelector("#modal"); if (m) m.hidden = true; });
    }
    fs.view = st.view;
    fs.viewName = VIEW_NAMES[st.view] || st.view;
    filteredStates.push(fs);
  }
  const filteredLedger = filteredStates[0] || null;
  const registry = await page.evaluate(() => window.__figs || []);
  const rules = await page.evaluate(() => {
    const bodyText = document.body.innerText;
    const owner = (document.querySelector("#owner-line") || {}).textContent || "";
    const html = document.documentElement.outerHTML;
    const resources = performance.getEntriesByType("resource").map((e) => e.name);
    return { bodyText, owner: owner.trim(), html, resources };
  });
  await browser.close();
  if (!OFFLINE_PATH) server.close();
  if (offlineTempDir) { try { fs.rmSync(offlineTempDir, { recursive: true, force: true }); } catch (e) {} }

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
  const tokenResults = [];
  /* every filtered ledger count must be stamped and open a note naming an existing record that holds the shown value */
  for (const fl of filteredStates) {
    const flBase = { kind: "filtered ledger", view: fl.view, viewName: fl.viewName || fl.view };
    const shown = String(fl.shown || "");
    const rowCount = String(fl.rowCount);
    const visibleIds = Array.isArray(fl.visibleRowIds) ? fl.visibleRowIds : [];
    const expectedField = expectedFilterField(fl.filters, visibleIds);
    const stateLabel = `state="${fl.name || fl.view}" filters=${JSON.stringify(fl.filters || {})}`;
    if (!fl.hasStamp) {
      failures.push({ ...flBase, label: `Filtered ledger count (${fl.name || fl.view})`, expected: `a provenance stamp on the filtered ledger count ${stateLabel}`, actual: `count='${shown}' hasStamp=false`, why: "filtered ledger count has no provenance stamp" });
      continue;
    }
    if (shown !== rowCount || rowCount !== String(visibleIds.length)) {
      failures.push({ ...flBase, label: `Filtered ledger count (${fl.name || fl.view})`, expected: `shown count equals visible table rows and row ids (${visibleIds.length})`, actual: `shown='${shown}' rowCount='${rowCount}' visibleIds='${visibleIds.length}'`, why: "filtered ledger count differs from the visible rows" });
    }
    if (fl.field !== expectedField) {
      failures.push({ ...flBase, label: `Filtered ledger field path (${fl.name || fl.view})`, expected: `${expectedField} for ${stateLabel}`, actual: String(fl.field || ""), why: "filtered ledger count field path does not match the filter state" });
    }
    const modal = String(fl.modalText || "");
    if (fl.modalHidden !== false || !modal.includes(String(fl.field || "\u0000")) || !modal.includes(String(fl.provId || "\u0000")) || !/derived value/i.test(modal)) {
      failures.push({ ...flBase, label: `Filtered ledger provenance note (${fl.name || fl.view})`, expected: `clicked count opens a note naming the derived field ${fl.field} and record id ${fl.provId}`, actual: modal || "modal did not open", why: "filtered ledger count note is missing or lacks the field/id" });
    }
    if (!fl.recordFound || fl.recordField !== expectedField || fl.recordValue !== shown) {
      failures.push({ ...flBase, label: `Filtered ledger provenance record (${fl.name || fl.view})`, expected: `data/provenance.json record for field ${expectedField} holds the shown value ${shown}`, actual: `recordFound=${!!fl.recordFound} field='${fl.recordField || ""}' value='${fl.recordValue || ""}'`, why: "filtered ledger note names a record that is missing or holds a different value" });
    }
  }
  let matched = 0;
  function tokenBase(t, figure, ignoredRule, liveOk, why) {
    return {
      view: t.view, token: t.token, label: t.label || "", fi: t.fi, expr: t.expr || "",
      zone: t.zone || "", figure: !!figure, ignoredRule: ignoredRule || "", liveOk: !!liveOk, why: why || "",
      provId: t.provId || "", provFile: t.provFile || "", provField: t.provField || "",
      provSha: t.provSha || "", provFetched: t.provFetched || "",
    };
  }
  for (const t of allTokens) {
    const where = `${VIEW_NAMES[t.view] || t.view} :: ${t.label}`;
    if (t.fi != null) {
      const r = markerResult(t.fi);
      if (r.ignored) { ignored.push({ rule: "List rank numbers", reason: r.reason, where, view: t.view }); tokenResults.push(tokenBase(t, false, "List rank numbers", true, r.reason)); continue; }
      if (r.ok) { matched++; tokenResults.push(tokenBase(t, true, "", true, "")); continue; }
      failures.push({ kind: "figure", view: t.view, viewName: VIEW_NAMES[t.view] || t.view, label: t.label, expected: r.expected, actual: r.actual, why: r.why, expr: r.expr, loc: r.loc, token: t.token });
      tokenResults.push(tokenBase(t, true, "", false, r.why || "marker resolution failed"));
      continue;
    }
    // unmarked visible number: static text from app.js / index.html
    const around = t.around || "";
    const pageAround = t.pageAround || "";
    const localContext = [t.before, t.token, t.after].filter(Boolean).join(" ");
    const context = [around, t.text, pageAround, t.before, t.after, localContext].join(" | ");
    // ignored list (short, explicit, printed as a count on success)
    // Name digits are ignored only when the token is part of the exact name:
    // "Sentinel-2", "L2A" or "P28". A separate hard-coded number next to
    // those words (for example "Sentinel-2 scenes 7") is not ignored.
    const rawLead = t.rawLead || "";
    const rawTrail = t.rawTrail || "";
    const isSentinel2Digit = t.token === "2" && /(?:^|[^A-Za-z0-9])Sentinel-$/.test(rawLead) && (rawTrail === "" || !/^[A-Za-z0-9]/.test(rawTrail));
    const isL2ADigit = t.token === "2" && /(?:^|[^A-Za-z0-9])L$/.test(rawLead) && /^A(?:$|[^A-Za-z0-9])/.test(rawTrail);
    const isP28Digit = t.token === "28" && /(?:^|[^A-Za-z0-9])P$/.test(rawLead) && (rawTrail === "" || !/^[A-Za-z0-9]/.test(rawTrail));
    if (isSentinel2Digit || isL2ADigit || isP28Digit) {
      ignored.push({ rule: "Name digits", reason: "digits inside a product or programme name (Sentinel-2, L2A, P28), not a figure", where, view: t.view }); tokenResults.push(tokenBase(t, false, "Name digits", true, "product or programme name")); continue;
    }
    if (t.isSectionNo) {
      ignored.push({ rule: "Section numbers", reason: "Monday pack section number 01 to 09, not a figure", where, view: t.view }); tokenResults.push(tokenBase(t, false, "Section numbers", true, "section number")); continue;
    }
    if (t.isBuildCommit) {
      ignored.push({ rule: "Build commit", reason: "short git commit hash in the footer build stamp, checked by check_build_commit.py, not a data figure", where, view: t.view }); tokenResults.push(tokenBase(t, false, "Build commit", true, "build commit hash")); continue;
    }
    // sourced constants
    if (/650\s*m\b/.test(context) && t.token === "650") {
      const exp = methodNumber(/~?(\d+)\s*m\b/);
      if (exp != null && String(exp) === t.token) { matched++; tokenResults.push(tokenBase(t, true, "", true, "")); continue; }
      failures.push({ kind: "constant", view: t.view, viewName: VIEW_NAMES[t.view], label: t.label, expected: exp == null ? "a radius in data/physical_checks.json method" : String(exp), actual: t.token, why: "method radius differs from data method text", token: t.token });
      tokenResults.push(tokenBase(t, true, "", false, "method radius differs from data method text"));
      continue;
    }
    if (/^90$/.test(t.token) && /90[\s-]*(?:day|DAYS)|last\s+90\s+days/i.test(context)) {
      let exp = null, src = "";
      if (t.assetName) { exp = dateSpanDays(t.assetName); src = "window dates for " + t.assetName; }
      if (exp == null) { exp = methodNumber(/last\s+(\d+)\s+days/i); src = "data/physical_checks.json method"; }
      if (exp != null && String(exp) === t.token) { matched++; tokenResults.push(tokenBase(t, true, "", true, "")); continue; }
      failures.push({ kind: "constant", view: t.view, viewName: VIEW_NAMES[t.view], label: t.label, expected: exp == null ? "a window length from data/physical_checks.json" : String(exp), actual: t.token, why: "window length in app.js text differs from " + (src || "data"), token: t.token });
      tokenResults.push(tokenBase(t, true, "", false, "window length differs from data"));
      continue;
    }
    failures.push({ kind: "unsourced", view: t.view, viewName: VIEW_NAMES[t.view], label: t.label, expected: "a value from data/*.json", actual: t.token, why: "visible number has no data source (hard-coded text in app.js or index.html)", token: t.token, context });
    tokenResults.push(tokenBase(t, true, "", false, "visible number has no data source"));
  }
  /* ordered token binding for every stamped string field */
  const bindDocs = {
    "data/site.json": DATA.site,
    "data/companies.json": { companies: DATA.companies },
    "data/evidence.json": DATA.evidence,
    "data/assets.geo.json": DATA.assets,
    "data/physical_checks.json": DATA.checks,
    "data/ipo_pipeline.json": DATA.ipo,
    "data/freshness.json": DATA.freshness,
  };
  const stringBindings = [];
  let stringBindingsChecked = 0;
  for (const b of allBindings) {
    const doc = bindDocs[b.file];
    if (!doc) continue;
    const val = resolveFieldPath(doc, b.field);
    if (typeof val !== "string") continue;
    stringBindingsChecked++;
    stringBindings.push(b);
    const expected = (b.field.endsWith(".datetime") && /^\d{4}-\d{2}-\d{2}/.test(val)) ? [val.slice(0, 10)] : tokenizeText(val);
    if (JSON.stringify(b.tokens) !== JSON.stringify(expected)) {
      failures.push({
        kind: "binding",
        view: b.view,
        viewName: VIEW_NAMES[b.view] || b.view,
        label: `String field ${b.file} :: ${b.field}`,
        expected: expected.join(" "),
        actual: b.tokens.join(" "),
        why: "rendered numbers differ from the stored string value (all numbers in order must match)",
        field: b.field,
        file: b.file,
      });
    }
    const renderedText = String(b.text == null ? "" : b.text).replace(/\s+/g, " ").trim();
    const storedNorm = String(val).replace(/\s+/g, " ").trim();
    const expectedText = (b.field.endsWith(".datetime") && /^\d{4}-\d{2}-\d{2}/.test(storedNorm)) ? storedNorm.slice(0, 10) : storedNorm;
    const wordOnly = expected.length === 0;
    if (wordOnly ? renderedText !== expectedText : (!renderedText || !renderedText.includes(expectedText))) {
      failures.push({
        kind: "binding",
        view: b.view,
        viewName: VIEW_NAMES[b.view] || b.view,
        label: `String field ${b.file} :: ${b.field}`,
        expected: wordOnly ? `word-only rendered text equals stored string value "${expectedText}"` : `rendered text contains stored string value "${expectedText}"`,
        actual: renderedText || "(missing rendered text)",
        why: wordOnly ? "word-only strings require exact normalised equality; leading negation and extra words are rejected" : "rendered words differ from the stored string value (word-only strings must bind too)",
        field: b.field,
        file: b.file,
      });
    }
  }
  /* figure sentences: no cut decimal and no dangling operator */
  for (const c of sentenceCandidates) {
    let bad = null;
    if (c.kind === "decimal") {
      const stem = c.text.slice(0, -1);
      const rx = new RegExp(escapeRegExp(stem) + "\\.\\d");
      if (stringLeaves.some((s) => rx.test(s))) {
        bad = { expected: "complete sentence; no cut decimal", why: "figure sentence ends in a partial decimal (matches a stored value that continues with a digit)" };
      }
    }
    if (!bad && c.kind === "operator") {
      bad = { expected: "complete sentence; no dangling operator", why: "figure sentence ends in a dangling operator" };
    }
    if (bad) {
      failures.push({ kind: "sentence", view: c.view, viewName: VIEW_NAMES[c.view] || c.view, label: c.label, expected: bad.expected, actual: c.text, why: bad.why });
    }
  }
  /* third-party quote-page figures must carry the third-party label on the page */
  let thirdPartyChecked = 0;
  for (const c of DATA.companies) {
    for (const [field, fieldLabel, cardField] of [["market_cap", "Market cap", "marketCap"], ["free_float", "Free float", "freeFloat"]]) {
      const f = c[field] || {};
      if (!/third-party|quote\s*page/i.test(String(f.note || ""))) continue;
      thirdPartyChecked++;
      const card = contractCards.find((x) => x.name === c.name);
      const row = card ? card[cardField] : "";
      const hasLabel = /third-party/i.test(row);
      const hasValue = !f.value || row.includes(String(f.value));
      if (!card || !hasLabel || !hasValue) {
        failures.push({
          kind: "third-party", view: "contracts", viewName: VIEW_NAMES.contracts,
          label: `Contract ${c.name} / ${fieldLabel}`,
          expected: `third-party label on the figure (data note: ${f.note})`,
          actual: row || "not rendered",
          why: "figure from a third-party quote page is not labelled as third-party on the page",
        });
      }
    }
  }
  /* capped scene counts must never render as exact */
  let sceneCountChecked = 0;
  let cappedSceneCounts = 0;
  for (const [aid, ch] of Object.entries(DATA.checks.assets || {})) {
    if (!ch || ch.status !== "checked" || !ch.stac) continue;
    sceneCountChecked++;
    const s = ch.stac;
    if (s.count_capped !== true) continue;
    cappedSceneCounts++;
    const a = DATA.assets.assets.find((x) => x.id === aid);
    const nm = a ? a.name : aid;
    const need = `at least ${s.scenes_in_window}`;
    const needClear = `at least ${s.scenes_under_30pct_cloud}`;
    const line = assetSceneLines[nm] || "";
    if (!line.includes(need) || !line.includes(needClear)) {
      const actual = line ? line.replace(/^SCENES IN 90-DAY WINDOW:\s*/, "") : "not rendered";
      failures.push({
        kind: "capped", view: "physical", viewName: VIEW_NAMES.physical,
        label: `Asset ${nm} / SCENES IN 90-DAY WINDOW`,
        expected: `${need} scenes (${needClear} with cloud cover under 30%) - count is capped`,
        actual,
        why: "capped scene count is rendered as exact",
      });
    }
    const comp = a ? DATA.companies.find((c) => c.id === a.company_id) : null;
    if (comp) {
      const card = contractCards.find((x) => x.name === comp.name);
      const row = card ? card.physicalAssets : "";
      if (!row.includes(need)) {
        failures.push({
          kind: "capped", view: "contracts", viewName: VIEW_NAMES.contracts,
          label: `Contract ${comp.name} / Physical assets / ${nm} scenes in window`,
          expected: `${need} in 90 days - count is capped`,
          actual: row || "not rendered",
          why: "capped scene count is rendered as exact",
        });
      }
    }
  }
  if (OFFLINE_PATH) {
    const diffs = [];
    for (const key of DATA_FILES) deepDiff(canonicalBundle[key], bundle[key], key.replace(/^data\//, "").replace(/\.json$/, ""), diffs);
    for (const d of diffs) {
      failures.push({
        kind: "bundle",
        view: "offline",
        viewName: "Offline bundle",
        label: "Bundled data / " + d.path,
        expected: JSON.stringify(d.expected),
        actual: JSON.stringify(d.actual),
        why: "bundled data differs from data/*.json (bundle is stale or edited)",
      });
    }
    const externalRequests = requestUrls.filter((u) => !/^(file:|data:|blob:|about:)/i.test(u));
    const externalResources = (rules.resources || []).filter((u) => !/^(file:|data:|blob:|about:)/i.test(u));
    for (const u of failedRequests) {
      failures.push({ kind: "network", view: "offline", viewName: "Offline network", label: "Failed request", expected: "zero failed network requests", actual: u, why: "offline bundle made a request that failed" });
    }
    for (const u of Array.from(new Set(externalRequests.concat(externalResources)))) {
      failures.push({ kind: "network", view: "offline", viewName: "Offline network", label: "External request", expected: "no http(s) requests", actual: u, why: "offline bundle must make zero network requests" });
    }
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
  for (const sample of contactSamples) {
    const vn = VIEW_NAMES[sample.view] || sample.view;
    const eAll = sample.text.match(new RegExp(EMAIL.source, "g"));
    if (eAll) for (const x of eAll) emailHits.push(vn + ": " + x);
    for (const h of sample.links || []) {
      if (/^tel:/i.test(h)) phoneHits.push(vn + ": " + h);
      else if (/^mailto:/i.test(h)) emailHits.push(vn + ": " + h);
    }
    const pAll = sample.text.match(PHONE);
    if (pAll) for (const x of pAll) phoneHits.push(vn + ": " + x);
    const pJk = sample.text.match(PHONE_JPKR);
    if (pJk) for (const x of pJk) phoneHits.push(vn + ": " + x);
  }
  const out = {
    viewsSeen,
    expectedViews: VIEWS,
    totalTokens: allTokens.length,
    matched,
    tokenResults,
    ignoredCount: ignored.length,
    ignoredRules: ignored.reduce((acc, x) => { const k = x.rule + " :: " + x.reason; acc[k] = (acc[k] || 0) + 1; return acc; }, {}),
    failures,
    ownerLine,
    filteredLedger,
    filteredStates,
    contractCards,
    stringBindings,
    stringBindingsChecked,
    phoneHits,
    emailHits,
    contactViews: contactSamples.length,
    sentencesChecked,
    thirdPartyChecked,
    sceneCountChecked,
    cappedSceneCounts,
    pageErrors,
    registryCount: registry.length,
    mode: OFFLINE_PATH ? "offline" : "http",
    target: OFFLINE_PATH || "local http server",
    requests: requestUrls,
    failedRequests: failedRequests,
    externalRequests: OFFLINE_PATH ? requestUrls.filter((u) => !/^(file:|data:|blob:|about:)/i.test(u)) : [],
  };
  process.stdout.write(JSON.stringify(out));
})().catch((e) => {
  try { server.close(); } catch (x) {}
  process.stderr.write("live runner failed: " + (e && e.stack || e) + "\n");
  process.exit(1);
});
