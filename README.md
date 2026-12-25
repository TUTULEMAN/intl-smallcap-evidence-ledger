# Lizard Evidence Ledger · Physical Reality (research demo)

A public research demo: a decision dashboard built around the five decisions in the
Evidence Ledger + Physical Reality Feed concept (Max Le, 24 December 2026).

**Research demo, not investment advice. No customer commitment.**
Owner: Max Le · Chicago, Illinois, USA (name and mailing location only; no phone or email is published).

Live site (GitHub Pages, `main` branch, root): https://tutuleman.github.io/lizard-evidence-ledger/

## What is in the demo

- **What changed** (first screen): evidence rows filed since the last review (`2026-11-01`), ranked.
- **Five decision views**: Enter, Hold, Add, Trim, Exit. Each shows the question from the spec and the cited rows that touch it.
- **Evidence Ledger**: 32 cited rows across 14 asset-heavy international small caps (4 Japan, 3 Korea, 7 Europe). Each row has company, country, event, date, magnitude versus shares outstanding / free float / market cap, primary source link, confidence and the decision it touches.
- **Thesis contracts**: one card per company with the thesis, kill criteria, and the rows that confirm, break or watch it.
- **Monday review pack**: dated `2026-12-28`, drafted in the Lizard Monday sequence.
- **Daily exception list**: maximum five rows filed since the last review, ranked; demo-only triage buttons.
- **Physical Reality**: 15 registered assets. 12 have a free Sentinel-2 L2A availability check (scenes in the last 90 days within about 650 m of a recorded point; the point is not the plant polygon for every asset). 3 are marked "asset registered, no free image check yet". **No change detection was run and no physical change is claimed.**

## Spec corrections

Some lines in the research spec were wrong against primary sources (mandate and short book, emerging markets history, turnover, stock count, ownership, source separation, SEC alt-data example, SkySat prices, demand-score labels, satellite cost range). The corrected wording and sources are in [CORRECTIONS.md](CORRECTIONS.md). The demo site does not repeat the superseded lines. `scripts/validate_data.py` scans `README.md`, `CORRECTIONS.md`, `index.html` and `app.js` for six superseded phrases only (items 1 and 4 and the data-provider acronym typo); it does not scan `data/*.json` and does not cover all ten items.

## Data rules

- Free data only. No paid feeds (no Planet, 2iQ, Bloomberg).
- Every evidence row links to a primary filing, notice or company regulatory release.
- Magnitudes marked "derived" use only numbers stated in the cited sources and show the inputs.
- Missing data stays visibly missing: "not checked" or "not enough data".
- Market cap stays "not verified" for Ponsse and Danieli; free float stays "not checked" where not proven; no prices or weights are shown.

## Files

- `index.html`, `app.js`, `styles.css` - static site, no build step, no external scripts.
- `data/companies.json` - 14 companies, thesis, kill criteria, market cap / free float with source or "not checked".
- `data/evidence.json` - 32 evidence rows with primary source links and as-of dates.
- `data/assets.geo.json` - registered physical assets with address / coordinates source.
- `data/physical_checks.json` - output of the free Sentinel-2 STAC availability check (as-of timestamp inside).
- `data/provenance.json` - machine-readable provenance for every rendered figure: source file, committed-file sha256, field path, fetched date, build date (`built_at`, kept separate from fetched dates) and stable content-derived id. Click any figure on the page to open its one-line source note.
- `scripts/fetch_physical_checks.py` - re-runs the free check: uses recorded coordinates where present (point source named per asset) or OpenStreetMap Nominatim geocoding where not, then Element 84 Earth Search STAC (Sentinel-2 L2A) with next-link pagination so scene counts are complete. Rewrites `data/physical_checks.json`.
- `scripts/validate_data.py` - offline schema, coverage, missing-data and privacy checks (no email, no phone, no placeholders, no superseded spec lines).
- `scripts/check_site.py` - local checks: references, JS syntax, walkthrough figures (`check_doc_numbers.py`), served smoke test.
- `scripts/check_links.py` - online check that every cited URL still returns HTTP 200 (four hosts that block command-line clients with 403 are allowlisted and reported as blocked: emarketstorage.it for E31, E32 and the Danieli free float; ft.com for the Yamamura free float; fisco.jp for the Toho market cap; marketscreener.com for the Dongkuk free float, six links in total, all opened in a browser during research), and that the linked document date and title match the row date and cited title (URL file name date, PDF metadata date, HTML date and title words). Fetches URLs concurrently, keeping the same output order.
- `scripts/check_capped_rule.py` - runs the stored capped-count fixture every time: renders `app.js` with `tests/fixtures/capped_count_sample.json` (capped must read "at least N"; uncapped must read exact) and requires the STAC page guard to reject a full 100-feature page with no next link and no cap flag.
- `scripts/check_ui_states.py` - Playwright pass over the states a stranger can reach in all 11 views: no hash, hash deep links, unknown hashes, reload mid-view, ledger filter/search with no match, companies/assets with no physical check, network off after load, and the offline bundle over `file://` with the network off. Each state must show its short true sentence and no console error.
- `scripts/smoke_dom.js` - jsdom smoke test that renders every view (needs `jsdom` and a local server).
- `scripts/check_doc_numbers.py` - checks every figure in `docs/JON_DEMO.md` against the data files (exit 0 = one PASS line; exit 1 names the doc line, expected value and actual value).
- `scripts/check_live_figures.py` - starts the site locally in headless Chromium, clicks all 11 views, traces every visible number to `data/*.json` through the rendering code in `app.js`, and fails on any number with no data source or a wrong value. It also fails on a rendered figure sentence cut at a partial decimal or ending in a dangling operator, an unlabelled third-party quote-page figure, a capped scene count rendered as exact, and any phone or email (including `tel:` and `mailto:` links); it checks all 11 views for that contact rule and checks the exact owner line. Ignored non-data elements are listed in the script with reasons and counted in the output. With `--offline dist/lizard-demo-offline.html` it runs the same audit over `file://`, using the bundled data and requiring it to match `data/*.json`, with zero failed or external requests. Needs Node with Playwright (Chromium) and acorn; installs the npm packages once into `~/.cache/lizard-live-node` if missing. The Chromium and system libraries must be installed once on a clean machine (see "Re-run the checks").
- `scripts/build_provenance.py` - rebuilds `data/provenance.json` from headless Chromium renders of all 11 views: writes file sha256 and fetched dates, lets the runtime stamp every figure, then writes the content-derived figure records and fails if any figure is missing a valid stamp.
- `scripts/check_provenance.py` - renders all 11 views in headless Chromium and verifies every figure found by the existing rendered-text extraction has a stamp; every stamp names one of the five data files with matching sha256 and an existing field path; ids are content-derived; fetched dates stay separate from `built_at`; and `data/provenance.json` has the matching record. Exits 1 with a named failure class (missing stamp, wrong hash, missing field, and related provenance errors).
- `scripts/make_offline_bundle.py` - builds `dist/lizard-demo-offline.html`, a single file with `styles.css`, `app.js` and all six `data/*.json` files inlined. Works from `file://` with no network. `dist/` is gitignored; run this command on meeting day or use the copy built by `refresh_for_demo.py`.
- `scripts/refresh_for_demo.py` - meeting-day one command: fetch physical checks, rebuild derived `data/site.json` as_of, rebuild `data/provenance.json`, build the offline bundle, run every check including `check_provenance.py` and the offline `file://` audit, compare doc figures; exits 1 on stale figures without rewriting the doc; `--update-doc` rewrites only the changed figures and re-runs the checks. It writes local files only: it does not commit or push, so the live site shows the last published commit until you publish, and `dist/lizard-demo-offline.html` is the fresh copy.
- `docs/JON_DEMO.md` - five-minute walkthrough for Max before a demo for Jon: what to open first, the five decision views, the Monday pack, Physical Reality, the three spoken limits, the offline fallback section and the meeting-day steps.
- `CORRECTIONS.md` - copy corrections record: corrected wording and primary sources for the audit items.

## Re-run the checks

On a clean machine, install Playwright's Chromium and its Linux system libraries once. The headless figure check uses the Playwright and acorn packages installed into `~/.cache/lizard-live-node`:

```bash
npm install --prefix ~/.cache/lizard-live-node --no-audit --no-fund playwright acorn
~/.cache/lizard-live-node/node_modules/.bin/playwright install --with-deps chromium
```

`--with-deps` needs root for the system libraries (`sudo` the second command if needed). To use a different Chromium, set `LIZARD_CHROMIUM` to its path; to use another module folder, set `NODE_PATH`. Without Chromium and its system libraries, `check_live_figures.py` fails with "Chromium libraries missing".

```bash
python3 scripts/refresh_for_demo.py   # meeting day: fetch, rebuild, every check, compare doc figures
python3 scripts/validate_data.py      # offline data + privacy checks
python3 scripts/check_site.py         # static + served smoke test
python3 scripts/check_doc_numbers.py  # figures in docs/JON_DEMO.md match data/*.json
python3 scripts/check_live_figures.py # rendered site figures match data/*.json (headless Chromium)
python3 scripts/build_provenance.py    # rebuild data/provenance.json from rendered figures
python3 scripts/check_provenance.py    # every figure stamped, hashes and fields match committed data
python3 scripts/make_offline_bundle.py # build dist/lizard-demo-offline.html (single file, no network)
python3 scripts/check_live_figures.py --offline dist/lizard-demo-offline.html  # audit the offline copy over file://
python3 scripts/check_capped_rule.py  # capped-count fixture and STAC full-page guard
python3 scripts/check_ui_states.py    # Playwright state pass across all 11 views
python3 scripts/check_links.py        # online link check (needs internet)
python3 scripts/fetch_physical_checks.py   # refresh the free Sentinel-2 availability check
NODE_PATH=/path/to/node_modules node scripts/smoke_dom.js http://127.0.0.1:3000/
```

GitHub Actions is not used (blocked by a billing issue on this account). All checks are run locally.

## Notes on the pilot

- This is a starter set, not a 500-name universe. It is a hand-audited sample of 14 names and 15 assets.
- No prices, valuation, entry ladders or bear/base return scenarios are computed; the portfolio manager owns those assumptions.
- Fields that a live product would carry but this demo does not have are labelled "not checked" or "not enough data".
