# Smallcap Codex - International Small-Cap Evidence Ledger

An open-source research tool for anyone interested in international small-cap stocks.
It is a semantic-zoom decision dashboard built around five decisions - Enter, Hold,
Add, Trim, Exit - with every evidence row linked to a primary source.

**Open-source research tool, not investment advice. MIT licensed.**
Maintainer: Max Le, Chicago, Illinois, USA.

Live site: GitHub Pages from the `main` branch root (see the repository home page
for the current URL). To run it yourself, serve this folder with any static file
server and open `index.html`. There is no build step and no backend.

## Who this is for

- Individual investors and students researching non-US small caps in Japan, Korea,
  Europe, India, Taiwan, Thailand, Malaysia, Philippines, Brazil, Peru, South Africa, the Middle East and Africa who want primary filings in one place, in English, with magnitudes
  sized against shares outstanding, free float, or market cap.
- Anyone who wants a forkable starting point: add your own companies, evidence
  rows, and physical assets in `data/*.json`, keep the provenance checks, and
  publish your own ledger. See [CONTRIBUTING.md](CONTRIBUTING.md).

## What is in the tool


- **What changed** (first screen): evidence rows filed since the last review (`2026-11-01`), ranked.
- **Five decision views**: Enter, Hold, Add, Trim, Exit. Each shows the question from the spec and the cited rows that touch it.
- **Evidence Ledger**: 109 cited rows across 43 asset-heavy international small caps in 27 countries (4 Japan, 3 Korea, 17 Europe, 2 India, 1 South Asia, 2 Taiwan, 2 Thailand, 1 Malaysia, 2 Philippines, 2 Brazil, 1 Peru, 2 South Africa, 2 Middle East, 2 Africa). Each row has company, country, event, date, magnitude versus shares outstanding / free float / market cap, primary source link, confidence and the decision it touches. Ledger filters live in the URL hash (`#ledger?decision=...&country=...&text=...`), so reload keeps them and a filtered view can be deep-linked.
- **Thesis contracts**: one card per company with the thesis, kill criteria, and the rows that confirm, break or watch it. Market cap and free float show every stored note; computed values carry a visible `derived` label beside their inputs.
- **Monday review pack**: dated `2026-12-28`, a weekly review sequence anyone can reuse.
- **Daily exception list**: maximum five rows filed since the last review, ranked; in-browser triage buttons.
- **Haptic sound**: navigation feels physical, like the continuous-UI reference that inspired the altitude control. Zoom detents rise in pitch as you go Overview, Read, Inspect; expanding, collapsing, dragging to re-sort, traversing a decision edge, triage, sorting and the provenance note each have a short synthesized tick or thock (WebAudio, no audio files, no network), mirrored by vibration on devices that support it. Sound starts only after your first click and the SOUND ON/OFF toggle in the altitude bar is remembered in your browser.
- **Physical Reality**: 110 registered assets. 14 have a free Sentinel-2 L2A availability check (scenes in the last 90 days within about 650 m of a recorded point; the point is not the plant polygon for every asset). 96 are marked "asset registered, no free image check yet". **No change detection was run and no physical change is claimed.**
- **IPO pipeline**: 9 IPO pipeline rows across 4 countries (India, Japan, Saudi Arabia, South Korea). Each row names the company, country, exchange it will list on, the size or raise as filed, filing date, status, lifecycle state, scheduled listing date where the source states one, and a free primary source link with its source date. Approval rows also show the approval date, any approval expiry the source's own rule gives, and staleness (open or lapsed). The three Saudi CMA rows use the CMA rule: the approval lapses if the offering and listing are not completed within six months of the board resolution, and the page states that rule above the table with its source link. The two TSE listing approvals give approval dates and scheduled listing dates and state no expiry period, so their approval_expiry is empty. BaraSeen Medical (CMA approval 2026-06-24, expiry 2026-12-24) is the lapsed row; it was the one Nomu approval still underway in the 30 September 2026 CMA announcement set that the first eight rows missed. Ranges are shown as filed; currencies are not converted unless the source gives both figures.

## Corrections record

Claims checked against primary sources, and wording that was corrected or dropped,
are recorded in [CORRECTIONS.md](CORRECTIONS.md) so future copy does not repeat
superseded lines.

## Data rules

- Free data only. No paid feeds (no Planet, 2iQ, Bloomberg).
- Every evidence row links to a primary filing, notice or company regulatory release.
- Magnitudes marked "derived" use only numbers stated in the cited sources and show the inputs.
- Missing data stays visibly missing: "not checked" or "not enough data".
- Market cap stays "not verified" for Ponsse and Danieli; free float stays "not checked" where not proven; no prices or weights are shown.
- **Universe, Pipeline and Exited**: named views that work from the URL (`#universe`, `#pipeline`, `#exited`). The footer shows data counts for the three: 43 Universe, 9 Pipeline, 0 Exited. Every ledger company and every pipeline row carries one `lifecycle_state` (`in-universe`, `pipeline` or `exited`). An exited company drops out of the default Evidence Ledger and stays on the Exited view with its exit reason, date and source link. A listed pipeline row and its ledger company name each other (`from_pipeline_id`, `became_company_id`), and both links show on the page.
- IPO pipeline rows use free regulator filing pages, exchange listing outlines or regulator press releases only. A row with no primary source or no source date is not added; each row is stored in its own data file so one bad row cannot break the ledger.
- IPO approval rows carry the approval date and any expiry the source's own rule gives: a Saudi CMA approval is valid for six months from the CMA Board resolution date and is cancelled if the offering and listing are not completed in that period; a TSE listing outline gives a scheduled listing date and no expiry period. staleness is open while the approval is unexpired and no listing has happened, and lapsed when the expiry date is on or before the watch as-of date. A row with a scheduled listing date after the as-of date is waiting for a known day and must be open, not lapsed. A row whose watch as-of date is on or after its approval expiry and still shows open fails `check_ipo_pipeline.py`.

## Files

- `index.html`, `app.js`, `styles.css` - static site, no build step, no external scripts.
- `data/companies.json` - 43 companies, thesis, kill criteria, market cap / free float with source or "not checked"; each company has `lifecycle_state` (`in-universe` or `exited`), an exited company carries `exit_reason`, `exit_date`, `exit_source_title` and `exit_source_url`, and a company that came from the pipeline carries `from_pipeline_id`.
- `data/evidence.json` - 109 evidence rows with primary source links and as-of dates.
- `data/ipo_pipeline.json` - 9 IPO pipeline rows across 4 countries (India, Japan, Saudi Arabia, South Korea), each with exchange, size or raise as filed, filing date, status, scheduled_listing_date (null where the source states none), lifecycle_state (`pipeline` while in the watch), became_company_id (null until it becomes a ledger company), source link and source date; approval rows also carry approval_date, approval_expiry (null where the source states no expiry period), approval_rule, approval_note and staleness. The top-level approval_rule_note and source link hold the sighted CMA six-month expiry rule shown above the table.
- `data/assets.geo.json` - registered physical assets with address / coordinates source.
- `data/physical_checks.json` - output of the free Sentinel-2 STAC availability check (as-of timestamp inside).
- `data/link_allowlist.json` - URL-level link allowlist with one entry per exact URL, each naming host, every citing record in `records`, reason, `last_hand_checked` date and explicit `expected_codes`. `expected_count` for `bot_blocked` and `tolerated_failures` counts URLs, not citations. The checked `bot_blocked` URL multiset must equal the allowlist, every listed URL must still be cited by data, `last_hand_checked` must be within 30 days, and a listed `bot_blocked` link may return only `403`. Tolerated DART/KRX links pass whether they return `000` or `403` (their expected codes) or answer `200`; `tolerated_failures` `expected_count` drift is information only. A 404, 410 or 500 on a listed URL fails, and a 429 is reported as rate limiting, not as a 403 bot block. An unlisted failing URL, duplicate URL entry, records mismatch, stale date or `bot_blocked` count difference fails the blocking lane.
- `data/provenance.json` - machine-readable provenance for every rendered figure: source file, committed-file sha256, a scalar field path or a declared derived path, fetched date and stable content-derived id. Counts and rank scores are declared under `derived` with a plain-word formula and recomputed from the committed data by the check. Build time lives in the separate `data/provenance_build.json`, so a no-op refresh has an empty diff in `data/provenance.json`. Click any figure on the page to open its one-line source note; derived values also show their formula.
- `scripts/fetch_physical_checks.py` - re-runs the free check: uses recorded coordinates where present (point source named per asset), reuses a stored Nominatim geocode when one exists, otherwise geocodes the published address, then queries Element 84 Earth Search STAC (Sentinel-2 L2A) with next-link pagination so scene counts are complete. Rewrites `data/physical_checks.json` only when the result content changes; an unchanged result keeps the stored `as_of` so a no-op refresh leaves provenance unchanged.
- `scripts/check_ipo_pipeline.py` - validates `data/ipo_pipeline.json`: every row needs a company, a country already in `data/companies.json`, an exchange, a size or raise that parses as a positive number or range, a filing date, a primary https source with its source date, scheduled_listing_date (date or null) and staleness (`open` or `lapsed`); dates must parse and must not be in the future. Approval rows need an approval_date, approval_rule and approval_note that shows the approval date and expiry; a row with the six-month rule needs approval_expiry exactly six calendar months after approval_date, and a row whose source states no expiry needs approval_expiry null. A row whose watch as-of date is on or after its approval_expiry must be `lapsed` unless it is waiting for a future scheduled listing date; a row before its expiry must be `open`; a row with a future scheduled listing date must be `open`, not `lapsed`; a scheduled listing date on or before as_of cannot still show `open`. The default run plants nine bad-row defects (no source, no filing date, no source date, future date, unknown country, unparseable size value, expiry date on or before as_of with staleness open, scheduled listing date on or before as_of still open, lapsed row with a future scheduled listing date), requires checker exit 1 with the exact FAIL line, restores the file byte-for-byte and prints the matching sha256. `--check-only` runs row checks without mutation proofs.
- `scripts/check_universe.py` - validates lifecycle states, exits and one-lookup pipeline links across `data/companies.json` and `data/ipo_pipeline.json`: unknown state, a company that is both in-universe and exited, a pipeline row with no state, an exited company with no reason, date or source, a company with no state, and a one-way `from_pipeline_id` / `became_company_id` link all fail with the exact data path. Default run plants ten mutation proofs, requires checker exit 1 with the exact FAIL line, restores both files byte-for-byte and prints the matching sha256. `--check-only` runs checks without mutation proofs.
- `scripts/validate_data.py` - offline schema, coverage, missing-data and privacy checks (no email, no phone, no placeholders; `owner_mailing_address` is pinned to `Chicago, Illinois, USA`; no street-address shape, meaning street number plus street name, unit or state plus ZIP, in any published file).
- `scripts/check_site.py` - local checks: references, JS syntax, walkthrough figures (`check_doc_numbers.py`), served smoke test.
- `scripts/check_links.py` - link check split into a blocking lane and a slow network lane. `--blocking` runs the self-test and validates `data/link_allowlist.json` only, uses no network, and gates a merge. `--slow` (the default no-argument run) validates the allowlist, fetches every unique cited URL, reports each URL and its result, and does not gate a merge. Identical URLs are deduplicated for fetching and counting, so a URL cited by several records is fetched once and counts once. A 403 response is blocked only when the exact URL is listed in `data/link_allowlist.json` under `bot_blocked` with host, `records`, reason, `last_hand_checked` date and `expected_codes: ["403"]`; a 429 is treated apart as a rate limit, not a bot block. A listed URL with an unexpected code (404, 410, 500 or 429) fails the slow lane; a listed URL whose `last_hand_checked` is older than 30 days fails blocking validation; and every listed URL must still be cited by `data/evidence.json`, `data/companies.json` or `data/assets.geo.json`. The observed `bot_blocked` URL multiset must match the allowlist, each `records` list must name every citing record, and `expected_count` counts URLs, not citations. Tolerated DART/KRX URLs in `tolerated_failures` pass whether they fail with `000` or `403` or answer `200`; `expected_count` drift is printed as information, not an error. The slow lane fails only on unexpected failures, document mismatches or a failed `bot_blocked` allowlist check. Each failing URL gets one sequential retry after a short pause and is annotated with fetch time, HTTP code and retry code; a batch `000` that answers `200` on retry is recorded as network drift, never as a data failure. It also checks linked document date and title against the row, and prints each FAIL line with that link's own HTTP code (a timeout prints `000`). Fetches unique URLs concurrently, keeping the same output order.
- `scripts/check_capped_rule.py` - runs the stored capped-count fixture every time: renders `app.js` with `tests/fixtures/capped_count_sample.json` (capped must read "at least N"; uncapped must read exact) and requires the STAC page guard to reject a full 100-feature page with no next link and no cap flag.
- `scripts/check_ui_states.py` - Playwright pass over the states a stranger can reach in all 15 views: no hash, hash deep links, unknown hashes, reload mid-view (ledger reload must keep `text=Heidelberg`), filtered ledger deep link `#ledger?decision=Add&country=India&text=MOIL`, filter change updating the hash, reload keeping `#ledger?decision=Enter&text=buyback`, ledger filter/search with no match, companies/assets with no physical check, 390 px narrow layout in What changed, decision views, Monday pack and Daily exceptions (headers wrap so ticker, name, score and bars stay visible), network off after load, and the offline bundle over `file://` with the network off. Each state must show its short true sentence and no console error. `--static` runs browser-free guards for the narrow CSS and ledger hash wiring.
- `scripts/smoke_dom.js` - jsdom smoke test that renders every view (needs `jsdom` and a local server).
- `scripts/check_doc_numbers.py` - checks every figure in `docs/WALKTHROUGH.md` against the data files (exit 0 = one PASS line; exit 1 names the doc line, expected value and actual value).
- `scripts/check_live_figures.py` - starts the site locally in headless Chromium, clicks all 15 views plus seven filtered ledger states (decision only, country only, text only, decision plus country, decision plus text, country plus text, and all three), traces every visible number to `data/*.json` through the rendering code in `app.js`, and fails on any number with no data source or a wrong value. It also fails when a stamped string field renders a different ordered sequence of numbers than the stored string with a leading minus sign kept (one matching member is not enough), or when a word-only stamped string renders different words than the stored text, when any filtered ledger count is unstamped, names a field path that does not match its filter state, or opens a note that does not name an existing provenance record holding the shown value, on a rendered figure sentence cut at a partial decimal or ending in a dangling operator, an unlabelled third-party quote-page figure, a capped scene count rendered as exact, and any phone or email (including `tel:` and `mailto:` links); it checks all 15 views for that contact rule and checks the exact owner line. Ignored non-data elements are listed in the script with reasons and counted in the output; only non-data elements remain ignored (the old cloud threshold and revisit note ignores are gone because both values now come from `data/physical_checks.json` constants). With `--offline dist/smallcap-codex-offline.html` it runs the same audit over `file://`, using the bundled data and requiring it to match `data/*.json`, with zero failed or external requests. Needs Node with Playwright (Chromium) and acorn; installs the npm packages once into `~/.cache/smallcap-codex-live-node` if missing. The Chromium and system libraries must be installed once on a clean machine (see "Re-run the checks").
- `scripts/provenance_derived.py` - the only source for derived specs and formulas: declares the derived values (counts, distinct counts and rank scores) used by the views, each with a plain-word formula that must name every spec input, name no input or condition the spec does not include, and a small spec recomputed from the six data files. It also declares every ledger filter state: `rows.filters.country.<code>.length`, `rows.filters.text.<row-code>.length` and combined paths such as `rows.filters.decision.Enter.country.japan.text.<row-code>.length`. A text filter state is closed over every possible query by mapping a query to the sorted row ids it selects, so any query has a derived record; the row code is part of the field path. The build writes these specs; the check fails if a stored spec or formula differs or if any filtered count has no matching derived record.
- `scripts/build_provenance.py` - rebuilds `data/provenance.json` from headless Chromium renders of all 15 views: writes file sha256, fetched dates and declared derived values, lets the runtime stamp every figure, then validates every figure and writes the content-derived figure records. Build time goes to the separate `data/provenance_build.json` that the page reads, never into `data/provenance.json`.
- `scripts/check_provenance.py` - in its default browser mode, renders all 15 views plus seven filtered ledger states in headless Chromium and verifies every figure found by the rendered-text extraction has a stamp; every stamp names one of the six data files with matching sha256 and a scalar field path or a declared derived value (a container path fails); the stored value is bound to the rendered token (exact match; latitude/longitude rounded to exactly 4 decimals; cloud_cover rounded to exactly 1 decimal with optional `%`; rank scores rounded to exactly 2 decimals; scene datetimes truncated to the date (YYYY-MM-DD) from the stored ISO timestamp, with the count of records that use that rule reported on PASS). Every stamped string field is also checked as a full ordered token list against the stored string with a leading minus sign kept, and as rendered text so word-only strings are bound too, not one member. Thesis contract cards must show every market cap and free float note and a visible derived label for computed values. Declared derived values are recomputed from `scripts/provenance_derived.py`: the stored spec must equal the generated spec, the stored formula must equal the generated formula and name its spec inputs, and the stored value must equal the generated value. Every filtered ledger state (decision only, country only, text and combined) must use the derived field path that names its filter state, and the separate `data/provenance.json` record must exist and hold the shown value. Ids are content-derived; fetched dates stay separate from build time; both this script's docstring and this precision list must declare the scene datetime date-only rule. Exits 1 with a named failure class (missing stamp, wrong hash, missing field, container field, string binding, value mismatch, derived spec, derived formula, derived mismatch, derived label, filtered ledger, and related provenance errors). Static mode (`python3 scripts/check_provenance.py --static`) reads the committed `data/*.json` and the saved DOM snapshot `tests/fixtures/dom_snapshot.json` instead of launching Chromium; it validates derived records, string bindings and all saved filtered states, prints expected and actual on each failure, and needs no browser or Node package. `--derived-only` checks only the declared derived values.
- `scripts/make_offline_bundle.py` - builds `dist/smallcap-codex-offline.html`, a single file with `styles.css`, `app.js` and all eight site data files inlined (including `provenance.json` and `provenance_build.json`; `data/link_allowlist.json` is check configuration and is not bundled). Works from `file://` with no network. `dist/` is gitignored; run this command before sharing or use the copy built by `refresh.py`.
- `scripts/check_physical_constants.py` - checks that the cloud cover threshold and nominal revisit days have one declared source: `fetch_physical_checks.py` constants equal `data/physical_checks.json` `constants`, the AST-parsed fetch filter compares `cloud_cover` with the actual declared threshold value (a literal `< 20` against constant `30` fails), `data/physical_checks.json` method text and `app.js` wording name no contradictory cloud cover or revisit number, and `app.js` reads both stored constants instead of hard-coded page text.
- `scripts/check_audit_pass6.py` - regression harness for the audit pass 6 and pass 7 defect classes (18 proofs: all filtered-state counts stamped with their own records, allowlist URL deduplication with citing records, derived formula two-way rule, broken-setup guards, allowlist honesty, fetch-filter physical constants, plant-state rule, minus signs and word-only strings, derived label on contracts, 390 px rank header, and ledger filters in the hash). In temporary copies it injects each defect, runs the relevant check, and requires that check to fail with a one-line reason showing expected and actual. Each proof requires exit 1, no traceback and the expected failure class in the output, and prints the head of stderr; browser proof 7 runs first so the precision declaration is checked before any browser. Classes 1, 6, 7, 15, 16, 17 and 18 have two modes: browser mode (default when Chromium is launchable; stronger live check) and static mode (`--mode static`, or `--red N --mode static`) which runs `check_provenance.py --static` with `PATH` empty and no browser, reading committed `data/*.json` and `tests/fixtures/dom_snapshot.json`. The default auto mode uses browser mode when Chromium is available and falls back to static mode when it is not; all other proofs never need a browser. Run `python3 scripts/check_audit_pass6.py` for the green harness (exit 0 when all 18 proofs are caught), `python3 scripts/check_audit_pass6.py --mode static` for browser-free proofs, or `python3 scripts/check_audit_pass6.py --red N` for one red proof (exits with the target check's failing code, expected 1; exit 2 means the target check passed and the defect was not caught). `--mode browser` fails with a setup error, not a caught proof, when Chromium is not launchable.
- `scripts/check_audit_pass8.py` - regression harness for the audit pass 8 check holes and honesty defects: 24 proof modules in `scripts/audit_pass8/class_NN.py`, each injecting one attack into a temporary copy and requiring the target check to fail with the expected class. `--mode static` runs browser-free proofs and prints an explicit skipped line for browser sub-proofs; `--mode browser` also runs the browser proofs of classes 13, 15, 19 and 20; `--red N` runs one proof. Exit 1 means the defect was caught; exit 2 means it was not caught or the setup was broken.
- `scripts/check_audit_pass9.py` - regression harness for audit pass 9 findings: 9 proof modules in `scripts/audit_pass9/class_NN.py`, covering the cloud threshold shadow and alias, formula condition words, duplicate rank weight and app.js weight drift, row prose number bindings, the pass 8 static harness browser proof, E39 and E43 wording, observation sources, and owner street-address shapes. Same `--mode static|browser` and `--red N` usage.
- `scripts/check_derived_diff.py` - compares two `data/provenance.json` snapshots and prints every changed derived value and every changed figure field. Any moved derived value must be listed in `data/derived_diff_allowlist.json` with its exact field, old value and new value; otherwise it fails with `[derived diff]`. `build_provenance.py` runs this comparison before writing provenance, so refresh fails closed on an unlisted derived move. `--validate-allowlist` checks the allowlist itself.
- `scripts/refresh.py` - one-command refresh: fetch physical checks (keeps the stored `as_of` when the check content is unchanged), rebuild derived `data/site.json` as_of, rebuild `data/provenance.json`, build the offline bundle, run the blocking check set including `check_provenance.py`, `check_physical_constants.py`, `check_audit_pass6.py`, the offline `file://` audit and `check_links.py --blocking`, then run the slow `check_links.py --slow` network lane, compare doc figures; exits 1 on stale figures without rewriting the doc; `--update-doc` rewrites only the changed figures and re-runs the checks. The blocking check set must be green for a merge. The `check_links.py --slow` network lane is a slow lane and does not gate a merge; it still runs and reports every URL, retry and drift classification. It writes local files only: it does not commit or push, so the live site shows the last published commit until you publish, and `dist/smallcap-codex-offline.html` is the fresh copy.
- `tests/fixtures/dom_snapshot.json` - saved DOM snapshot fixture for static provenance mode: app.js hash, stamped string-field bindings (numbers and rendered text), all seven saved filtered ledger states and the rendered contract cards (derived labels and notes). Regenerate it after an intentional app.js change; `check_provenance.py --static` fails when the app hash or a saved value is stale.
- `docs/COVERAGE_EXPANSION.md` - the missing-firms list: how big the full international small-cap universe is, which markets and named companies to add next (developed, emerging, frontier), the upcoming IPO / spin-off pipeline to watch, and the primary filing source for each market.
- `docs/WALKTHROUGH.md` - five-minute walkthrough: what to open first, the five decision views, the Monday pack, Physical Reality, the IPO pipeline watch, the three limits, the offline fallback and the refresh steps.
- `CORRECTIONS.md` - copy corrections record: corrected wording and primary sources for the audit items.

## Re-run the checks

On a clean machine, install Playwright's Chromium and its Linux system libraries once. The headless figure check uses the Playwright and acorn packages installed into `~/.cache/smallcap-codex-live-node`:

```bash
npm install --prefix ~/.cache/smallcap-codex-live-node --no-audit --no-fund playwright acorn
~/.cache/smallcap-codex-live-node/node_modules/.bin/playwright install --with-deps chromium
```

`--with-deps` needs root for the system libraries (`sudo` the second command if needed). To use a different Chromium, set `SMALLCAP_CHROMIUM` to its path; to use another module folder, set `NODE_PATH`. Without Chromium and its system libraries, `check_live_figures.py` fails with "Chromium libraries missing".

### Which checks need a browser

Checks that need a browser (headless Chromium through Playwright, plus Node packages `playwright` and `acorn`):

- `scripts/build_provenance.py`
- `scripts/check_live_figures.py` (default HTTP mode and `--offline`)
- `scripts/check_provenance.py` (default browser mode; `--static` is the no-browser mode)
- `scripts/check_ui_states.py`
- `scripts/refresh.py` (it runs the browser checks above)
- `scripts/check_audit_pass6.py --mode browser`, and the auto mode when Chromium is launchable, for the browser proofs of classes 1, 6, 7, 15, 16, 17 and 18.
- `scripts/check_audit_pass8.py --mode browser`, and the auto mode when Chromium is launchable, for the browser proofs of classes 13, 15, 19 and 20.

If Chromium or its system libraries are not available, these browser checks must be labelled unverified. Do not report them as passing or as catching a red proof.

Checks that do not need a browser:

- `scripts/validate_data.py`
- `scripts/check_site.py` (needs Node for syntax check and local HTTP smoke test; no Chromium)
- `scripts/check_doc_numbers.py`
- `scripts/check_physical_constants.py`
- `scripts/check_provenance.py --derived-only`
- `scripts/check_provenance.py --static` (reads committed `data/*.json` and `tests/fixtures/dom_snapshot.json`; no Chromium and no Node package)
- `scripts/check_audit_pass6.py --mode static` (all 18 red proofs, including static proofs for classes 1, 6, 7, 15, 16, 17 and 18; runs with `PATH` empty; no browser and no Node)
- `scripts/check_audit_pass8.py --mode static` (browser-free proofs; prints explicit skipped lines for browser sub-proofs in classes 13, 15, 19 and 20; no browser and no Node)
- `scripts/check_audit_pass9.py --mode static` (all 9 red proofs; no browser)
- `scripts/check_audit_pass6.py` auto mode when Chromium is not launchable (falls back to static mode for classes 1, 6, 7, 15, 16, 17 and 18; the output states `mode=static, no browser`)
- `scripts/check_links.py` (needs internet; no browser)
- `scripts/fetch_physical_checks.py` (needs internet; no browser)
- `scripts/make_offline_bundle.py`
- `scripts/check_capped_rule.py` (needs Node with `jsdom`; no Chromium)
- `scripts/smoke_dom.js` (needs Node with `jsdom` and a local server; no Chromium)

The static mode reads the saved rendered DOM snapshot, not a live render. It proves the committed data, derived records, saved bindings and saved filtered states agree; the browser mode remains the stronger check of the actual running page.

The blocking check set must be green for a merge. The `scripts/check_links.py --slow` network lane is a slow lane and does not gate a merge; run it to review each URL, retry annotation and drift classification.

```bash
python3 scripts/refresh.py   # fetch, rebuild, blocking checks, slow link lane, compare doc figures
./scripts/refresh.py         # same command; all 24 scripts under scripts/ are mode 100755 (the audited 6cabd8f tree had 22 top-level scripts; this pass adds check_audit_pass9.py and check_slice2_values.py)
python3 scripts/validate_data.py      # offline data + privacy checks
python3 scripts/check_site.py         # static + served smoke test
python3 scripts/check_doc_numbers.py  # figures in docs/WALKTHROUGH.md match data/*.json
python3 scripts/check_ipo_pipeline.py # validate IPO pipeline rows and run nine mutation proofs
python3 scripts/check_universe.py     # validate lifecycle states, exits and pipeline cross-links (ten mutation proofs)
python3 scripts/check_physical_constants.py  # physical method constants agree across fetch script, data and page
python3 scripts/check_live_figures.py # rendered site figures match data/*.json (headless Chromium)
python3 scripts/build_provenance.py    # rebuild data/provenance.json from rendered figures
python3 scripts/check_provenance.py    # every figure stamped, hashes and fields match committed data (headless Chromium)
python3 scripts/check_provenance.py --static  # saved DOM snapshot + committed data; no browser
python3 scripts/make_offline_bundle.py # build dist/smallcap-codex-offline.html (single file, no network)
python3 scripts/check_live_figures.py --offline dist/smallcap-codex-offline.html  # audit the offline copy over file://
python3 scripts/check_capped_rule.py  # capped-count fixture and STAC full-page guard
python3 scripts/check_ui_states.py    # Playwright state pass across all 15 views
python3 scripts/check_audit_pass6.py  # red-proof harness: 18 proofs, browser mode when Chromium is launchable
python3 scripts/check_audit_pass6.py --mode static  # all 18 red proofs without a browser
python3 scripts/check_audit_pass8.py --mode static  # pass 8 proofs with explicit skipped lines for browser sub-proofs
python3 scripts/check_audit_pass8.py --mode browser # pass 8 proofs including the browser group
python3 scripts/check_audit_pass9.py --mode static  # all 9 pass 9 red proofs without a browser
python3 scripts/check_derived_diff.py --validate-allowlist  # check the derived-move allowlist
python3 scripts/check_links.py --blocking  # blocking: self-test and allowlist validation only (no network)
python3 scripts/check_links.py --slow      # slow network lane, non-gating: fetch, retry and drift evidence
python3 scripts/fetch_physical_checks.py   # refresh the free Sentinel-2 availability check
NODE_PATH=/path/to/node_modules node scripts/smoke_dom.js http://127.0.0.1:3000/
```

Checks are run locally; there is no CI workflow in this repo yet. Contributions that add one are welcome.

## Notes on the starter set

- This is a starter set, not a 500-name universe. It is a hand-audited sample of 43 names and 110 assets.
- No prices, valuation, entry ladders or bear/base return scenarios are computed; the reader owns those assumptions.
- Fields that a fuller product would carry but this tool does not have are labelled "not checked" or "not enough data".

## License

MIT. See [LICENSE](LICENSE). Data rows link to their primary sources; source
documents remain the property of their publishers. Satellite scene availability
comes from free Sentinel-2 data via Element 84 Earth Search STAC, and some asset
points come from OpenStreetMap Nominatim (ODbL), named per asset.
