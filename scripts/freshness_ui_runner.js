/* Browser proof for the Freshness view against a base URL (default public Pages).
   Runs at 1440x900 and 390x844, reads the live served data, checks counts first,
   every stale and unknown row, 20 oldest rows with company links, one stale row's
   source link, click-through to its company page and Back, and the pinned
   no-stale date showing the named sentence with zero stale rows. */
const http = require("http");
const https = require("https");
const { chromium } = require(process.env.LIVE_PLAYWRIGHT || "playwright");

const BASE = (process.argv[2] || "https://tutuleman.github.io/intl-smallcap-evidence-ledger/").replace(/\/?$/, "/");
const clean = (s) => String(s == null ? "" : s).replace(/\s+/g, " ").trim();
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

function fetchText(url, redirects = 0) {
  return new Promise((resolve, reject) => {
    if (redirects > 4) return reject(new Error("too many redirects for " + url));
    const lib = url.startsWith("https:") ? https : http;
    const req = lib.get(url, { headers: { "Cache-Control": "no-cache", "Pragma": "no-cache", "User-Agent": "smallcap-codex-freshness-proof" } }, (res) => {
      if (res.statusCode >= 300 && res.statusCode < 400 && res.headers.location) {
        res.resume();
        const next = new URL(res.headers.location, url).href;
        resolve(fetchText(next, redirects + 1));
        return;
      }
      const chunks = [];
      res.on("data", (c) => chunks.push(c));
      res.on("end", () => resolve({ status: res.statusCode || 0, text: Buffer.concat(chunks).toString("utf8"), url }));
    });
    req.on("error", reject);
    req.setTimeout(30000, () => { req.destroy(new Error("request timeout for " + url)); });
  });
}

async function fetchJson(rel) {
  const url = BASE + rel + (rel.includes("?") ? "&" : "?") + "proof=" + Date.now();
  const r = await fetchText(url);
  if (r.status !== 200) throw new Error(`GET ${url} returned ${r.status}`);
  return JSON.parse(r.text);
}

async function waitSel(page, sel, timeout = 6000) {
  try {
    await page.waitForSelector(sel, { timeout });
    return true;
  } catch (e) {
    return false;
  }
}

async function waitFn(page, fn, arg, timeout = 6000) {
  try {
    await page.waitForFunction(fn, arg, { timeout });
    return true;
  } catch (e) {
    return false;
  }
}

function overflowOf(page) {
  return page.evaluate(() => ({
    innerWidth: window.innerWidth,
    innerHeight: window.innerHeight,
    docScrollWidth: document.documentElement.scrollWidth,
    bodyScrollWidth: document.body.scrollWidth,
    overflow: Math.max(document.documentElement.scrollWidth, document.body.scrollWidth) - window.innerWidth,
  }));
}

async function snapFreshness(page, targetId) {
  return page.evaluate((targetId) => {
    const cleanText = (s) => String(s == null ? "" : s).replace(/\s+/g, " ").trim();
    const section = document.querySelector("#view [data-view-section='freshness']");
    const bandCounts = {};
    document.querySelectorAll("#view [data-freshness-band]").forEach((el) => {
      bandCounts[el.getAttribute("data-freshness-band") || ""] = cleanText((el.querySelector(".v") || {}).textContent || "");
    });
    const statusCounts = {};
    document.querySelectorAll("#view [data-freshness-status-card]").forEach((el) => {
      statusCounts[el.getAttribute("data-freshness-status-card") || ""] = cleanText((el.querySelector(".v") || {}).textContent || "");
    });
    const trs = (sel) => Array.from(document.querySelectorAll(sel + " tbody tr[data-freshness-row]"));
    const staleTrs = trs("#freshness-stale-table");
    const unknownTrs = trs("#freshness-unknown-table");
    const oldestTrs = trs("#freshness-oldest-table");
    const rowData = (tr) => {
      if (!tr) return null;
      const tds = Array.from(tr.querySelectorAll("td"));
      const compA = tr.querySelector("a.freshness-company");
      const srcA = tr.querySelector(".fr-source a");
      return {
        id: tr.getAttribute("data-freshness-row") || "",
        status: tr.getAttribute("data-freshness-status") || "",
        company: cleanText(tds[0] ? tds[0].textContent : ""),
        kind: cleanText(tds[1] ? tds[1].textContent : ""),
        date: cleanText(tds[2] ? tds[2].textContent : ""),
        age: cleanText(tds[3] ? tds[3].textContent : ""),
        window: cleanText(tds[4] ? tds[4].textContent : ""),
        statusText: cleanText(tds[5] ? tds[5].textContent : ""),
        sourceText: cleanText(tds[6] ? tds[6].textContent : ""),
        sourceHref: srcA ? (srcA.getAttribute("href") || "") : "",
        companyHref: compA ? (compA.getAttribute("href") || "") : "",
        hasSourceLink: !!srcA,
      };
    };
    const targetTr = staleTrs.find((tr) => tr.getAttribute("data-freshness-row") === targetId) || null;
    const bandsEl = section ? section.querySelector(".freshness-bands") : null;
    const statusEl = section ? section.querySelector(".freshness-statuses") : null;
    const staleHeading = section ? Array.from(section.querySelectorAll("h2")).find((h) => cleanText(h.textContent).startsWith("Stale rows")) : null;
    const countsFirst = !!(bandsEl && statusEl && staleHeading
      && (bandsEl.compareDocumentPosition(staleHeading) & Node.DOCUMENT_POSITION_FOLLOWING)
      && (statusEl.compareDocumentPosition(staleHeading) & Node.DOCUMENT_POSITION_FOLLOWING));
    const windowTable = Array.from(document.querySelectorAll("#freshness-window-table tbody tr[data-freshness-kind]")).map((tr) => {
      const tds = Array.from(tr.querySelectorAll("td"));
      return {
        kind: tr.getAttribute("data-freshness-kind") || "",
        kindText: cleanText(tds[0] ? tds[0].textContent : ""),
        days: cleanText(tds[1] ? tds[1].textContent : ""),
        reason: cleanText(tds[2] ? tds[2].textContent : ""),
      };
    });
    const nothingEl = document.querySelector("#freshness-nothing-stale");
    return {
      hash: location.hash,
      h1: cleanText((document.querySelector("#view h1") || {}).textContent || ""),
      bandCounts,
      statusCounts,
      countsFirst,
      staleIds: staleTrs.map((tr) => tr.getAttribute("data-freshness-row") || ""),
      unknownIds: unknownTrs.map((tr) => tr.getAttribute("data-freshness-row") || ""),
      oldestIds: oldestTrs.map((tr) => tr.getAttribute("data-freshness-row") || ""),
      oldestLinks: oldestTrs.map((tr) => {
        const a = tr.querySelector("a.freshness-company");
        return a ? (a.getAttribute("href") || "") : "";
      }),
      targetRow: rowData(targetTr),
      windowTable,
      nothingPresent: !!nothingEl,
      nothingVisible: !!(nothingEl && nothingEl.getClientRects().length > 0),
    };
  }, targetId);
}

async function snapPinned(page) {
  return page.evaluate(() => {
    const cleanText = (s) => String(s == null ? "" : s).replace(/\s+/g, " ").trim();
    const bandCounts = {};
    document.querySelectorAll("#view [data-freshness-band]").forEach((el) => {
      bandCounts[el.getAttribute("data-freshness-band") || ""] = cleanText((el.querySelector(".v") || {}).textContent || "");
    });
    const statusCounts = {};
    document.querySelectorAll("#view [data-freshness-status-card]").forEach((el) => {
      statusCounts[el.getAttribute("data-freshness-status-card") || ""] = cleanText((el.querySelector(".v") || {}).textContent || "");
    });
    const trs = (sel) => Array.from(document.querySelectorAll(sel + " tbody tr[data-freshness-row]"));
    const oldestTrs = trs("#freshness-oldest-table");
    const nothingEl = document.querySelector("#freshness-nothing-stale");
    const pinnedEl = document.querySelector("#freshness-pinned-note [data-pd='pinned.today']");
    const section = document.querySelector("#view [data-view-section='freshness']");
    const bandsEl = section ? section.querySelector(".freshness-bands") : null;
    const statusEl = section ? section.querySelector(".freshness-statuses") : null;
    const staleHeading = section ? Array.from(section.querySelectorAll("h2")).find((h) => cleanText(h.textContent).startsWith("Stale rows")) : null;
    return {
      hash: location.hash,
      h1: cleanText((document.querySelector("#view h1") || {}).textContent || ""),
      bandCounts,
      statusCounts,
      countsFirst: !!(bandsEl && statusEl && staleHeading
        && (bandsEl.compareDocumentPosition(staleHeading) & Node.DOCUMENT_POSITION_FOLLOWING)
        && (statusEl.compareDocumentPosition(staleHeading) & Node.DOCUMENT_POSITION_FOLLOWING)),
      staleRows: trs("#freshness-stale-table").length,
      unknownRows: trs("#freshness-unknown-table").length,
      oldestRows: oldestTrs.length,
      oldestLinks: oldestTrs.map((tr) => {
        const a = tr.querySelector("a.freshness-company");
        return a ? (a.getAttribute("href") || "") : "";
      }),
      sentence: cleanText(nothingEl ? nothingEl.textContent : ""),
      nothingPresent: !!nothingEl,
      nothingVisible: !!(nothingEl && nothingEl.getClientRects().length > 0),
      pinnedDate: cleanText(pinnedEl ? pinnedEl.textContent : ""),
    };
  });
}

(async () => {
  const live = {
    freshness: await fetchJson("data/freshness.json"),
    site: await fetchJson("data/site.json"),
  };
  const f = live.freshness;
  const targetRow = f.rows.find((r) => r.id === "E01" && r.status === "stale" && r.company_id)
    || f.rows.find((r) => r.status === "stale" && r.company_id);
  if (!targetRow) throw new Error("live data/freshness.json has no stale row with a company page");
  const browser = await chromium.launch({
    headless: true,
    executablePath: process.env.LIVE_CHROMIUM || undefined,
    args: ["--no-sandbox", "--disable-dev-shm-usage"],
  });
  const allErrors = [];
  try {
    const viewports = {};
    for (const [name, width, height] of [["1440x900", 1440, 900], ["390x844", 390, 844]]) {
      const errors = [];
      const flowErrors = [];
      const addFlow = (ending, message) => flowErrors.push({ ending, message: String(message) });
      const ctx = await browser.newContext({ viewport: { width, height } });
      const page = await ctx.newPage();
      const watch = (p, label) => {
        p.on("pageerror", (e) => errors.push(`${label} pageerror: ${String(e)}`));
        p.on("console", (m) => { if (m.type() === "error") errors.push(`${label} console.error: ${m.text()}`); });
        p.on("requestfailed", (r) => errors.push(`${label} requestfailed: ${r.url()} :: ${((r.failure() && r.failure().errorText) || "failed")}`));
      };
      watch(page, name);

      const freshUrl = BASE + "?proof=fresh-" + name + "#freshness";
      await page.goto(freshUrl, { waitUntil: "networkidle" });
      const freshOk = await waitSel(page, "#view [data-view-section='freshness']");
      if (!freshOk) addFlow("missing", "Freshness view did not render at #freshness");
      await sleep(100);
      const fresh = await snapFreshness(page, targetRow.id);
      fresh.viewport = await overflowOf(page);

      let clicked = null;
      let back = null;
      if (freshOk && fresh.targetRow && fresh.targetRow.companyHref) {
        const sel = `#freshness-stale-table tbody tr[data-freshness-row="${targetRow.id}"] a.freshness-company`;
        try {
          await page.locator(sel).scrollIntoViewIfNeeded();
          await page.locator(sel).click();
          const clickOk = await waitFn(page, (cid) => {
            const el = document.querySelector(`#view [data-company-id="${cid}"]`);
            return !!el && !document.querySelector("[data-company-not-found]");
          }, targetRow.company_id, 6000);
          await sleep(80);
          clicked = await page.evaluate(() => {
            const cleanText = (s) => String(s == null ? "" : s).replace(/\s+/g, " ").trim();
            return {
              hash: location.hash,
              h1: cleanText((document.querySelector("#view h1") || {}).textContent || ""),
              companyId: (document.querySelector("#view [data-company-id]") || { getAttribute: () => "" }).getAttribute("data-company-id") || "",
              notFound: !!document.querySelector("[data-company-not-found]"),
            };
          });
          if (!clickOk) addFlow("stuck", `click on stale row ${targetRow.id} company link did not open #company/${targetRow.company_id}`);
          await page.goBack();
          const backOk = await waitFn(page, () => !!document.querySelector("#view [data-view-section='freshness']"), null, 6000);
          await sleep(80);
          back = await page.evaluate(() => {
            const cleanText = (s) => String(s == null ? "" : s).replace(/\s+/g, " ").trim();
            return {
              hash: location.hash,
              h1: cleanText((document.querySelector("#view h1") || {}).textContent || ""),
              staleRows: document.querySelectorAll("#freshness-stale-table tbody tr[data-freshness-row]").length,
            };
          });
          if (!backOk) addFlow("stuck", "browser Back from the company page did not return to #freshness");
        } catch (e) {
          addFlow("stuck", "click-through to company page failed: " + String(e));
        }
      } else if (freshOk) {
        addFlow("missing", `stale row ${targetRow.id} with a company link was not shown in the stale table`);
      }

      const pinnedHash = "#freshness?today=" + encodeURIComponent(f.pinned.today);
      await page.goto(BASE + "?proof=pinned-" + name + pinnedHash, { waitUntil: "networkidle" });
      const pinOk = await waitSel(page, "#freshness-nothing-stale");
      if (!pinOk) addFlow("missing", "pinned no-stale date did not show #freshness-nothing-stale");
      await sleep(100);
      const pinned = await snapPinned(page);
      pinned.viewport = await overflowOf(page);
      if (pinOk && !clean(pinned.sentence)) addFlow("blank", "nothing-stale sentence rendered blank");

      viewports[name] = {
        viewport: { width, height },
        fresh,
        clicked,
        back,
        pinned,
        errors,
        flowErrors,
      };
      allErrors.push(...errors);
      await ctx.close();
    }
    process.stdout.write(JSON.stringify({
      base: BASE,
      targetRow: { id: targetRow.id, company_id: targetRow.company_id, company: targetRow.company },
      live: { today: f.today, pinnedToday: f.pinned.today, stale: f.summary.status.stale, unknown: f.summary.status.unknown },
      viewports,
      consoleErrors: allErrors,
    }));
  } finally {
    await browser.close();
  }
})().catch((e) => {
  process.stderr.write("freshness_ui_runner failed: " + ((e && e.stack) || e) + "\n");
  process.exit(1);
});
