#!/usr/bin/env node
/* DOM smoke test for the static site.
   Needs jsdom and a running local server (python3 -m http.server 3000).
   Run:  NODE_PATH=/path/to/node_modules node scripts/smoke_dom.js http://127.0.0.1:3000/
   Exit 0 = every view renders with content and no visible 'undefined', 'NaN' or '[object Object]'.
*/
const { JSDOM, VirtualConsole } = require("jsdom");

const BASE = process.argv[2] || "http://127.0.0.1:3000/";
const errors = [];
const vc = new VirtualConsole();
vc.on("jsdomError", (e) => {
  // jsdom does not implement window.scrollTo(); that is a jsdom limit, not a site error
  if (!/Not implemented: Window's scrollTo/.test(e.message)) errors.push("jsdomError: " + e.message);
});
vc.on("error", (m) => errors.push("console.error: " + m));

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

(async () => {
  const dom = await JSDOM.fromURL(BASE, {
    runScripts: "dangerously",
    resources: "usable",
    pretendToBeVisual: true,
    virtualConsole: vc,
    beforeParse(w) {
      // jsdom has no fetch(); provide one that resolves relative paths against BASE
      w.fetch = (u) => fetch(new URL(u, BASE).href);
    },
  });
  const { window } = dom;
  const doc = window.document;
  for (let i = 0; i < 60 && !doc.querySelector("#tabs button"); i++) await sleep(100);
  if (!doc.querySelector("#tabs button")) {
    console.error("FAIL: tabs did not render");
    process.exit(1);
  }
  const views = ["changed", "dec-Enter", "dec-Hold", "dec-Add", "dec-Trim", "dec-Exit", "ledger", "contracts", "monday", "exceptions", "physical", "ipo-pipeline"];
  let fail = 0;
  for (const v of views) {
    const btn = doc.querySelector(`#tabs button[data-view="${v}"]`);
    if (!btn) { console.error("FAIL missing tab", v); fail++; continue; }
    btn.click();
    await sleep(30);
    const view = doc.querySelector("#view");
    const text = view.textContent;
    const h1 = (view.querySelector("h1") || {}).textContent || "";
    const r = {
      rankCards: view.querySelectorAll(".rank-card").length,
      tableRows: view.querySelectorAll("tbody tr").length,
      contracts: view.querySelectorAll(".contract").length,
      assets: view.querySelectorAll(".asset").length,
      extLinks: view.querySelectorAll('a[href^="http"]').length,
      chars: text.length,
    };
    const bad = ["undefined", "NaN", "[object Object]"].filter((s) => text.includes(s));
    if (bad.length || r.chars < 200) { console.error("FAIL view", v, "bad:", bad, "chars:", r.chars); fail++; }
    else console.log(`${v.padEnd(10)} h1="${h1}" cards=${r.rankCards} rows=${r.tableRows} contracts=${r.contracts} assets=${r.assets} links=${r.extLinks}`);
  }
  doc.querySelector('#tabs button[data-view="ledger"]').click();
  await sleep(20);
  const dec = doc.querySelector("#f-dec");
  dec.value = "Trim"; dec.dispatchEvent(new window.Event("change"));
  await sleep(20);
  const trimRows = doc.querySelectorAll("#view tbody tr").length;
  console.log("ledger filter Trim rows =", trimRows);
  if (trimRows < 1) { console.error("FAIL ledger Trim filter empty"); fail++; }
  const txt = doc.querySelector("#f-text");
  txt.value = "Heidelberg"; txt.dispatchEvent(new window.Event("input"));
  await sleep(20);
  const searchRows = doc.querySelectorAll("#view tbody tr").length;
  console.log("ledger search 'Heidelberg' with Trim filter rows =", searchRows);
  if (searchRows !== 2) { console.error("FAIL search/filter expected 2 rows, got", searchRows); fail++; }

  doc.querySelector('#tabs button[data-view="exceptions"]').click();
  await sleep(20);
  const excCards = doc.querySelectorAll("#view .rank-card").length;
  console.log("exception items =", excCards);
  if (excCards < 1 || excCards > 5) { console.error("FAIL exception list must have 1..5 items"); fail++; }
  const tb = doc.querySelector("[data-triage]");
  if (tb) { tb.click(); await sleep(20); if (!doc.querySelector(".triage button.on")) { console.error("FAIL triage did not toggle"); fail++; } }

  if (!doc.querySelector(".label-bar").textContent.includes("OPEN SOURCE")) { console.error("FAIL disclaimer missing"); fail++; }

  if (errors.length) { console.error("Console/jsdom errors:", errors.slice(0, 5)); fail++; }
  console.log(fail ? `smoke_dom: ${fail} FAILURES` : "smoke_dom: all views rendered OK");
  process.exit(fail ? 1 : 0);
})().catch((e) => { console.error("smoke_dom crashed:", e.message); process.exit(1); });
