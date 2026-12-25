/* Playwright pass over the states a stranger can reach in Smallcap Codex.
   Checks all 11 views: deep links, no hash, unknown hashes, reload, filters
   with no matches, companies/assets with no physical check, and the offline
   bundle with the browser network off. Requires playwright in LIVE_PLAYWRIGHT. */
const fs = require("fs");
const path = require("path");
const http = require("http");
const { chromium } = require(process.env.LIVE_PLAYWRIGHT || "playwright");

const ROOT = path.resolve(process.argv[2] || ".");
const OFFLINE = path.resolve(process.argv[3] || path.join(ROOT, "dist", "smallcap-codex-offline.html"));
const MIME = { ".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8", ".json": "application/json; charset=utf-8" };
const VIEWS = ["changed", "dec-Enter", "dec-Hold", "dec-Add", "dec-Trim", "dec-Exit", "ledger", "contracts", "monday", "exceptions", "physical"];
const H1 = {
  changed: "What changed since the last review",
  "dec-Enter": "Decision view: Enter",
  "dec-Hold": "Decision view: Hold",
  "dec-Add": "Decision view: Add",
  "dec-Trim": "Decision view: Trim",
  "dec-Exit": "Decision view: Exit",
  ledger: "Evidence Ledger",
  contracts: "Thesis contracts",
  monday: "Monday review pack",
  exceptions: "Daily exception list",
  physical: "Physical Reality",
};
const QUESTION = {
  "dec-Enter": "Question the system answers: Is this orphan quality before coverage and perception normalise, at a price offering the required three-year bear and base return?",
  "dec-Hold": "Question the system answers: Is quality persisting, reinvention real, capital allocation aligned, and governance not leaking value from minorities?",
  "dec-Add": "Question the system answers: Is there a perception or liquidity dislocation without a thesis break, with insider, major-holder, or buyback alignment and a wider valuation gap?",
  "dec-Trim": "Question the system answers: Has price run ahead of evidence, local retail euphoria risen, position liquidity risk grown, or lifecycle quality faded?",
  "dec-Exit": "Question the system answers: Did thesis evidence break, guidance credibility collapse, an auditor or governance red flag appear, a controlling holder expropriate minorities, the balance sheet weaken, or a tender or squeeze-out force a decision?",
};
const SENTENCE = Object.assign({
  changed: "This screen ranks the evidence rows filed after the last review and the physical-reality checks run today.",
  ledger: "Each row: company, country, event, date, magnitude versus shares outstanding / free float / market cap, source link to the primary filing or notice, confidence, and the decision it touches.",
  contracts: "One card per company: the thesis in one line, the kill criteria agreed in advance, and the evidence rows that confirm, break or watch the thesis.",
  monday: "No physical change is claimed.",
  exceptions: "Maximum five items.",
  physical: "Asset-heavy names only.",
}, QUESTION);
const UNKNOWN_SENTENCE = "Unknown link. Showing What changed instead.";
const NO_MATCH_SENTENCE = "No rows match these filters.";
const NO_PHYS_COMPANY_SENTENCE = "No physical check for this name yet.";
const NO_PHYS_ASSET_SENTENCE = "No physical observation.";
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const clean = (s) => String(s == null ? "" : s).replace(/\s+/g, " ").trim();
const failures = [];
const consoleErrors = [];
let passed = 0;
const stateCounts = {};

function fail(state, view, expected, actual, why) {
  failures.push({ state, view: view || "all", expected: String(expected), actual: String(actual), why });
}
function recordPass(state) { passed++; stateCounts[state] = (stateCounts[state] || 0) + 1; }

function watchPage(page) {
  const errors = [];
  const tag = { state: "", view: "" };
  page.on("pageerror", (e) => errors.push({ tag: Object.assign({}, tag), text: "pageerror: " + String(e) }));
  page.on("console", (m) => { if (m.type() === "error") errors.push({ tag: Object.assign({}, tag), text: "console.error: " + m.text() }); });
  page.on("requestfailed", (r) => errors.push({ tag: Object.assign({}, tag), text: "requestfailed: " + r.url() + " :: " + ((r.failure() && r.failure().errorText) || "failed") }));
  return { errors, tag };
}

async function snapshot(page) {
  return await page.evaluate(() => {
    const clean = (s) => String(s == null ? "" : s).replace(/\s+/g, " ").trim();
    const root = document.querySelector("#view");
    return {
      h1: clean((document.querySelector("#view h1") || {}).textContent || ""),
      text: clean((root && root.innerText) || ""),
    };
  });
}

async function verify(page, watcher, before, state, view, h1, sentences, extra) {
  watcher.tag.state = state; watcher.tag.view = view;
  await page.waitForTimeout(40);
  const snap = await snapshot(page);
  let ok = true;
  if (h1 && snap.h1 !== h1) {
    fail(state, view, h1, snap.h1 || "empty heading", "heading for this state is missing or differs");
    ok = false;
  }
  for (const s of (Array.isArray(sentences) ? sentences : [sentences])) {
    if (s && !snap.text.includes(s)) {
      fail(state, view, s, snap.text.slice(0, 240) || "empty view", "required short true sentence is missing");
      ok = false;
    }
  }
  if (snap.text.length < 40) {
    fail(state, view, "non-empty view with a sentence", snap.text || "empty view", "view is blank");
    ok = false;
  }
  if (extra) {
    const e = await extra(page);
    if (e && !e.ok) {
      fail(state, view, e.expected, e.actual, e.why || "state check failed");
      ok = false;
    }
  }
  const newErrs = watcher.errors.slice(before);
  for (const e of newErrs) consoleErrors.push({ state: e.tag.state || state, view: e.tag.view || view, text: e.text });
  if (newErrs.length) {
    fail(state, view, "no console or page error", newErrs.map((e) => e.text).join(" | "), "browser reported a console error in this state");
    ok = false;
  }
  if (ok) recordPass(state);
  return ok;
}

(async () => {
  if (!fs.existsSync(OFFLINE)) throw new Error("offline bundle not found: " + OFFLINE);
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
  try {
    /* ---------- online page: no hash, deep links, unknown hashes, reloads ---------- */
    const ctx = await browser.newContext({ viewport: { width: 1440, height: 1000 } });
    const page = await ctx.newPage();
    const watcher = watchPage(page);
    let before = watcher.errors.length;
    watcher.tag.state = "view opened without a hash"; watcher.tag.view = "changed (no hash)";
    await page.goto(base + "?nohash=1", { waitUntil: "networkidle" });
    await page.waitForSelector("#tabs button");
    await verify(page, watcher, before, "view opened without a hash", "changed (no hash)", H1.changed, SENTENCE.changed);

    for (const v of VIEWS) {
      before = watcher.errors.length;
      watcher.tag.state = "view opened by hash deep link"; watcher.tag.view = v;
      await page.goto(base + "?deep=" + v + "#" + v, { waitUntil: "networkidle" });
      await page.waitForSelector("#tabs button");
      await verify(page, watcher, before, "view opened by hash deep link", v, H1[v], SENTENCE[v]);
    }

    before = watcher.errors.length;
    watcher.tag.state = "unknown hash link"; watcher.tag.view = "changed (cold unknown hash)";
    await page.goto(base + "?unknown=1#definitely-unknown", { waitUntil: "networkidle" });
    await page.waitForSelector("#tabs button");
    await verify(page, watcher, before, "unknown hash link", "changed (cold unknown hash)", H1.changed, [UNKNOWN_SENTENCE, SENTENCE.changed]);

    for (const v of VIEWS) {
      await page.goto(base + "?u=" + v + "#" + v, { waitUntil: "networkidle" });
      await page.waitForSelector("#tabs button");
      before = watcher.errors.length;
      watcher.tag.state = "unknown hash link"; watcher.tag.view = v + " -> changed";
      await page.evaluate(() => { location.hash = "#definitely-unknown-" + Date.now(); });
      await page.waitForTimeout(60);
      await verify(page, watcher, before, "unknown hash link", v + " -> changed", H1.changed, [UNKNOWN_SENTENCE, SENTENCE.changed]);
    }

    for (const v of VIEWS) {
      await page.goto(base + "?reload=" + v, { waitUntil: "networkidle" });
      await page.waitForSelector("#tabs button");
      await page.click(`#tabs button[data-view="${v}"]`);
      await page.waitForTimeout(40);
      if (v === "ledger") await page.fill("#f-text", "Heidelberg");
      before = watcher.errors.length;
      watcher.tag.state = "reload mid-view"; watcher.tag.view = v;
      await page.reload({ waitUntil: "networkidle" });
      await page.waitForSelector("#tabs button");
      await verify(page, watcher, before, "reload mid-view", v, H1[v], SENTENCE[v]);
    }

    /* ---------- ledger filter/search with no matches ---------- */
    await page.goto(base + "?nomatch=1#ledger", { waitUntil: "networkidle" });
    await page.waitForSelector("#tabs button");
    before = watcher.errors.length;
    watcher.tag.state = "filter or search matches nothing"; watcher.tag.view = "ledger";
    await page.selectOption("#f-dec", "Trim");
    await page.selectOption("#f-country", "Japan");
    await page.fill("#f-text", "zzzzzz-no-such-row");
    await page.waitForTimeout(60);
    await verify(page, watcher, before, "filter or search matches nothing", "ledger", H1.ledger, NO_MATCH_SENTENCE, async (p) => {
      const r = await p.evaluate(() => ({
        rows: document.querySelectorAll("#view tbody tr").length,
        empty: Array.from(document.querySelectorAll("#view .empty")).map((e) => e.innerText.replace(/\s+/g, " ").trim()).join(" | "),
      }));
      return { ok: r.rows === 0 && r.empty.includes("No rows match these filters."), expected: "0 table rows and the sentence No rows match these filters.", actual: `${r.rows} table rows; empty="${r.empty}"`, why: "no-match state did not show the empty sentence with zero rows" };
    });

    /* ---------- companies with no physical check (contracts) ---------- */
    const companiesData = JSON.parse(fs.readFileSync(path.join(ROOT, "data/companies.json"), "utf8")).companies;
    const checksData = JSON.parse(fs.readFileSync(path.join(ROOT, "data/physical_checks.json"), "utf8")).assets || {};
    const noPhysCompanies = companiesData.filter((c) => !(c.assets || []).some((aid) => (checksData[aid] || {}).status === "checked")).map((c) => c.name);
    await page.goto(base + "?nophys=1#contracts", { waitUntil: "networkidle" });
    await page.waitForSelector("#tabs button");
    before = watcher.errors.length;
    watcher.tag.state = "company with no physical check"; watcher.tag.view = "contracts";
    await verify(page, watcher, before, "company with no physical check", "contracts", H1.contracts, SENTENCE.contracts, async (p) => {
      const cards = await p.evaluate(() => Array.from(document.querySelectorAll("#view .contract")).map((c) => ({
        name: ((c.querySelector("h3") || {}).textContent || "").replace(/\s+/g, " ").trim(),
        text: (c.innerText || "").replace(/\s+/g, " ").trim(),
      })));
      const missing = noPhysCompanies.filter((n) => { const c = cards.find((x) => x.name === n); return !c || !c.text.includes("No physical check for this name yet."); });
      const actual = noPhysCompanies.map((n) => { const c = cards.find((x) => x.name === n); return `${n}: ${c ? c.text.slice(0, 180) : "card not rendered"}`; }).join(" | ");
      return { ok: noPhysCompanies.length > 0 && missing.length === 0, expected: `sentence "${NO_PHYS_COMPANY_SENTENCE}" on ${noPhysCompanies.join(", ")}`, actual, why: "company with no physical check lacks its short sentence" };
    });

    /* ---------- unchecked assets in Physical Reality ---------- */
    const assetsData = JSON.parse(fs.readFileSync(path.join(ROOT, "data/assets.geo.json"), "utf8")).assets;
    const noPhysAssets = assetsData.filter((a) => (checksData[a.id] || {}).status !== "checked").map((a) => a.name);
    await page.goto(base + "?nophysasset=1#physical", { waitUntil: "networkidle" });
    await page.waitForSelector("#tabs button");
    before = watcher.errors.length;
    watcher.tag.state = "asset with no physical check"; watcher.tag.view = "physical";
    await verify(page, watcher, before, "asset with no physical check", "physical", H1.physical, SENTENCE.physical, async (p) => {
      const cards = await p.evaluate(() => Array.from(document.querySelectorAll("#view .asset")).map((c) => ({
        name: ((c.querySelector(".name") || {}).textContent || "").replace(/\s+/g, " ").trim(),
        text: (c.innerText || "").replace(/\s+/g, " ").trim(),
      })));
      const missing = noPhysAssets.filter((n) => { const c = cards.find((x) => x.name === n); return !c || !c.text.includes("No physical observation.") || !c.text.includes("asset registered, no free image check yet"); });
      const actual = noPhysAssets.map((n) => { const c = cards.find((x) => x.name === n); return `${n}: ${c ? c.text.slice(0, 180) : "card not rendered"}`; }).join(" | ");
      return { ok: noPhysAssets.length > 0 && missing.length === 0, expected: `sentence "${NO_PHYS_ASSET_SENTENCE}" and registered status on ${noPhysAssets.join(", ")}`, actual, why: "unchecked asset lacks its short sentence" };
    });
    await ctx.close();

    /* ---------- online page loaded, then browser network off ---------- */
    const ctx2 = await browser.newContext({ viewport: { width: 1440, height: 1000 } });
    const page2 = await ctx2.newPage();
    const watcher2 = watchPage(page2);
    await page2.goto(base + "?offlineafterload=1#ledger", { waitUntil: "networkidle" });
    await page2.waitForSelector("#tabs button");
    await ctx2.setOffline(true);
    for (const v of VIEWS) {
      before = watcher2.errors.length;
      watcher2.tag.state = "network off after page load"; watcher2.tag.view = v;
      await page2.click(`#tabs button[data-view="${v}"]`);
      await verify(page2, watcher2, before, "network off after page load", v, H1[v], SENTENCE[v]);
    }
    await ctx2.close();

    /* ---------- offline bundle from file:// with browser network off ---------- */
    const ctx3 = await browser.newContext({ viewport: { width: 1440, height: 1000 } });
    await ctx3.setOffline(true);
    const page3 = await ctx3.newPage();
    const watcher3 = watchPage(page3);
    const offlineRequests = [];
    page3.on("request", (r) => offlineRequests.push(r.url()));
    const offlineUrl = require("url").pathToFileURL(OFFLINE).href;
    before = watcher3.errors.length;
    watcher3.tag.state = "offline bundle with network off"; watcher3.tag.view = "changed (file://)";
    await page3.goto(offlineUrl, { waitUntil: "load" });
    await page3.waitForSelector("#tabs button");
    await verify(page3, watcher3, before, "offline bundle with network off", "changed (file://)", H1.changed, SENTENCE.changed);
    for (const v of VIEWS) {
      before = watcher3.errors.length;
      watcher3.tag.state = "offline bundle with network off"; watcher3.tag.view = v;
      await page3.click(`#tabs button[data-view="${v}"]`);
      await verify(page3, watcher3, before, "offline bundle with network off", v, H1[v], SENTENCE[v]);
    }
    const external = offlineRequests.filter((u) => !/^(file:|data:|blob:|about:)/i.test(u));
    if (external.length) fail("offline bundle with network off", "all views", "no external network requests", external.join(" | "), "offline bundle made a network request");
    else recordPass("offline bundle with network off (no external request)");
    await ctx3.close();

    const out = {
      passed,
      statesChecked: passed,
      stateCounts,
      views: VIEWS.length,
      failures,
      consoleErrors,
      offlineBundle: { loaded: true, viewsChecked: VIEWS.length, requests: offlineRequests.length, externalRequests: external },
      viewNames: VIEWS,
    };
    process.stdout.write(JSON.stringify(out));
  } finally {
    await browser.close();
    server.close();
  }
})().catch((e) => {
  process.stderr.write("ui_states_runner failed: " + ((e && e.stack) || e) + "\n");
  process.exit(1);
});
