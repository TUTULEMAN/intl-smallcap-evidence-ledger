/* Browser proof for the Smallcap Codex product surface at 1440x900 and 390x844.
   Cold-opens #company/nittetsu-mining, clicks a real overview directory link and
   goes back, searches by keyboard only, checks the named no-hit empty state,
   compares 3 exports with page-rendered data, resolves all 43 company ids in
   one viewport, measures horizontal overflow, and reports console errors.
   Requires playwright in LIVE_PLAYWRIGHT. */
const fs = require("fs");
const path = require("path");
const http = require("http");
const { chromium } = require(process.env.LIVE_PLAYWRIGHT || "playwright");

const ROOT = path.resolve(process.argv[2] || ".");
const MIME = {
  ".html": "text/html; charset=utf-8",
  ".js": "text/javascript; charset=utf-8",
  ".css": "text/css; charset=utf-8",
  ".json": "application/json; charset=utf-8",
  ".xml": "application/xml; charset=utf-8",
  ".txt": "text/plain; charset=utf-8",
};
const TARGETS = ["nittetsu-mining", "nippon-soda", "moil"];
const ALL_COMPANIES = JSON.parse(fs.readFileSync(path.join(ROOT, "data/companies.json"), "utf8")).companies;
const EXPECTED = "Expected at 1440x900 and 390x844: the overview shows the tool sentence, four counts, as-of date, build commit and limits line; #company/nittetsu-mining loads cold; a real click from the overview directory opens a company and the back button returns to the overview; typing Nittetsu in the search field and pressing Enter opens #company/nittetsu-mining by keyboard only; an unknown search shows a named empty state without opening a company; three exports match page-rendered data; and the 390 px width has no horizontal overflow.";
const clean = (s) => String(s == null ? "" : s).replace(/\s+/g, " ").trim();
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

async function waitSel(page, sel, timeout = 5000) {
  try {
    await page.waitForSelector(sel, { timeout });
    return true;
  } catch (e) {
    return false;
  }
}

async function waitFn(page, fn, arg, timeout = 5000) {
  try {
    await page.waitForFunction(fn, arg, { timeout });
    return true;
  } catch (e) {
    return false;
  }
}

function getText(url) {
  return new Promise((resolve, reject) => {
    http.get(url, (res) => {
      let data = "";
      res.setEncoding("utf8");
      res.on("data", (c) => { data += c; });
      res.on("end", () => resolve({ status: res.statusCode, text: data }));
    }).on("error", reject);
  });
}

(async () => {
  const server = http.createServer((req, res) => {
    try {
      const u = new URL(req.url, "http://127.0.0.1");
      let rel = decodeURIComponent(u.pathname);
      if (rel === "/") rel = "/index.html";
      if (rel === "/favicon.ico") { res.writeHead(204); res.end(); return; }
      const fp = path.resolve(ROOT, "." + rel);
      if (!fp.startsWith(path.resolve(ROOT)) || !fs.existsSync(fp) || fs.statSync(fp).isDirectory()) {
        res.writeHead(404); res.end("not found"); return;
      }
      res.writeHead(200, { "Content-Type": MIME[path.extname(fp)] || "application/octet-stream", "Cache-Control": "no-store" });
      res.end(fs.readFileSync(fp));
    } catch (e) {
      res.writeHead(500); res.end(String(e));
    }
  });
  await new Promise((r) => server.listen(0, "127.0.0.1", r));
  const base = `http://127.0.0.1:${server.address().port}/`;
  const browser = await chromium.launch({
    headless: true,
    executablePath: process.env.LIVE_CHROMIUM || undefined,
    args: ["--no-sandbox", "--disable-dev-shm-usage"],
  });
  const allErrors = [];
  try {
    async function snapOverview(page) {
      return page.evaluate(() => {
        const cleanText = (s) => String(s == null ? "" : s).replace(/\s+/g, " ").trim();
        const overflow = {
          innerWidth: window.innerWidth,
          docScrollWidth: document.documentElement.scrollWidth,
          bodyScrollWidth: document.body.scrollWidth,
          overflow: Math.max(document.documentElement.scrollWidth, document.body.scrollWidth) - window.innerWidth,
        };
        const stats = Array.from(document.querySelectorAll("#view .stat")).map((el) => ({
          label: cleanText((el.querySelector(".l") || {}).textContent || ""),
          value: cleanText((el.querySelector(".v") || {}).textContent || ""),
        }));
        const paragraphs = Array.from(document.querySelectorAll("#view p")).map((p) => cleanText(p.textContent)).filter(Boolean);
        const target = document.querySelector('#company-directory a[data-company-link="nittetsu-mining"]');
        const asOfEl = document.querySelector('#view [data-pf="data/site.json"][data-pd="as_of"]');
        const commitEl = document.querySelector("#overview-build-commit");
        return {
          hash: location.hash,
          href: location.href,
          h1: cleanText((document.querySelector("#view h1") || {}).textContent || ""),
          sentence: cleanText((document.querySelector("#overview-sentence") || {}).textContent || ""),
          limits: cleanText((document.querySelector("#overview-limits") || {}).textContent || ""),
          asOf: cleanText(asOfEl ? asOfEl.textContent : ""),
          buildCommit: cleanText(commitEl ? commitEl.textContent : ""),
          stats,
          paragraphs,
          directoryCount: document.querySelectorAll("#company-directory a[data-company-link]").length,
          hasTargetLink: !!target,
          targetHref: target ? (target.getAttribute("href") || "") : "",
          searchPresent: !!document.querySelector("#company-search"),
          notFound: !!document.querySelector("[data-company-not-found]"),
          overflow,
        };
      });
    }

    async function snapCompany(page) {
      return page.evaluate(() => {
        const cleanText = (s) => String(s == null ? "" : s).replace(/\s+/g, " ").trim();
        const overflow = {
          innerWidth: window.innerWidth,
          docScrollWidth: document.documentElement.scrollWidth,
          bodyScrollWidth: document.body.scrollWidth,
          overflow: Math.max(document.documentElement.scrollWidth, document.body.scrollWidth) - window.innerWidth,
        };
        const sec = document.querySelector("#view [data-company-id]");
        const notFound = document.querySelector("[data-company-not-found]");
        const rows = Array.from(document.querySelectorAll("#company-evidence-list [data-evidence-id]")).map((el) => {
          const link = el.querySelector(".ev-foot a");
          const dateEl = el.querySelector(".co-ev-head [data-pd$='.date']");
          return {
            id: el.getAttribute("data-evidence-id") || "",
            dateAttr: el.getAttribute("data-evidence-date") || "",
            dateText: cleanText(dateEl ? dateEl.textContent : ""),
            sourceHref: link ? (link.getAttribute("href") || "") : "",
            sourceText: cleanText(link ? link.textContent : ""),
            title: cleanText((el.querySelector(".ev-title") || {}).textContent || ""),
            summary: cleanText((el.querySelector(".ev-sum") || {}).textContent || ""),
            magnitude: cleanText((el.querySelector(".ev-mag") || {}).textContent || ""),
          };
        });
        const assets = Array.from(document.querySelectorAll("#company-assets .asset[data-asset]")).map((card) => {
          const det = card.querySelector("details.pf-months");
          const reason = card.querySelector(".pf-reason");
          return {
            id: card.getAttribute("data-asset") || "",
            status: card.getAttribute("data-status") || "",
            hasDetails: !!det,
            monthCount: det ? det.querySelectorAll(".pf-month").length : 0,
            reasonText: reason ? cleanText(reason.textContent) : "",
            reasonVisible: !!(reason && reason.getClientRects().length > 0),
            hasObs: !!card.querySelector(".obs"),
          };
        });
        const pipeline = Array.from(document.querySelectorAll("#company-pipeline-table tr[data-pipeline-id]")).map((tr) => ({
          id: tr.getAttribute("data-pipeline-id") || "",
          state: tr.getAttribute("data-pipeline-state") || "",
        }));
        const pipeEmpty = document.querySelector("#company-pipeline-empty");
        return {
          hash: location.hash,
          href: location.href,
          h1: cleanText((document.querySelector("#view h1") || {}).textContent || ""),
          companyId: sec ? (sec.getAttribute("data-company-id") || "") : "",
          notFound: !!notFound,
          notFoundText: notFound ? cleanText(notFound.textContent) : "",
          identity: cleanText((document.querySelector("#company-identity") || {}).innerText || ""),
          rowCount: cleanText((document.querySelector("#company-row-count") || {}).textContent || ""),
          inlineCount: cleanText((document.querySelector("#company-row-count-inline") || {}).textContent || ""),
          statCount: cleanText((document.querySelector("#company-evidence-count") || {}).textContent || ""),
          rows,
          assets,
          pipeline,
          pipelineEmpty: !!(pipeEmpty && pipeEmpty.getClientRects().length > 0),
          pipelineEmptyText: pipeEmpty ? cleanText(pipeEmpty.textContent) : "",
          pipelineCount: cleanText((document.querySelector("#company-pipeline-count") || {}).textContent || ""),
          overflow,
        };
      });
    }

    async function focusSearchByKeyboard(page) {
      await page.evaluate(() => { if (document.activeElement && document.activeElement.blur) document.activeElement.blur(); });
      let tabs = 0;
      let focused = "";
      for (let i = 0; i < 160; i++) {
        await page.keyboard.press("Tab");
        tabs += 1;
        focused = await page.evaluate(() => (document.activeElement && document.activeElement.id) || "");
        if (focused === "company-search") break;
      }
      return { tabs, focused };
    }

    async function snapEmpty(page) {
      return page.evaluate(() => {
        const cleanText = (s) => String(s == null ? "" : s).replace(/\s+/g, " ").trim();
        const overflow = {
          innerWidth: window.innerWidth,
          docScrollWidth: document.documentElement.scrollWidth,
          bodyScrollWidth: document.body.scrollWidth,
          overflow: Math.max(document.documentElement.scrollWidth, document.body.scrollWidth) - window.innerWidth,
        };
        const el = document.querySelector("#company-search-empty");
        const status = document.querySelector("#company-search-status");
        const rect = el ? el.getBoundingClientRect() : null;
        return {
          hash: location.hash,
          h1: cleanText((document.querySelector("#view h1") || {}).textContent || ""),
          statusText: cleanText(status ? status.innerText : ""),
          emptyExists: !!el,
          emptyVisible: !!(el && el.getClientRects().length > 0 && rect && rect.width > 0 && rect.height > 0),
          resultsCount: document.querySelectorAll("#company-search-results li").length,
          overviewVisible: !!document.querySelector("#view [data-view-section='overview']"),
          notFound: !!document.querySelector("[data-company-not-found]"),
          overflow,
        };
      });
    }

    async function runViewport(name, width, height, checkAllRoutes) {
      const errors = [];
      const flowErrors = [];
      const ctx = await browser.newContext({ viewport: { width, height } });
      const page = await ctx.newPage();
      const watch = (p, label) => {
        p.on("pageerror", (e) => errors.push(`${label} pageerror: ${String(e)}`));
        p.on("console", (m) => { if (m.type() === "error") errors.push(`${label} console.error: ${m.text()}`); });
        p.on("requestfailed", (r) => errors.push(`${label} requestfailed: ${r.url()} :: ${((r.failure() && r.failure().errorText) || "failed")}`));
      };
      watch(page, name);

      /* 1. Cold open #company/nittetsu-mining */
      await page.goto(base + "#company/nittetsu-mining", { waitUntil: "networkidle" });
      const coldWait = await waitSel(page, '#view [data-company-id="nittetsu-mining"]');
      if (!coldWait) flowErrors.push("cold open did not render #company/nittetsu-mining");
      await sleep(80);
      const coldCompany = await snapCompany(page);

      /* 2. Overview -> real click -> company -> browser back */
      await page.goto(base + "?from=overview", { waitUntil: "networkidle" });
      const overviewWait = await waitSel(page, "#view [data-view-section='overview']");
      if (!overviewWait) flowErrors.push("overview did not render at the site root");
      await sleep(80);
      const overview = await snapOverview(page);

      const linkSel = '#company-directory a[data-company-link="nittetsu-mining"]';
      const linkInfo = await page.evaluate((sel) => {
        const el = document.querySelector(sel);
        if (!el) return null;
        el.scrollIntoView({ block: "center", inline: "nearest" });
        const r = el.getBoundingClientRect();
        const x = r.left + r.width / 2;
        const y = r.top + r.height / 2;
        const hit = document.elementFromPoint(x, y);
        return {
          x, y, width: Math.round(r.width), height: Math.round(r.height),
          hitTag: hit ? hit.tagName : "",
          hitLink: !!(hit && hit.closest && hit.closest(sel)),
          href: el.getAttribute("href") || "",
        };
      }, linkSel);
      let clickCompany = null;
      if (linkInfo && linkInfo.hitLink) {
        await page.mouse.click(linkInfo.x, linkInfo.y);
        const cw = await waitSel(page, '#view [data-company-id="nittetsu-mining"]');
        if (!cw) flowErrors.push("real click on overview link did not open #company/nittetsu-mining");
        await sleep(80);
        clickCompany = await snapCompany(page);
      } else {
        flowErrors.push("overview link for nittetsu-mining was not clickable");
      }
      await page.goBack();
      const bw = await waitSel(page, "#view [data-view-section='overview']");
      if (!bw) flowErrors.push("browser back from company page did not return to the overview");
      await sleep(80);
      const backOverview = await snapOverview(page);

      /* 3. Keyboard-only search: Tab to input, type Nittetsu, press Enter */
      const focus1 = await focusSearchByKeyboard(page);
      let suggestions = [];
      if (focus1.focused === "company-search") {
        await page.keyboard.type("Nittetsu");
        await sleep(100);
        suggestions = await page.evaluate(() => Array.from(document.querySelectorAll("#company-search-results a[data-search-result]")).map((a) => a.getAttribute("data-search-result") || ""));
        await page.keyboard.press("Enter");
        const sw = await waitSel(page, '#view [data-company-id="nittetsu-mining"]');
        if (!sw) flowErrors.push("keyboard search Enter did not open #company/nittetsu-mining");
      } else {
        flowErrors.push("keyboard Tab navigation did not reach #company-search");
      }
      await sleep(100);
      const searchCompany = await snapCompany(page);

      /* 4. Named empty state: Tab to input, type unknown query, press Enter */
      await page.goBack();
      const ow2 = await waitSel(page, "#view [data-view-section='overview']");
      if (!ow2) flowErrors.push("browser back after keyboard search did not return to overview");
      await sleep(80);
      const focus2 = await focusSearchByKeyboard(page);
      let emptyTyped = null;
      let emptyAfterEnter = null;
      if (focus2.focused === "company-search") {
        await page.keyboard.type("zzzz-no-company");
        await sleep(100);
        emptyTyped = await snapEmpty(page);
        await page.keyboard.press("Enter");
        await sleep(120);
        emptyAfterEnter = await snapEmpty(page);
      } else {
        flowErrors.push("keyboard Tab navigation did not reach #company-search for the empty-state test");
      }

      /* 5. Compare 3 exports with page-rendered data */
      const exports = {};
      for (const cid of TARGETS) {
        await page.goto(base + "#company/" + cid, { waitUntil: "networkidle" });
        const okWait = await waitSel(page, `#view [data-company-id="${cid}"]`);
        if (!okWait) flowErrors.push(`export comparison page did not render #company/${cid}`);
        await sleep(60);
        const snap = await snapCompany(page);
        const rel = `data/companies/${cid}.json`;
        let localText = "";
        try { localText = fs.readFileSync(path.join(ROOT, rel), "utf8"); } catch (e) { localText = ""; }
        let served = { status: 0, text: "" };
        try { served = await getText(base + rel); } catch (e) { served = { status: 0, text: String(e) }; }
        exports[cid] = {
          snap,
          localText,
          servedStatus: served.status,
          servedText: served.text,
          servedBytesEqual: served.status === 200 && served.text === localText,
        };
      }

      /* 6. All 43 company ids resolve in the browser (1440 viewport proof) */
      let allRoutes = null;
      if (checkAllRoutes) {
        const p2 = await ctx.newPage();
        watch(p2, name + " all-routes");
        await p2.goto(base + "?allroutes=1", { waitUntil: "networkidle" });
        await waitSel(p2, "#view [data-view-section='overview']");
        const entries = [];
        const routeErrors = [];
        for (const c of ALL_COMPANIES) {
          const cid = c.id;
          await p2.evaluate((id) => { location.hash = "#company/" + encodeURIComponent(id); }, cid);
          const ok = await waitFn(p2, (id) => !!document.querySelector(`#view [data-company-id="${id}"]`) && !document.querySelector("[data-company-not-found]"), cid, 4000);
          const info = await p2.evaluate(() => {
            const cleanText = (s) => String(s == null ? "" : s).replace(/\s+/g, " ").trim();
            return {
              hash: location.hash,
              companyId: (document.querySelector("#view [data-company-id]") || { getAttribute: () => "" }).getAttribute("data-company-id") || "",
              h1: cleanText((document.querySelector("#view h1") || {}).textContent || ""),
              notFound: !!document.querySelector("[data-company-not-found]"),
            };
          });
          if (!ok) routeErrors.push(cid);
          entries.push({ id: cid, ok, hash: info.hash, companyId: info.companyId, h1: info.h1, notFound: info.notFound });
        }
        allRoutes = {
          total: ALL_COMPANIES.length,
          checked: entries.length,
          errors: routeErrors,
          notFoundCount: entries.filter((e) => e.notFound || !e.companyId || e.companyId !== e.id).length,
          entries,
        };
        await p2.close();
      }

      await ctx.close();
      if (errors.length) allErrors.push(...errors);
      return {
        viewport: { width, height },
        errors,
        flowErrors,
        overview,
        linkInfo,
        clickCompany,
        backOverview,
        coldCompany,
        focusSearch: focus1,
        suggestions,
        searchCompany,
        focusEmpty: focus2,
        emptyTyped,
        emptyAfterEnter,
        exports,
        allRoutes,
      };
    }

    const out = {
      expectedSentence: EXPECTED,
      targets: TARGETS,
      viewports: {
        "1440x900": await runViewport("1440x900", 1440, 900, true),
        "390x844": await runViewport("390x844", 390, 844, false),
      },
      consoleErrors: allErrors,
    };
    process.stdout.write(JSON.stringify(out));
  } finally {
    await browser.close();
    server.close();
  }
})().catch((e) => {
  process.stderr.write("product_ui_runner: " + ((e && e.stack) || e) + "\n");
  process.exit(1);
});
