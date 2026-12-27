/* Drives the real Evidence Ledger search input and the named Universe, Pipeline
   and Exited views for check_search_fields.py. Loads index.html and app.js from
   a local server in headless Chromium, types each query into #f-text, then opens
   each named view from its URL and by tab click and returns the rendered state.
   With a fourth argument ({companyId, pipelineId}), it also serves a temporary
   listed-row fixture through page routing and checks that the listed row stays
   in Pipeline with a listed label and ledger link, and the company in Universe
   names the pipeline row it came from. Requires playwright in LIVE_PLAYWRIGHT. */
const fs = require("fs");
const path = require("path");
const http = require("http");
const { chromium } = require(process.env.LIVE_PLAYWRIGHT || "playwright");

const ROOT = path.resolve(process.argv[2] || ".");
const QUERIES = JSON.parse(process.argv[3] || "[]");
const LISTED = JSON.parse(process.argv[4] || "null");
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
    let listedProof = null;
    if (LISTED && LISTED.companyId && LISTED.pipelineId) {
      const companies = JSON.parse(fs.readFileSync(path.join(ROOT, "data/companies.json"), "utf8"));
      const ipo = JSON.parse(fs.readFileSync(path.join(ROOT, "data/ipo_pipeline.json"), "utf8"));
      const co = companies.companies.find((c) => c.id === LISTED.companyId);
      const row = ipo.rows.find((r) => r.id === LISTED.pipelineId);
      if (!co || !row) throw new Error("listed fixture target not found in data");
      co.from_pipeline_id = row.id;
      row.became_company_id = co.id;
      row.lifecycle_state = "in-universe";
      await page.route("**/data/companies.json*", (route) => route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(companies) }));
      await page.route("**/data/ipo_pipeline.json*", (route) => route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(ipo) }));
      await page.goto(base + "?listedproof=1#pipeline", { waitUntil: "networkidle" });
      await page.waitForSelector("#view h1");
      await page.waitForTimeout(80);
      const pipe = await page.evaluate((ids) => {
        const cleanText = (s) => String(s == null ? "" : s).replace(/\s+/g, " ").trim();
        const tr = document.querySelector(`#view tbody tr[data-pipeline-row="${ids.pipelineId}"]`);
        return {
          rows: document.querySelectorAll("#view tbody tr[data-pipeline-row]").length,
          rowId: tr ? tr.getAttribute("data-pipeline-row") : "",
          rowText: tr ? cleanText(tr.innerText) : "",
          links: tr ? Array.from(tr.querySelectorAll("a")).map((a) => ({ href: a.getAttribute("href"), text: cleanText(a.textContent) })) : [],
          h2Count: cleanText((document.querySelector("#view h2 .count") || {}).textContent || ""),
          footer: cleanText((document.querySelector("#foot-meta") || {}).textContent || ""),
        };
      }, LISTED);
      await page.goto(base + "?listedproof=1#universe", { waitUntil: "networkidle" });
      await page.waitForSelector("#view h1");
      await page.waitForTimeout(80);
      const uni = await page.evaluate((ids) => {
        const cleanText = (s) => String(s == null ? "" : s).replace(/\s+/g, " ").trim();
        const tr = document.querySelector(`#view tbody tr[data-company="${ids.companyId}"]`);
        return {
          rows: document.querySelectorAll("#view tbody tr[data-company]").length,
          rowText: tr ? cleanText(tr.innerText) : "",
          links: tr ? Array.from(tr.querySelectorAll("a")).map((a) => ({ href: a.getAttribute("href"), text: cleanText(a.textContent) })) : [],
          footer: cleanText((document.querySelector("#foot-meta") || {}).textContent || ""),
        };
      }, LISTED);
      listedProof = { companyId: LISTED.companyId, pipelineId: LISTED.pipelineId, pipeline: pipe, universe: uni };
    }
    console.log(JSON.stringify({ results, namedViews, listedProof, errors }));
  } finally {
    await browser.close();
    server.close();
  }
})().catch((e) => { console.error("search_fields_runner: " + ((e && e.stack) || e)); process.exit(1); });
