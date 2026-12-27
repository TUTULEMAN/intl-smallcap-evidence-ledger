#!/usr/bin/env node
/* Fixture test for the capped scene-count display rule in app.js.
   Renders app.js with the stored capped sample, then with count_capped=false,
   and checks both Physical Reality and Thesis contracts. */
const fs = require("fs");
const path = require("path");
const { JSDOM, VirtualConsole } = require("jsdom");

const ROOT = path.resolve(__dirname, "..");
const FIXTURE = path.resolve(process.argv[2] || path.join(ROOT, "tests", "fixtures", "capped_count_sample.json"));
const DATA_FILES = ["data/site.json", "data/companies.json", "data/evidence.json", "data/assets.geo.json", "data/physical_checks.json", "data/ipo_pipeline.json"];
const clean = (s) => String(s == null ? "" : s).replace(/\s+/g, " ").trim();
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

function fail(label, expected, actual) {
  console.log(`FAIL check_capped_rule.py: label="${label}" expected="${expected}" actual="${actual}"`);
}
function readJson(p) {
  return JSON.parse(fs.readFileSync(p, "utf8"));
}

async function render(bundle) {
  const index = fs.readFileSync(path.join(ROOT, "index.html"), "utf8");
  const app = fs.readFileSync(path.join(ROOT, "app.js"), "utf8").replace(/<\/script/gi, "<\\/script");
  const html = index.replace(/<script src="app\.js"><\/script>/, () => `<script>${app}</script>`);
  const errors = [];
  const vc = new VirtualConsole();
  vc.on("jsdomError", (e) => {
    if (!/Not implemented: Window's scrollTo/.test(e.message)) errors.push(e.message);
  });
  vc.on("error", (m) => errors.push("console.error: " + m));
  const dom = new JSDOM(html, {
    runScripts: "dangerously",
    pretendToBeVisual: true,
    url: "http://localhost/",
    virtualConsole: vc,
    beforeParse(w) {
      w.fetch = (u) => Promise.resolve({ json: () => Promise.resolve(bundle[String(u).replace(/^\.\//, "")]) });
      w.scrollTo = () => {};
    },
  });
  const doc = dom.window.document;
  for (let i = 0; i < 100 && !doc.querySelector("#tabs button"); i++) await sleep(20);
  if (!doc.querySelector("#tabs button")) throw new Error("app did not render tabs");
  return { dom, doc, errors };
}

function viewSentence(doc) {
  return clean((doc.querySelector("#view") || {}).textContent);
}

(async () => {
  const fixture = readJson(FIXTURE);
  const fx = fixture.display;
  let ok = true;
  const baseBundle = {};
  for (const key of DATA_FILES) baseBundle[key] = readJson(path.join(ROOT, key));
  const asset = baseBundle["data/assets.geo.json"].assets.find((a) => a.id === fx.asset_id);
  const company = asset ? baseBundle["data/companies.json"].companies.find((c) => c.id === asset.company_id) : null;
  const ch = asset ? (baseBundle["data/physical_checks.json"].assets || {})[fx.asset_id] : null;
  if (!asset || !company || !ch || !ch.stac) {
    fail("capped fixture", "fixture asset with a checked STAC record in current data", `asset=${!!asset} company=${!!company} check=${!!ch}`);
    process.exit(1);
  }
  for (const capped of [true, false]) {
    const bundle = JSON.parse(JSON.stringify(baseBundle));
    const st = bundle["data/physical_checks.json"].assets[fx.asset_id];
    st.stac.scenes_in_window = fx.scenes_in_window;
    st.stac.scenes_under_30pct_cloud = fx.scenes_under_30pct_cloud;
    st.stac.count_capped = capped;
    const expectedAsset = capped
      ? fx.expected_asset_line
      : `SCENES IN 90-DAY WINDOW: ${fx.scenes_in_window} (${fx.scenes_under_30pct_cloud} with cloud cover under 30%)`;
    const expectedContract = capped
      ? fx.expected_contract_line
      : `free Sentinel-2 scenes available (${fx.scenes_in_window} in 90 days)`;
    const { dom, doc, errors } = await render(bundle);
    try {
      if (errors.length) {
        fail(`fixture render (count_capped=${capped})`, "no render or console error", errors.slice(0, 3).join(" | "));
        ok = false;
      }
      const physicalBtn = doc.querySelector('#tabs button[data-view="physical"]');
      if (!physicalBtn) throw new Error("physical tab missing");
      physicalBtn.click(); await sleep(20);
      const card = Array.from(doc.querySelectorAll("#view .asset")).find((c) => clean((c.querySelector(".name") || {}).textContent) === asset.name);
      const line = card ? Array.from(card.querySelectorAll(".obs > div")).map((d) => clean(d.textContent)).find((t) => t.startsWith("SCENES IN 90-DAY WINDOW:")) || "" : "";
      if (line !== expectedAsset) {
        fail(`Asset ${asset.name} / SCENES IN 90-DAY WINDOW (count_capped=${capped})`, expectedAsset, line || "not rendered");
        ok = false;
      }
      const contractsBtn = doc.querySelector('#tabs button[data-view="contracts"]');
      if (!contractsBtn) throw new Error("contracts tab missing");
      contractsBtn.click(); await sleep(20);
      const ccard = Array.from(doc.querySelectorAll("#view .contract")).find((c) => clean((c.querySelector("h3") || {}).textContent) === company.name);
      const row = ccard ? clean((Array.from(ccard.querySelectorAll(".kv span")).find((s) => clean(s.textContent).startsWith("Physical assets:")) || {}).textContent) : "";
      if (!row.includes(expectedContract)) {
        fail(`Contract ${company.name} / Physical assets (count_capped=${capped})`, expectedContract, row || "not rendered");
        ok = false;
      }
      if (errors.length && !clean(viewSentence(doc))) {
        fail(`fixture render (count_capped=${capped})`, "non-empty rendered view", "empty view");
        ok = false;
      }
    } finally {
      dom.window.close();
    }
  }
  if (!ok) process.exit(1);
  console.log(
    `check_capped_rule.py: PASS display fixture rendered "at least ${fx.scenes_in_window}" with capped=true and exact ${fx.scenes_in_window} with capped=false in Physical Reality and Thesis contracts`
  );
})().catch((e) => {
  fail("capped display fixture", "completed render", String((e && e.message) || e));
  process.exit(1);
});
