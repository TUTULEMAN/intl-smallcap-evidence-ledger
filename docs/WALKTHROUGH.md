# Smallcap Codex walkthrough (about 5 minutes)

Open the live site from the GitHub Pages link on the repository home page, or serve this folder locally and open `index.html`.

**What this is:** an open-source research tool for anyone interested in international small-cap stocks. It is not investment advice. It uses free data only. No physical change is claimed.

## Minute 0: Overview (opens first)

The site opens on **Overview** (root and `#overview`). The data as-of date is **2026-12-27**, the last review date is **2026-11-01**, and the next Monday pack date is **2026-12-28**. Click any figure to open its provenance note: source file, field, file hash, fetched date and stable id. Counts and rank scores are declared derived values; their note also shows the formula in plain words. The same stamps are in `data/provenance.json`.

Overview shows the one-sentence tool description, four counts (**46** companies, **115** evidence rows, **9** pipeline rows and **35/115** checked assets), the as-of date, the build commit, a company search box and the 46-company directory. The **What changed** view lists the evidence rows filed since the last review.

### What changed

Read the stat cards across the top:
- **29** new evidence rows since the last review.
- **46** companies in the starter universe, across **30** countries (4 Japan, 3 Korea, 20 Europe, 2 India, 1 South Asia, 2 Taiwan, 2 Thailand, 1 Malaysia, 2 Philippines, 2 Brazil, 1 Peru, 2 South Africa, 2 Middle East, 2 Africa).
- **115** cited evidence rows in total.
- **35/115** registered assets have free Sentinel-2 scenes within about 650 m of a recorded point in the last 90 days.
- **0** physical changes claimed.

Below the cards, the 29 new rows are ranked. They touch 18 companies, Nippon Soda Co., Ltd., Heidelberger Druckmaschinen AG, MOIL Limited, Severfield plc, Cementos Pacasmayo S.A.A., PPC Ltd, Kardemir Karabük Demir Çelik Sanayi ve Ticaret A.Ş., Cognor Holding S.A., ElvalHalcor Hellenic Copper and Aluminium Industry S.A., Najran Cement Company, Sinai Cement Company, Beta Glass Plc, Vetropack Holding AG, Tubacex, S.A., Cembre S.p.A., Conpet S.A., Kakuzi Plc and Fauji Cement Company Limited, in 18 countries, Egypt, Germany, Greece, India, Italy, Japan, Kenya, Nigeria, Pakistan, Peru, Poland, Romania, Saudi Arabia, South Africa, Spain, Switzerland, Turkey and United Kingdom. Each card names the source, the as-of date and the rank score.

## Freshness view

Open **Freshness** from `#freshness`. At today **2026-12-27** it has **239** rows: **129** fresh, **30** stale and **80** unknown. Rows by age band are **55** at 0-30 days, **25** at 31-90 days, **19** at 91-180 days, **60** over 180 days and **80** unknown. The view lists the 30 stale rows, the 80 unknown rows and the 20 oldest rows with company, date, age, window, status and source link.

The refresh windows are: annual report 365 days; interim report 180 days; quote or market cap 30 days; production figure 180 days; physical check 90 days; IPO rows 180 days. Rows past their own window are stale. Rows with no date are unknown, and unknown is not stale. The pinned no-stale scenario at **2024-05-22** shows the named nothing-stale sentence and **0** stale rows.

## Minutes 1 and 2: the five decision views

Each decision view repeats its decision question and lists the cited rows that touch it. Read the question first, then the four counts.

- **Enter** asks: "Is this orphan quality before coverage and perception normalise, at a price offering the required three-year bear and base return?" The view has **20** rows, **19** companies, **2** new rows, **0** break a thesis line. A note says valuation, the three-year bear and base return test and price zones are not checked; the reader owns those assumptions.
- **Hold** asks: "Is quality persisting, reinvention real, capital allocation aligned, and governance not leaking value from minorities?" The view has **96** rows, **42** companies, **26** new rows, **2** break a thesis line. A note says quality scores are not computed.
- **Add** asks: "Is there a perception or liquidity dislocation without a thesis break, with insider, major-holder, or buyback alignment and a wider valuation gap?" The view has **12** rows, **9** companies, **4** new rows, **0** break a thesis line.
- **Trim** asks: "Has price run ahead of evidence, local retail euphoria risen, position liquidity risk grown, or lifecycle quality faded?" The view has **4** rows, **3** companies, **1** new row, **3** break a thesis line. The yellow warning says the starter set has no verified price, attention or liquidity feed, so these are filed capital-return signals only and not a complete Trim screen.
- **Exit** asks: "Did thesis evidence break, guidance credibility collapse, an auditor or governance red flag appear, a controlling holder expropriate minorities, the balance sheet weaken, or a tender or squeeze-out force a decision?" The view has **20** rows, **14** companies, **1** new row, **10** break a thesis line.

For the raw list, open **Evidence Ledger** (**115** rows; filter by decision, country or text). **Thesis contracts** has **46** company cards with thesis, kill criteria and the rows that confirm, break or watch. **Daily exceptions** shows **5** items today.

## Minute 3: Monday pack

Open **Monday pack**. Review date **2026-12-28**; the window runs since **2026-11-01**. Section 01 states **46** companies across **30** countries and **115** cited evidence rows, with **29** new rows touching **18** companies and **18** countries. Section 02 says no portfolio weights, position sizes or prices are shown: no position data and no price feed. Section 05, reporting calendar: "Not enough data." Section 07 shows **3** physical-evidence cards, availability only. Section 08, decision journal: not started.

## Minute 4: Physical Reality

Open **Physical Reality**. It lists **115** registered assets across **46** companies. **35** have free Sentinel-2 L2A scenes within about 650 m of a recorded point in the last 90 days; **80** are marked "asset registered, no free image check yet". The check ran as of **the timestamp shown on the page**.

Read the warning on the page: "What this is not: no footprint, yard, stockpile, ship or construction measurement was run. No claim is made that a plant is busy, idle, expanding or damaged." Each checked card shows the scene count, window, latest scene, clearest scene, point and check as-of, and opens a month-by-month bar strip (scenes versus clear scenes) with the latest clear scene date and the cited source link. Each unchecked card shows its named reason, not a blank row. Coverage is classified low diversity: OpenStreetMap Nominatim supplies 22 of 35 checked points, above half, and only 35 of 115 assets are checked. Coverage by asset type, company country and region is stored in `data/physical_checks.json`; the 30-day external denominator quotes the STAC service count 663 beside ours 663 (0.0% difference). Coordinates added or changed after commit `18109e3` carry a cited source URL and read date in `data/assets.geo.json`; legacy checked points unchanged from that commit are exempt. The point is not the plant polygon for every asset; each card names the point source (OpenStreetMap Nominatim, an official site map, public map place data, Global Energy Monitor wiki, GLEIF or a Géorisques regulator record), and shows the matched place name where OpenStreetMap Nominatim was used. The Onahama card uses the plant map point on the official Toho Zinc page, **36.9484 N, 140.8738 E**, and shows **45** scenes in its 90-day window.

## IPO pipeline watch

Open **IPO pipeline**. The watch lists **9** companies with a filed or approved IPO in **4** countries: India, Japan, Saudi Arabia and South Korea. Each row shows the company, country, exchange it will list on, the size or raise as filed, filing date, status, approval date and expiry where the source states an approval, scheduled listing date where the source states one, lifecycle state, staleness, and the source with its source date. The watch as-of date is **2026-12-27**. Figures are shown as the filing states them, including ranges; currencies are not converted unless the source gives both figures. A row is added only when a free primary source and its source date exist.

The page states the expiry rule above the table in one sentence with its source link: Saudi CMA approval lapses if the offering and listing are not completed within six months of the board resolution ([Saudi CMA approval notice, 30 June 2026](https://cma.gov.sa/en/MediaCenter/NEWS/Pages/CMA_N_4084.aspx)). At the watch date, **4** approval rows are open and **1** is lapsed. AlManhal Company and Arabian Romoz Company (both CMA board resolution 2026-06-29, expiry 2026-12-29) and the two TSE listing approvals (approval dates 2026-12-24 and 2026-12-25, scheduled listing dates 2027-02-03 and 2027-02-02) are open. BaraSeen Medical Company (CMA board resolution 2026-06-24, expiry 2026-12-24) is lapsed. The JPX outlines state no expiry period, so approval_expiry is empty for the two TSE rows; their scheduled listing dates (2027-02-03 and 2027-02-02) sit in scheduled_listing_date and keep them open, waiting for a known day, not stale. If a source states no scheduled listing date, scheduled_listing_date is null and the row copy says so.

BaraSeen Medical is the one Nomu approval still underway in the 30 September 2026 CMA announcement set that the first eight rows missed. It is added as IPO09 with its CMA approval notice (source date 2026-06-25). The other Nomu names in that announcement set (Khairat, Al-Rahden, Hamad M. Aldrees and Sajida International) had already lapsed by 30 September 2026 and are not added.

## Lifecycle views: Universe, Pipeline and Exited

Every ledger company and every pipeline row has one lifecycle_state: in-universe, pipeline or exited. The ledger field sits beside the research lifecycle stage and does not replace it. The footer shows **46** companies in the Universe, **9** in the Pipeline and **0** in Exited, and prints the short build commit from the commit that built the served files.

Open **Universe** from `#universe`: it lists **46** companies with lifecycle state `in-universe`. Each row shows the company, ticker, exchange, country, sector, research lifecycle, lifecycle state and pipeline origin; a company that came from the pipeline names the pipeline row it came from. Open **Pipeline** from `#pipeline`: it lists **9** pipeline rows, every row including listed ones (`pipeline` while in the watch, `in-universe` once listed), each with its scheduled listing date, staleness, lifecycle state and the ledger row it became. A listed row stays on the Pipeline view with a `listed` label and a link to its ledger row, and the same company appears in Universe. Open **Exited** from `#exited`: it lists **0** companies with lifecycle state `exited`. An exited company stays on that view with its exit reason, exit date and source link, and drops out of the default Evidence Ledger.

A pipeline row that becomes listed moves into the ledger with one lookup both ways: the ledger company row has `from_pipeline_id` naming the pipeline row it came from, and the pipeline row has `became_company_id` naming the ledger row it became and carries `lifecycle_state: "in-universe"` while keeping its pipeline history. Both links show on the page, and the listed row stays in the Pipeline view with a `listed` label and its ledger link. A company that leaves by delisting, acquisition or going dark is marked `exited` and needs `exit_reason`, `exit_date`, `exit_source_title` and `exit_source_url`; the checker fails when any of these is missing, when a lifecycle state is unknown, when a company is both in-universe and exited, when a state is missing, or when a listed pipeline row does not carry `in-universe` with its pipeline history. `python3 scripts/check_universe.py` runs eleven mutation proofs for these cases, and the named-view browser check proves a listed row still appears in Pipeline with its ledger link.

## Minute 5: three limits to keep in mind

1. **Free data only.** The site label says "FREE DATA ONLY". The Physical Reality page says commercial imagery (Planet, SkySat, SAR) was not bought or used. The checks use free Sentinel-2 scenes. Points come from OpenStreetMap Nominatim where a geocode is recorded, or from an official site map, public map place data, Global Energy Monitor wiki, GLEIF or a Géorisques regulator record, named on each card.
2. **No price or attention feed.** The Monday pack says no position data and no price feed. The Trim warning says no verified price, attention or liquidity feed. No prices or weights are shown. **2** names (Ponsse and Danieli) show market cap not verified; free float is not checked for most names.
3. **No physical change claimed.** Physical Reality is an availability check only: it asks whether free Sentinel-2 scenes exist within about 650 m of the recorded point, not what happens at the site. Change detection was not run. The view shows **0** physical changes claimed, and the note says "No physical change claimed" on every checked asset card.

## Before you change the data

Every data figure in this file is checked against the data files by `python3 scripts/check_doc_numbers.py`. Run it with the other checks after any data change; the README lists the routine.

## If the live site is down

The offline copy lives at `dist/smallcap-codex-offline.html`. It is one file with the app, styles and data inside. The `dist/` folder is not in git. Build it fresh before sharing:

```bash
python3 scripts/make_offline_bundle.py
```

Open it with no network:

```bash
open dist/smallcap-codex-offline.html
```

On Linux use `xdg-open dist/smallcap-codex-offline.html`; on Windows use `start dist\smallcap-codex-offline.html`. The file works from `file://` and makes no network requests.

## Refresh and publish
Run `python3 scripts/refresh.py` and read the PASS line. This fetches fresh physical checks, rebuilds `data/site.json` as_of, `data/provenance.json`, `data/provenance_build.json`, the saved DOM fixtures, `data/freshness.json` for the site `as_of`, the 46 company exports, `data/index.json`, `sitemap.xml`, `robots.txt` and `dist/smallcap-codex-offline.html`. It runs the 16 blocking fast gates as one step through `python3 scripts/run_fast_gates.py`, then the extra checks outside that gate set: `check_refresh_gate_coverage.py`, `check_live_figures.py` (HTTP and offline), `check_provenance.py` (browser mode), `check_provenance.py --derived-only`, `check_derived_diff.py --validate-allowlist`, `check_physical_constants.py`, `node --check app.js`, `check_capped_rule.py`, `smoke_dom.js`, `check_ui_states.py`, `check_freshness_ui.py` (local URL), `check_product_ui.py`, `check_search_fields.py`, `check_physical_ui.py`, `check_audit_pass6.py` (static and auto modes) and `check_audit_pass8.py` (static and browser modes). It then runs the slow `check_links.py --slow` network lane. The 16 blocking fast gates in `scripts/run_fast_gates.py` must be green for a merge; refresh also exits 1 if any of its extra checks fails. The `check_links.py --slow` network lane is a slow lane: it reports every URL, retries each failing URL once with fetch time, HTTP code and retry code, records a batch timeout that answers on retry as network drift, and does not gate a merge.
If a figure moved, run `python3 scripts/refresh.py --update-doc`, then read the PASS line again.
The refresh writes local files only. It does not commit or push. The live URL shows the last published commit; the fresh copy is `dist/smallcap-codex-offline.html` until you publish. To publish, commit the changed files under `data/` and `docs/WALKTHROUGH.md`, push them to `main`, wait for GitHub Pages, and check that the live `data/physical_checks.json` as-of timestamp matches the local one.
