/* Playwright pass over the states a stranger can reach in Smallcap Codex.
   Checks the overview and all 16 views: deep links, no hash, unknown hashes,
   reload, filters with no matches, companies/assets with no physical check,
   and the offline bundle with the browser network off. Requires playwright in
   LIVE_PLAYWRIGHT. */
const fs = require("fs");
const path = require("path");
const http = require("http");
const { chromium } = require(process.env.LIVE_PLAYWRIGHT || "playwright");

const ROOT = path.resolve(process.argv[2] || ".");
const OFFLINE = path.resolve(process.argv[3] || path.join(ROOT, "dist", "smallcap-codex-offline.html"));
const MIME = { ".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8", ".json": "application/json; charset=utf-8" };
const VIEWS = ["changed", "dec-Enter", "dec-Hold", "dec-Add", "dec-Trim", "dec-Exit", "ledger", "universe", "pipeline", "exited", "contracts", "monday", "exceptions", "physical", "ipo-pipeline", "freshness"];
const H1 = {
  overview: "Overview",
  changed: "What changed since the last review",
  "dec-Enter": "Decision view: Enter",
  "dec-Hold": "Decision view: Hold",
  "dec-Add": "Decision view: Add",
  "dec-Trim": "Decision view: Trim",
  "dec-Exit": "Decision view: Exit",
  ledger: "Evidence Ledger",
  universe: "Universe",
  pipeline: "Pipeline",
  exited: "Exited",
  contracts: "Thesis contracts",
  monday: "Monday review pack",
  exceptions: "Daily exception list",
  physical: "Physical Reality",
  "ipo-pipeline": "IPO pipeline",
  freshness: "Freshness",
};
const QUESTION = {
  "dec-Enter": "Question the system answers: Is this orphan quality before coverage and perception normalise, at a price offering the required three-year bear and base return?",
  "dec-Hold": "Question the system answers: Is quality persisting, reinvention real, capital allocation aligned, and governance not leaking value from minorities?",
  "dec-Add": "Question the system answers: Is there a perception or liquidity dislocation without a thesis break, with insider, major-holder, or buyback alignment and a wider valuation gap?",
  "dec-Trim": "Question the system answers: Has price run ahead of evidence, local retail euphoria risen, position liquidity risk grown, or lifecycle quality faded?",
  "dec-Exit": "Question the system answers: Did thesis evidence break, guidance credibility collapse, an auditor or governance red flag appear, a controlling holder expropriate minorities, the balance sheet weaken, or a tender or squeeze-out force a decision?",
};
const SITE = JSON.parse(fs.readFileSync(path.join(ROOT, "data/site.json"), "utf8"));
const SENTENCE = Object.assign({
  overview: SITE.overview_sentence,
  changed: "This screen ranks the evidence rows filed after the last review and the physical-reality checks run today.",
  ledger: "Each row: company, country, event, date, magnitude versus shares outstanding / free float / market cap, source link to the primary filing or notice, confidence, and the decision it touches.",
  universe: "Companies in the ledger with lifecycle state in-universe.",
  pipeline: "The pipeline record: every pipeline row, including listed rows.",
  exited: "Companies that left the universe by delisting, acquisition or going dark",
  contracts: "One card per company: the thesis in one line, the kill criteria agreed in advance, and the evidence rows that confirm, break or watch the thesis.",
  monday: "No physical change is claimed.",
  exceptions: "Maximum five items.",
  physical: "Asset-heavy names only.",
  "ipo-pipeline": "Small companies with a filed or approved IPO. Each row names the exchange, the size or raise as filed, the filing date and the source with its date.",
  freshness: "A row past its own kind's window is stale; a row with no date is unknown, and unknown is not stale.",
}, QUESTION);
const UNKNOWN_SENTENCE = "Unknown link. Showing What changed instead.";
const NO_MATCH_SENTENCE = "No rows match these filters.";
const NO_PHYS_COMPANY_SENTENCE = "No physical check for this name yet.";
const NO_PHYS_ASSET_SENTENCE = "No physical observation.";
const DATA_COMPANIES = JSON.parse(fs.readFileSync(path.join(ROOT, "data/companies.json"), "utf8")).companies;
const DATA_EVIDENCE = JSON.parse(fs.readFileSync(path.join(ROOT, "data/evidence.json"), "utf8")).rows;
const DATA_FRESHNESS = JSON.parse(fs.readFileSync(path.join(ROOT, "data/freshness.json"), "utf8"));
const DATA_CHECKS = JSON.parse(fs.readFileSync(path.join(ROOT, "data/physical_checks.json"), "utf8")).assets || {};
const DATA_ASSETS = JSON.parse(fs.readFileSync(path.join(ROOT, "data/assets.geo.json"), "utf8")).assets || [];
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const clean = (s) => String(s == null ? "" : s).replace(/\s+/g, " ").trim();
function expectedLedgerIds(decision, country, text) {
  const co = new Map(DATA_COMPANIES.map((c) => [c.id, c]));
  const q = String(text || "").trim().toLowerCase();
  return DATA_EVIDENCE.filter((r) => {
    if (decision && decision !== "All" && !(r.decisions || []).includes(decision)) return false;
    const c = co.get(r.company_id);
    if (country && country !== "All" && (!c || c.country !== country)) return false;
    if (q) {
      const hay = [c.name, c.ticker, c.sector, r.event_type, r.category, r.summary_en, r.magnitude_text].join(" ").toLowerCase();
      if (!hay.includes(q)) return false;
    }
    return true;
  }).map((r) => r.id).sort();
}
async function ledgerState(page) {
  return await page.evaluate(() => {
    const clean = (s) => String(s == null ? "" : s).replace(/\s+/g, " ").trim();
    return {
      dec: (document.querySelector("#f-dec") || {}).value,
      country: (document.querySelector("#f-country") || {}).value,
      text: (document.querySelector("#f-text") || {}).value,
      hash: location.hash,
      shown: clean((document.querySelector("#view .filters .small strong") || {}).textContent || ""),
      ids: Array.from(document.querySelectorAll("#view tbody tr[data-row]")).map((tr) => tr.getAttribute("data-row")).filter(Boolean).sort(),
    };
  });
}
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
    watcher.tag.state = "view opened without a hash"; watcher.tag.view = "overview (no hash)";
    await page.goto(base + "?nohash=1", { waitUntil: "networkidle" });
    await page.waitForSelector("#tabs button");
    await verify(page, watcher, before, "view opened without a hash", "overview (no hash)", H1.overview, SENTENCE.overview);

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
      const reloadExtra = v === "ledger" ? async (p) => {
        const r = await ledgerState(p);
        const want = expectedLedgerIds("All", "All", "Heidelberg");
        const ok = r.dec === "All" && r.country === "All" && r.text === "Heidelberg" && r.ids.join(",") === want.join(",") && /text=Heidelberg/.test(r.hash);
        return { ok, expected: `reload keeps hash text=Heidelberg, filters All/All/Heidelberg and rows ${want.join(" ")}`, actual: `hash=${r.hash} dec=${r.dec} country=${r.country} text=${r.text} rows=${r.ids.join(" ")}`, why: "reload dropped ledger filters or their hash state" };
      } : null;
      await verify(page, watcher, before, "reload mid-view", v, H1[v], SENTENCE[v], reloadExtra);
    }

    /* ---------- ledger filter deep link, hash update and reload persistence ---------- */
    await page.goto(base + "?filtered=1#ledger?decision=Add&country=India&text=MOIL", { waitUntil: "networkidle" });
    await page.waitForSelector("#tabs button");
    before = watcher.errors.length;
    watcher.tag.state = "ledger filtered deep link"; watcher.tag.view = "ledger (decision=Add, country=India, text=MOIL)";
    await verify(page, watcher, before, "ledger filtered deep link", "ledger", H1.ledger, SENTENCE.ledger, async (p) => {
      const r = await ledgerState(p);
      const want = expectedLedgerIds("Add", "India", "MOIL");
      const ok = r.dec === "Add" && r.country === "India" && r.text === "MOIL" && r.ids.join(",") === want.join(",") && r.shown === String(want.length) && r.hash === "#ledger?decision=Add&country=India&text=MOIL";
      return { ok, expected: `deep link opens Add/India/MOIL with hash #ledger?decision=Add&country=India&text=MOIL and rows ${want.join(" ")}`, actual: `hash=${r.hash} dec=${r.dec} country=${r.country} text=${r.text} shown=${r.shown} rows=${r.ids.join(" ")}`, why: "filtered ledger deep link did not apply its hash filters" };
    });

    before = watcher.errors.length;
    watcher.tag.state = "ledger filter change updates hash"; watcher.tag.view = "ledger";
    await page.selectOption("#f-dec", "Enter");
    await page.selectOption("#f-country", "All");
    await page.fill("#f-text", "buyback");
    await page.waitForTimeout(80);
    const wantChanged = expectedLedgerIds("Enter", "All", "buyback");
    await verify(page, watcher, before, "ledger filter change updates hash", "ledger", H1.ledger, SENTENCE.ledger, async (p) => {
      const r = await ledgerState(p);
      const ok = r.dec === "Enter" && r.country === "All" && r.text === "buyback" && r.ids.join(",") === wantChanged.join(",") && r.hash === "#ledger?decision=Enter&text=buyback";
      return { ok, expected: `filter change writes hash #ledger?decision=Enter&text=buyback and rows ${wantChanged.join(" ")}`, actual: `hash=${r.hash} dec=${r.dec} country=${r.country} text=${r.text} rows=${r.ids.join(" ")}`, why: "ledger filter change did not update the hash" };
    });

    before = watcher.errors.length;
    watcher.tag.state = "ledger filter reload"; watcher.tag.view = "ledger";
    await page.reload({ waitUntil: "networkidle" });
    await page.waitForSelector("#tabs button");
    await verify(page, watcher, before, "ledger filter reload", "ledger", H1.ledger, SENTENCE.ledger, async (p) => {
      const r = await ledgerState(p);
      const ok = r.dec === "Enter" && r.country === "All" && r.text === "buyback" && r.ids.join(",") === wantChanged.join(",") && r.hash === "#ledger?decision=Enter&text=buyback";
      return { ok, expected: `reload keeps hash #ledger?decision=Enter&text=buyback, filters Enter/All/buyback and rows ${wantChanged.join(" ")}`, actual: `hash=${r.hash} dec=${r.dec} country=${r.country} text=${r.text} rows=${r.ids.join(" ")}`, why: "reload dropped the ledger filter state" };
    });

    /* ---------- ledger hashchange to a second filtered URL and history back/forward ---------- */
    const hashA = "#ledger?decision=Add&country=India&text=MOIL";
    const hashB = "#ledger?decision=Hold&country=India";
    const wantA = expectedLedgerIds("Add", "India", "MOIL");
    const wantB = expectedLedgerIds("Hold", "India", "");
    await page.goto(base + "?hashhist=1" + hashA, { waitUntil: "networkidle" });
    await page.waitForSelector("#tabs button");
    before = watcher.errors.length;
    watcher.tag.state = "ledger hashchange initial filtered URL"; watcher.tag.view = "ledger";
    await verify(page, watcher, before, "ledger hashchange initial filtered URL", "ledger", H1.ledger, SENTENCE.ledger, async (p) => {
      const r = await ledgerState(p);
      const ok = r.dec === "Add" && r.country === "India" && r.text === "MOIL" && r.ids.join(",") === wantA.join(",") && r.hash === hashA;
      return { ok, expected: `initial hash ${hashA} shows rows ${wantA.join(" ")}`, actual: `hash=${r.hash} dec=${r.dec} country=${r.country} text=${r.text} rows=${r.ids.join(" ")}`, why: "initial filtered ledger URL did not apply" };
    });

    before = watcher.errors.length;
    watcher.tag.state = "ledger hashchange second filtered URL"; watcher.tag.view = "ledger";
    await page.evaluate((h) => { location.hash = h; }, hashB);
    await page.waitForTimeout(120);
    await verify(page, watcher, before, "ledger hashchange second filtered URL", "ledger", H1.ledger, SENTENCE.ledger, async (p) => {
      const r = await ledgerState(p);
      const ok = r.dec === "Hold" && r.country === "India" && r.text === "" && r.ids.join(",") === wantB.join(",") && r.hash === hashB && wantB.join(",") !== wantA.join(",");
      return { ok, expected: `hashchange to ${hashB} changes filters and rows to ${wantB.join(" ")}`, actual: `hash=${r.hash} dec=${r.dec} country=${r.country} text=${r.text} rows=${r.ids.join(" ")}`, why: "hashchange did not apply a second filtered ledger URL" };
    });

    before = watcher.errors.length;
    watcher.tag.state = "ledger history back"; watcher.tag.view = "ledger";
    await page.goBack({ waitUntil: "networkidle" });
    await page.waitForTimeout(120);
    await verify(page, watcher, before, "ledger history back", "ledger", H1.ledger, SENTENCE.ledger, async (p) => {
      const r = await ledgerState(p);
      const ok = r.dec === "Add" && r.country === "India" && r.text === "MOIL" && r.ids.join(",") === wantA.join(",") && r.hash === hashA;
      return { ok, expected: `history back restores ${hashA} and rows ${wantA.join(" ")}`, actual: `hash=${r.hash} dec=${r.dec} country=${r.country} text=${r.text} rows=${r.ids.join(" ")}`, why: "history back did not restore the first filtered ledger state" };
    });

    before = watcher.errors.length;
    watcher.tag.state = "ledger history forward"; watcher.tag.view = "ledger";
    await page.goForward({ waitUntil: "networkidle" });
    await page.waitForTimeout(120);
    await verify(page, watcher, before, "ledger history forward", "ledger", H1.ledger, SENTENCE.ledger, async (p) => {
      const r = await ledgerState(p);
      const ok = r.dec === "Hold" && r.country === "India" && r.text === "" && r.ids.join(",") === wantB.join(",") && r.hash === hashB;
      return { ok, expected: `history forward restores ${hashB} and rows ${wantB.join(" ")}`, actual: `hash=${r.hash} dec=${r.dec} country=${r.country} text=${r.text} rows=${r.ids.join(" ")}`, why: "history forward did not restore the second filtered ledger state" };
    });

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

    /* ---------- 390 px narrow layout: headers wrap, all parts visible ---------- */
    const ctxN = await browser.newContext({ viewport: { width: 390, height: 844 } });
    const pageN = await ctxN.newPage();
    const watcherN = watchPage(pageN);
    const narrowViews = ["changed", "dec-Enter", "dec-Hold", "dec-Add", "dec-Trim", "dec-Exit", "monday", "exceptions"];
    for (const v of narrowViews) {
      await pageN.goto(base + "?narrow=" + v + "#" + v, { waitUntil: "networkidle" });
      await pageN.waitForSelector("#tabs button");
      before = watcherN.errors.length;
      watcherN.tag.state = "390 px narrow layout"; watcherN.tag.view = v;
      await verify(pageN, watcherN, before, "390 px narrow layout", v, H1[v], SENTENCE[v], async (p) => {
        const r = await p.evaluate(() => {
          const clean = (s) => String(s == null ? "" : s).replace(/\s+/g, " ").trim();
          const vw = window.innerWidth;
          const docOverflow = document.documentElement.scrollWidth - vw;
          const heads = Array.from(document.querySelectorAll("#view .rank-head"));
          const problems = [];
          if (!heads.length) problems.push({ kind: "no rank head", detail: "no .rank-head found in view" });
          heads.forEach((head, idx) => {
            const hr = head.getBoundingClientRect();
            const hcs = getComputedStyle(head);
            if (hcs.flexWrap !== "wrap") problems.push({ kind: "head not wrapping", detail: `head#${idx} flex-wrap=${hcs.flexWrap} expected wrap` });
            if (hcs.whiteSpace !== "normal") problems.push({ kind: "head nowrap", detail: `head#${idx} white-space=${hcs.whiteSpace} expected normal` });
            if (hcs.overflow === "hidden") problems.push({ kind: "head overflow hidden", detail: `head#${idx} overflow=${hcs.overflow} expected visible` });
            if (hcs.maxHeight !== "none") problems.push({ kind: "head max-height", detail: `head#${idx} max-height=${hcs.maxHeight} expected none` });
            const headOverflow = head.scrollWidth - head.clientWidth;
            if (headOverflow > 1) problems.push({ kind: "head overflow", detail: `head#${idx} scrollWidth ${head.scrollWidth} clientWidth ${head.clientWidth}` });
            const headVerticalOverflow = head.scrollHeight - head.clientHeight;
            if (headVerticalOverflow > 1) problems.push({ kind: "head scrollHeight", detail: `head#${idx} scrollHeight ${head.scrollHeight} clientHeight ${head.clientHeight}` });
            if (hr.right > vw + 0.5 || hr.left < -0.5) problems.push({ kind: "head outside viewport", detail: `head#${idx} left ${hr.left.toFixed(1)} right ${hr.right.toFixed(1)} vw ${vw}` });
            for (const sel of [".tick", ".co", ".score", ".bars"]) {
              const el = head.querySelector(sel);
              if (!el) { problems.push({ kind: "missing " + sel, detail: `head#${idx} ${clean(head.textContent).slice(0, 60)} missing ${sel}` }); continue; }
              const cs = getComputedStyle(el);
              const r = el.getBoundingClientRect();
              if (cs.display === "none" || cs.visibility === "hidden" || r.width <= 0 || r.height <= 0) {
                problems.push({ kind: "hidden " + sel, detail: `head#${idx} ${sel} display=${cs.display} visibility=${cs.visibility} size=${r.width}x${r.height}` });
                continue;
              }
              if (r.left < hr.left - 1.5 || r.right > hr.right + 1.5 || r.right > vw + 0.5 || r.left < -0.5) {
                problems.push({ kind: "clipped " + sel, detail: `head#${idx} ${sel} rect ${r.left.toFixed(1)}..${r.right.toFixed(1)} head ${hr.left.toFixed(1)}..${hr.right.toFixed(1)} vw ${vw}` });
              }
              if (r.top < hr.top - 1.5 || r.bottom > hr.bottom + 1.5) {
                problems.push({ kind: "clipped vertically " + sel, detail: `head#${idx} ${sel} top ${r.top.toFixed(1)} bottom ${r.bottom.toFixed(1)} head ${hr.top.toFixed(1)}..${hr.bottom.toFixed(1)}` });
              }
            }
            for (const el of Array.from(head.children)) {
              const cs = getComputedStyle(el);
              if (cs.display === "none" || cs.visibility === "hidden") continue;
              const r = el.getBoundingClientRect();
              if (r.width <= 0 || r.height <= 0) continue;
              if (r.left < hr.left - 1.5 || r.right > hr.right + 1.5 || r.right > vw + 0.5 || r.left < -0.5) {
                problems.push({ kind: "child clipped", detail: `head#${idx} child ${el.className || el.tagName} rect ${r.left.toFixed(1)}..${r.right.toFixed(1)} head ${hr.left.toFixed(1)}..${hr.right.toFixed(1)} vw ${vw}` });
              }
              if (r.top < hr.top - 1.5 || r.bottom > hr.bottom + 1.5) {
                problems.push({ kind: "child clipped vertically", detail: `head#${idx} child ${el.className || el.tagName} top ${r.top.toFixed(1)} bottom ${r.bottom.toFixed(1)} head ${hr.top.toFixed(1)}..${hr.bottom.toFixed(1)}` });
              }
            }
          });
          return { vw, docOverflow, heads: heads.length, problems: problems.slice(0, 8) };
        });
        const ok = r.vw === 390 && r.docOverflow <= 1 && r.problems.length === 0;
        return {
          ok,
          expected: "390 px viewport: document scrollWidth <= 390 and every rank head wraps with ticker, name, score and bars visible inside the head and viewport",
          actual: `innerWidth=${r.vw} docOverflow=${r.docOverflow} heads=${r.heads} problems=${r.problems.map((x) => x.kind + ": " + x.detail).join(" | ") || "none"}`,
          why: "390 px rank header layout failed",
        };
      });
    }
    await ctxN.close();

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
    watcher3.tag.state = "offline bundle with network off"; watcher3.tag.view = "overview (file://)";
    await page3.goto(offlineUrl, { waitUntil: "load" });
    await page3.waitForSelector("#tabs button");
    await verify(page3, watcher3, before, "offline bundle with network off", "overview (file://)", H1.overview, SENTENCE.overview);
    for (const v of VIEWS) {
      before = watcher3.errors.length;
      watcher3.tag.state = "offline bundle with network off"; watcher3.tag.view = v;
      await page3.click(`#tabs button[data-view="${v}"]`);
      await verify(page3, watcher3, before, "offline bundle with network off", v, H1[v], SENTENCE[v]);
    }
    const external = offlineRequests.filter((u) => !/^(file:|data:|blob:|about:)/i.test(u));
    if (external.length) fail("offline bundle with network off", "all views", "no external network requests", external.join(" | "), "offline bundle made a network request");
    else recordPass("offline bundle with network off (no external request)");

    /* ---------- explicit offline exercise: overview and Freshness ---------- */
    await page3.evaluate(() => { location.hash = "#overview"; });
    await page3.waitForFunction(() => !!document.querySelector("#view [data-view-section='overview']"));
    await page3.waitForTimeout(60);
    const offOverview = await page3.evaluate(() => {
      const cleanText = (s) => String(s == null ? "" : s).replace(/\s+/g, " ").trim();
      return {
        h1: cleanText((document.querySelector("#view h1") || {}).textContent || ""),
        sentence: cleanText((document.querySelector("#overview-sentence") || {}).textContent || ""),
        limits: cleanText((document.querySelector("#overview-limits") || {}).textContent || ""),
        stats: Array.from(document.querySelectorAll("#view .stat .v")).map((el) => cleanText(el.textContent || "")),
        asOf: cleanText((document.querySelector("#view [data-pf='data/site.json'][data-pd='as_of']") || {}).textContent || ""),
      };
    });
    const expectedStats = [
      String(DATA_COMPANIES.length),
      String(DATA_EVIDENCE.length),
      "9",
      "32 / " + String(DATA_ASSETS.length),
    ];
    const offOverviewOk = offOverview.h1 === "Overview"
      && offOverview.sentence === clean(SITE.overview_sentence)
      && offOverview.limits === clean(SITE.limits)
      && JSON.stringify(offOverview.stats) === JSON.stringify(expectedStats)
      && offOverview.asOf === SITE.as_of;
    if (!offOverviewOk) {
      fail("offline bundle overview", "overview (file://)", "overview sentence, limits line, four counts and as-of date from the bundle", JSON.stringify(offOverview), "offline overview did not match bundled data");
    } else {
      recordPass("offline bundle overview (sentence, limits, counts, as-of)");
    }

    await page3.evaluate(() => { location.hash = "#freshness"; });
    await page3.waitForFunction(() => !!document.querySelector("#view [data-view-section='freshness']"));
    await page3.waitForTimeout(80);
    const offFresh = await page3.evaluate(() => {
      const cleanText = (s) => String(s == null ? "" : s).replace(/\s+/g, " ").trim();
      const bandCounts = {};
      document.querySelectorAll("[data-freshness-band]").forEach((el) => {
        bandCounts[el.getAttribute("data-freshness-band") || ""] = cleanText((el.querySelector(".v") || {}).textContent || "");
      });
      const statusCounts = {};
      document.querySelectorAll("[data-freshness-status-card]").forEach((el) => {
        statusCounts[el.getAttribute("data-freshness-status-card") || ""] = cleanText((el.querySelector(".v") || {}).textContent || "");
      });
      const rows = (sel) => Array.from(document.querySelectorAll(sel + " tbody tr[data-freshness-row]"));
      const staleRows = rows("#freshness-stale-table");
      const unknownRows = rows("#freshness-unknown-table");
      const oldestRows = rows("#freshness-oldest-table");
      const e01 = document.querySelector("#freshness-stale-table tr[data-freshness-row='E01']");
      const e01Link = e01 ? e01.querySelector(".fr-source a") : null;
      const oldestLinks = oldestRows.map((tr) => {
        const a = tr.querySelector("a.freshness-company");
        return a ? (a.getAttribute("href") || "") : "";
      });
      return {
        bandCounts,
        statusCounts,
        staleIds: staleRows.map((tr) => tr.getAttribute("data-freshness-row") || ""),
        unknownIds: unknownRows.map((tr) => tr.getAttribute("data-freshness-row") || ""),
        oldestIds: oldestRows.map((tr) => tr.getAttribute("data-freshness-row") || ""),
        oldestLinks,
        windowKinds: Array.from(document.querySelectorAll("#freshness-window-table tr[data-freshness-kind]")).map((tr) => tr.getAttribute("data-freshness-kind") || ""),
        e01SourceHref: e01Link ? (e01Link.getAttribute("href") || "") : "",
        nothingPresent: !!document.querySelector("#freshness-nothing-stale"),
      };
    });
    const fRows = DATA_FRESHNESS.rows;
    const expBands = {};
    DATA_FRESHNESS.bands.forEach((b) => { expBands[b.key] = String(b.count); });
    const expStatus = {};
    Object.keys(DATA_FRESHNESS.summary.status).forEach((k) => { expStatus[k] = String(DATA_FRESHNESS.summary.status[k]); });
    const expStale = fRows.filter((r) => r.status === "stale").map((r) => r.id);
    const expUnknown = fRows.filter((r) => r.status === "unknown").map((r) => r.id);
    const expOldest = fRows.filter((r) => r.date).sort((a, b) => (a.date < b.date ? -1 : a.date > b.date ? 1 : (a.id < b.id ? -1 : 1))).slice(0, DATA_FRESHNESS.oldest_limit).map((r) => r.id);
    const e01Row = fRows.find((r) => r.id === "E01") || {};
    const expWindowKinds = DATA_FRESHNESS.window_table.map((w) => w.kind);
    const freshProblems = [];
    if (JSON.stringify(offFresh.bandCounts) !== JSON.stringify(expBands)) freshProblems.push("band counts " + JSON.stringify(offFresh.bandCounts));
    if (JSON.stringify(offFresh.statusCounts) !== JSON.stringify(expStatus)) freshProblems.push("status counts " + JSON.stringify(offFresh.statusCounts));
    if (JSON.stringify(offFresh.staleIds) !== JSON.stringify(expStale)) freshProblems.push("stale ids " + offFresh.staleIds.length + " vs " + expStale.length);
    if (JSON.stringify(offFresh.unknownIds) !== JSON.stringify(expUnknown)) freshProblems.push("unknown ids " + offFresh.unknownIds.length + " vs " + expUnknown.length);
    if (JSON.stringify(offFresh.oldestIds) !== JSON.stringify(expOldest)) freshProblems.push("oldest ids " + JSON.stringify(offFresh.oldestIds));
    if (offFresh.oldestLinks.length !== expOldest.length || offFresh.oldestLinks.some((h) => !h.startsWith("#company/"))) freshProblems.push("oldest company links " + JSON.stringify(offFresh.oldestLinks.slice(0, 3)));
    if (JSON.stringify(offFresh.windowKinds) !== JSON.stringify(expWindowKinds)) freshProblems.push("window kinds " + JSON.stringify(offFresh.windowKinds));
    if (offFresh.e01SourceHref !== (e01Row.source_url || "")) freshProblems.push("E01 source link " + offFresh.e01SourceHref);
    if (offFresh.nothingPresent) freshProblems.push("nothing-stale sentence rendered while stale rows exist");
    if (freshProblems.length) {
      fail("offline bundle freshness", "freshness (file://)", "all band/status counts, every stale and unknown row, 20 oldest rows linked to company pages and source links from bundled freshness.json", freshProblems.join(" | "), "offline Freshness view did not match bundled freshness.json");
    } else {
      recordPass("offline bundle freshness (counts, stale rows, unknown rows, oldest company links, source link)");
    }

    const pinnedHash = "#freshness?today=" + encodeURIComponent(DATA_FRESHNESS.pinned.today);
    await page3.evaluate((h) => { location.hash = h; }, pinnedHash);
    await page3.waitForFunction(() => !!document.querySelector("#freshness-nothing-stale"));
    await page3.waitForTimeout(80);
    const offPinned = await page3.evaluate(() => {
      const cleanText = (s) => String(s == null ? "" : s).replace(/\s+/g, " ").trim();
      return {
        hash: location.hash,
        sentence: cleanText((document.querySelector("#freshness-nothing-stale") || {}).textContent || ""),
        pinnedDate: cleanText((document.querySelector("#freshness-pinned-note [data-pd='pinned.today']") || {}).textContent || ""),
        staleRows: document.querySelectorAll("#freshness-stale-table tbody tr[data-freshness-row]").length,
        unknownRows: document.querySelectorAll("#freshness-unknown-table tbody tr[data-freshness-row]").length,
        oldestRows: document.querySelectorAll("#freshness-oldest-table tbody tr[data-freshness-row]").length,
      };
    });
    const pinProblems = [];
    if (offPinned.hash !== pinnedHash) pinProblems.push("hash " + offPinned.hash);
    if (offPinned.sentence !== clean(SITE.freshness_nothing_stale)) pinProblems.push("sentence " + JSON.stringify(offPinned.sentence));
    if (offPinned.pinnedDate !== DATA_FRESHNESS.pinned.today) pinProblems.push("pinned date " + JSON.stringify(offPinned.pinnedDate));
    if (offPinned.staleRows !== 0) pinProblems.push("stale rows " + offPinned.staleRows);
    if (offPinned.unknownRows !== DATA_FRESHNESS.pinned.summary.status.unknown) pinProblems.push("unknown rows " + offPinned.unknownRows);
    if (offPinned.oldestRows !== Math.min(DATA_FRESHNESS.oldest_limit, DATA_FRESHNESS.pinned.rows.filter((r) => r.date).length)) pinProblems.push("oldest rows " + offPinned.oldestRows);
    if (pinProblems.length) {
      fail("offline bundle pinned freshness", "freshness pinned (file://)", "named nothing-stale sentence with pinned date, zero stale rows and pinned counts", pinProblems.join(" | "), "offline pinned Freshness view failed");
    } else {
      recordPass("offline bundle pinned freshness (sentence, pinned date, zero stale rows)");
    }
    const newOffErrs = watcher3.errors.slice(before);
    if (newOffErrs.length) {
      fail("offline bundle freshness", "freshness (file://)", "no console or page error", newOffErrs.map((e) => e.text).join(" | "), "browser reported a console error in offline freshness");
    }
    await ctx3.close();

    const out = {
      passed,
      statesChecked: passed,
      stateCounts,
      views: VIEWS.length,
      failures,
      consoleErrors,
      offlineBundle: { loaded: true, viewsChecked: VIEWS.length, requests: offlineRequests.length, externalRequests: external, overview: offOverview, freshness: { bands: offFresh.bandCounts, status: offFresh.statusCounts, staleRows: offFresh.staleIds.length, unknownRows: offFresh.unknownIds.length, oldestRows: offFresh.oldestIds.length, pinned: offPinned } },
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
