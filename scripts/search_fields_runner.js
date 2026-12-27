/* Drives the real Evidence Ledger search input and the named Universe, Pipeline
   and Exited views for check_search_fields.py. Loads index.html and app.js from
   a local server in headless Chromium, types each query into #f-text, then opens
   each named view from its URL and by tab click and returns the rendered state.
   Requires playwright in LIVE_PLAYWRIGHT. */
const fs = require("fs");
const path = require("path");
const http = require("http");
const { chromium } = require(process.env.LIVE_PLAYWRIGHT || "playwright");

const ROOT = path.resolve(process.argv[2] || ".");
const QUERIES = JSON.parse(process.argv[3] || "[]");
const MIME = { ".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8", ".json": "application/json; charset=utf-8" };
const clean = (s) => String(s == null ? "" : s).replace(/\s+/g, " ").trim();

(async () => {
  const server = http.createServer((req, res) => {
    try {
      const u = new URL(req.url, "http://127.0.0.1");
      let rel = decodeURIComponent(u.pathname);
      if (rel === "/") rel = "/index.html";
      if (rel === "/favicon.ico") { res.writeHead(204); res.end(); return; }
      const fp = path.resolve(ROOT, "." + rel);
      if (!fp.startsWith(path.resolve(ROOT)) || !fs.existsSync(fp) || fs.statSync(fp).isDirectory()) { res.writeHead(404); res.end("not found"); return; }
      res.writeHead(200, { "Content-Type": MIME[path.extname(fp)] || "application/octet-stream" });
      res.end(fs.readFileSync(fp));
    } catch (e) { res.writeHead(500); res.end(String(e)); }
  });
  await new Promise((r) => server.listen(0, "127.0.0.1", r));
  const base = `http://127.0.0.1:${server.address().port}/`;
  const browser = await chromium.launch({
    headless: true,
    executablePath: process.env.LIVE_CHROMIUM || undefined,
    args: ["--no-sandbox", "--disable-dev-shm-usage"],
  });
  const errors = [];
  try {
    const ctx = await browser.newContext({ viewport: { width: 1440, height: 1000 } });
    const page = await ctx.newPage();
    page.on("pageerror", (e) => errors.push("pageerror: " + String(e)));
    page.on("console", (m) => { if (m.type() === "error") errors.push("console.error: " + m.text()); });
    page.on("requestfailed", (r) => errors.push("requestfailed: " + r.url() + " :: " + ((r.failure() && r.failure().errorText) || "failed")));
    await page.goto(base + "#ledger", { waitUntil: "networkidle" });
    await page.waitForSelector("#f-text");
    const results = [];
    for (const q of QUERIES) {
      await page.fill("#f-text", q);
      await page.waitForTimeout(80);
      const state = await page.evaluate(() => {
        const cleanText = (s) => String(s == null ? "" : s).replace(/\s+/g, " ").trim();
        const view = document.querySelector("#view");
        return {
          ids: Array.from(document.querySelectorAll("#view tbody tr[data-row]")).map((tr) => tr.getAttribute("data-row")).filter(Boolean).sort(),
          shown: cleanText((document.querySelector("#view .filters .small strong") || {}).textContent || ""),
          input: (document.querySelector("#f-text") || {}).value || "",
          hash: location.hash,
          empty: cleanText((view && view.innerText) || "").includes("No rows match these filters."),
        };
      });
      results.push({ query: q, ids: state.ids, shown: state.shown, input: state.input, hash: state.hash, empty: state.empty });
    }
    const NAMED = ["universe", "pipeline", "exited"];
    const namedViews = [];
    for (const v of NAMED) {
      await page.goto(base + "?named=" + v + "#" + v, { waitUntil: "networkidle" });
      await page.waitForSelector("#view h1");
      await page.waitForTimeout(80);
      const deep = await page.evaluate(() => {
        const cleanText = (s) => String(s == null ? "" : s).replace(/\s+/g, " ").trim();
        const active = document.querySelector("#tabs button.active");
        return {
          hash: location.hash,
          h1: cleanText((document.querySelector("#view h1") || {}).textContent || ""),
          activeTab: active ? active.getAttribute("data-view") : "",
          rows: document.querySelectorAll("#view tbody tr[data-company], #view tbody tr[data-pipeline-row]").length,
          h2Count: cleanText((document.querySelector("#view h2 .count") || {}).textContent || ""),
          footer: cleanText((document.querySelector("#foot-meta") || {}).textContent || ""),
          text: cleanText((document.querySelector("#view") || {}).innerText || ""),
        };
      });
      await page.goto(base + "?tab=" + v + "#ledger", { waitUntil: "networkidle" });
      await page.waitForSelector(`#tabs button[data-view="${v}"]`);
      await page.click(`#tabs button[data-view="${v}"]`);
      await page.waitForTimeout(80);
      const viaTab = await page.evaluate(() => {
        const cleanText = (s) => String(s == null ? "" : s).replace(/\s+/g, " ").trim();
        return {
          hash: location.hash,
          h1: cleanText((document.querySelector("#view h1") || {}).textContent || ""),
          activeTab: (document.querySelector("#tabs button.active") || { getAttribute: () => "" }).getAttribute("data-view") || "",
        };
      });
      namedViews.push(Object.assign({ view: v, viaTab }, deep));
    }
    console.log(JSON.stringify({ results, namedViews, errors }));
  } finally {
    await browser.close();
    server.close();
  }
})().catch((e) => { console.error("search_fields_runner: " + ((e && e.stack) || e)); process.exit(1); });
