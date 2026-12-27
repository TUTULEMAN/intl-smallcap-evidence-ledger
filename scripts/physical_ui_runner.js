/* Browser proof for the Physical Reality monthly strip and unchecked reasons.
   Loads the real page at 1440x900, snapshots every asset card, then scrolls to
   one checked asset, clicks its summary with a real mouse click and snapshots
   the opened strip. Requires playwright in LIVE_PLAYWRIGHT. */
const fs = require("fs");
const path = require("path");
const http = require("http");
const { chromium } = require(process.env.LIVE_PLAYWRIGHT || "playwright");

const ROOT = path.resolve(process.argv[2] || ".");
const TARGET_ID = String(process.argv[3] || "");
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
      res.writeHead(200, { "Content-Type": MIME[path.extname(fp)] || "application/octet-stream", "Cache-Control": "no-store" });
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
    const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 } });
    const page = await ctx.newPage();
    page.on("pageerror", (e) => errors.push("pageerror: " + String(e)));
    page.on("console", (m) => { if (m.type() === "error") errors.push("console.error: " + m.text()); });
    page.on("requestfailed", (r) => errors.push("requestfailed: " + r.url() + " :: " + ((r.failure() && r.failure().errorText) || "failed")));
    await page.goto(base + "#physical", { waitUntil: "networkidle" });
    await page.waitForSelector("#view h1");
    await page.waitForSelector(".asset[data-asset]");
    await page.waitForTimeout(120);

    const snapshot = await page.evaluate(() => {
      const cleanText = (s) => String(s == null ? "" : s).replace(/\s+/g, " ").trim();
      const cards = Array.from(document.querySelectorAll("#view .asset[data-asset]")).map((card) => {
        const id = card.getAttribute("data-asset") || "";
        const status = card.getAttribute("data-status") || "";
        const reasonEl = card.querySelector(".pf-reason");
        const details = card.querySelector("details.pf-months");
        let det = null;
        if (details) {
          const summary = details.querySelector("summary");
          const src = details.querySelector(".pf-src a");
          const months = Array.from(details.querySelectorAll(".pf-month")).map((m) => {
            const total = m.querySelector(".pf-total");
            const clear = m.querySelector(".pf-clear");
            return {
              month: m.getAttribute("data-month") || "",
              scenes: Number(m.getAttribute("data-scenes")),
              clear: Number(m.getAttribute("data-clear")),
              totalHeight: total ? total.style.height : "",
              clearHeight: clear ? clear.style.height : "",
              label: cleanText((m.querySelector(".pf-ml") || {}).textContent || ""),
            };
          });
          const strip = details.querySelector(".pf-strip");
          const rect = strip ? strip.getBoundingClientRect() : null;
          det = {
            exists: true,
            open: !!details.open,
            assetAttr: details.getAttribute("data-pf-asset") || "",
            summaryText: summary ? cleanText(summary.textContent) : "",
            summaryLatest: summary ? cleanText((summary.querySelector("[data-pd$='stac.latest_clear_date']") || {}).textContent || "") : "",
            months,
            stripVisible: !!(rect && rect.width > 0 && rect.height > 0 && getComputedStyle(strip).display !== "none" && getComputedStyle(strip).visibility !== "hidden"),
            stripWidth: rect ? Math.round(rect.width) : 0,
            stripHeight: rect ? Math.round(rect.height) : 0,
            sourceHref: src ? (src.getAttribute("href") || "") : "",
            sourceText: src ? cleanText(src.textContent) : "",
            sourceVisible: !!(src && src.getClientRects().length > 0),
          };
        }
        return {
          id,
          status,
          hasObs: !!card.querySelector(".obs"),
          reason: {
            exists: !!reasonEl,
            text: reasonEl ? cleanText(reasonEl.textContent) : "",
            code: reasonEl ? (reasonEl.getAttribute("data-reason-code") || "") : "",
            visible: !!(reasonEl && reasonEl.getClientRects().length > 0),
          },
          details: det,
        };
      });
      const viewText = cleanText((document.querySelector("#view") || {}).innerText || "");
      return {
        viewport: { width: window.innerWidth, height: window.innerHeight },
        h1: cleanText((document.querySelector("#view h1") || {}).textContent || ""),
        hash: location.hash,
        cards,
        viewText,
      };
    });

    await page.evaluate((id) => {
      const card = document.querySelector(`#view .asset[data-asset="${id}"]`);
      if (card) card.scrollIntoView({ block: "center", inline: "nearest" });
    }, TARGET_ID);
    await page.waitForTimeout(80);

    let click = { targetId: TARGET_ID, found: false };
    const targetCard = await page.$(`#view .asset[data-asset="${TARGET_ID}"]`);
    if (targetCard) {
      const summary = await targetCard.$("details.pf-months > summary");
      if (summary) {
        const box = await summary.boundingBox();
        if (box) {
          const x = box.x + box.width / 2;
          const y = box.y + box.height / 2;
          const hitBefore = await page.evaluate(({ x, y }) => {
            const el = document.elementFromPoint(x, y);
            const details = el && el.closest ? el.closest("details.pf-months") : null;
            const card = el && el.closest ? el.closest(".asset[data-asset]") : null;
            return {
              tag: el ? el.tagName : "",
              isSummary: !!(el && el.closest && el.closest("summary")),
              detailsAsset: details ? details.getAttribute("data-pf-asset") || "" : "",
              cardAsset: card ? card.getAttribute("data-asset") || "" : "",
            };
          }, { x, y });
          const before = await page.evaluate((id) => {
            const d = document.querySelector(`#view .asset[data-asset="${id}"] details.pf-months`);
            return { open: !!(d && d.open) };
          }, TARGET_ID);
          await page.mouse.click(x, y);
          await page.waitForTimeout(100);
          const after = await page.evaluate((id) => {
            const cleanText = (s) => String(s == null ? "" : s).replace(/\s+/g, " ").trim();
            const card = document.querySelector(`#view .asset[data-asset="${id}"]`);
            const d = card ? card.querySelector("details.pf-months") : null;
            const strip = d ? d.querySelector(".pf-strip") : null;
            const src = d ? d.querySelector(".pf-src a") : null;
            const openDetails = Array.from(document.querySelectorAll("#view details.pf-months[open]"));
            const rect = strip ? strip.getBoundingClientRect() : null;
            const viewport = { width: window.innerWidth, height: window.innerHeight };
            const cropped = rect ? {
              left: Math.round(rect.left), top: Math.round(rect.top), right: Math.round(rect.right), bottom: Math.round(rect.bottom),
              horizontal: rect.left >= 0 && rect.right <= viewport.width,
              vertical: rect.top >= 0 && rect.bottom <= viewport.height,
            } : null;
            return {
              open: !!(d && d.open),
              openCount: openDetails.length,
              openAsset: openDetails[0] ? openDetails[0].getAttribute("data-pf-asset") || "" : "",
              summaryText: d ? cleanText((d.querySelector("summary") || {}).textContent || "") : "",
              summaryLatest: d ? cleanText((d.querySelector("summary [data-pd$='stac.latest_clear_date']") || {}).textContent || "") : "",
              stripVisible: !!(rect && rect.width > 0 && rect.height > 0 && strip.getClientRects().length > 0),
              stripBox: rect ? { width: Math.round(rect.width), height: Math.round(rect.height) } : null,
              stripOnScreen: cropped,
              monthCount: d ? d.querySelectorAll(".pf-month").length : 0,
              visibleMonths: d ? Array.from(d.querySelectorAll(".pf-month")).filter((m) => m.getClientRects().length > 0).length : 0,
              sourceHref: src ? (src.getAttribute("href") || "") : "",
              sourceText: src ? cleanText(src.textContent) : "",
              sourceVisible: !!(src && src.getClientRects().length > 0),
              summaryVisible: !!(d && d.querySelector("summary") && d.querySelector("summary").getClientRects().length > 0),
            };
          }, TARGET_ID);
          click = {
            targetId: TARGET_ID,
            found: true,
            summaryBox: { x: Math.round(box.x), y: Math.round(box.y), width: Math.round(box.width), height: Math.round(box.height) },
            clickPoint: { x: Math.round(x), y: Math.round(y) },
            hitBefore,
            before,
            after,
          };
        } else {
          click = { targetId: TARGET_ID, found: true, error: "summary has no bounding box" };
        }
      } else {
        click = { targetId: TARGET_ID, found: true, error: "summary not found in target asset" };
      }
    }

    console.log(JSON.stringify({ snapshot, click, errors }));
  } finally {
    await browser.close();
    server.close();
  }
})().catch((e) => { console.error("physical_ui_runner: " + ((e && e.stack) || e)); process.exit(1); });
