# Contributing to Smallcap Codex

Smallcap Codex is an open-source evidence ledger for international small-cap
stocks. Contributions are welcome: new companies, new evidence rows, better
checks, corrected figures, and fixed source links.

This is a research tool, not investment advice. Nothing here is a recommendation
to buy, sell, or hold any security.

## Ground rules for data

- **Free data only.** Do not add paid feeds or data you do not have the right to
  redistribute. Link out instead of copying source documents.
- **Primary, dated sources only.** Every figure, evidence row, company and asset
  cites a free, primary source (a company filing, exchange notice or regulatory
  release) that anyone can open, with the document date and an as-of date.
  Blogs, aggregators, data resellers and paywalled pages do not count as proof.
- **Missing stays missing.** If a figure is not checked, write "not checked" or
  "not enough data". Never estimate silently. Derived figures state their inputs.
- **No personal data.** No email addresses, phone numbers, or private contact
  details in published files. The checks scan for these. The owner line stays
  "Max Le · Chicago, Illinois, USA".
- **Existing values stay untouched** unless a primary source proves the change.
  Do not weaken a check to make CI green.
- **Physical Reality stays honest.** Scene availability is not change detection.
  Do not claim a plant is busy, idle, expanding, or damaged without a measured,
  reproducible method and a human review of the result.

## How to add a company

1. **Company** (`data/companies.json`, `companies` array). Add an object with:
   - `id` (unique kebab-case), `name`, `ticker`, `exchange`, `country`,
     `region`, `sector`, `lifecycle` and `lifecycle_state` (`in-universe` for a
     listed company, `exited` for one that left the universe);
   - `thesis`, `kill_criteria`, `assets` (asset ids registered in
     `data/assets.geo.json`), `market_cap` and `free_float`. Every figure carries
     a source or is marked "not checked"; a market cap or free float value needs
     its inputs and a free, primary, dated source.
2. **Evidence** (`data/evidence.json`, `rows` array). Add at least one row with:
   - `id`, `company_id` (must match the company `id`), `event_type`, `category`,
     `decisions` (`Enter`, `Hold`, `Add`, `Trim` or `Exit`), `date` (YYYY-MM-DD),
     `title_original`, `summary_en`, `magnitude_text`, `magnitude_basis`,
     `confidence` (`High`, `Medium` or `Low`), `confidence_note`, `thesis_effect`
     (`confirms`, `breaks`, `watch` or `neutral`), `source_url` and `source_type`.
   - `source_url` must be `https://` and point to the free, primary, dated source
     that proves the row. Extra links go in `extra_sources` with a `label` and an
     `https://` `url` (and a `date` when the source has one). Any source count
     written in the prose must match the number of links.
3. **Assets** (`data/assets.geo.json`, `assets` array). Register each physical
   asset with `id`, `company_id`, `name`, `location`, `asset_type`, `source` and
   `source_note` (the source that names the location). When an asset gets a
   recorded coordinate or `geocode_query`, also record `coord_source_url` and
   `coord_read_date` (YYYY-MM-DD); coordinates added or changed after commit
   `18109e3` fail the physical-layer check without them, and every point must
   sit inside its country bounding box. Use a point only for an exact site
   address, parcel or regulator point; if only a town is known, keep the asset
   `not_geocoded` with reason `locality_only`.
4. **Physical checks** (`data/physical_checks.json`). Every registered asset
   needs an entry: either a checked record with `point_source`, STAC fields and
   the 12-calendar-month monthly series, or `status: "not_geocoded"` with a
   named `reason_code` and a `note`. Do not assert plant states without an
   observation record.
5. **Rebuild derived data** with `python3 scripts/refresh.py` (or run
   `python3 scripts/build_provenance.py`, `python3 scripts/build_freshness.py --today <site as_of>`
   and `python3 scripts/build_exports.py` after data edits) so the figures in
   `data/provenance.json`, `data/freshness.json`, the 46 company exports, `data/index.json`,
   the footer build commit and the static fixtures match. If `docs/WALKTHROUGH.md`
   figures moved, use `python3 scripts/refresh.py --update-doc`.

### The free/primary/dated source rule

A citation counts only when it is all three:

- **Free**: no paywall or login; anyone can open the document.
- **Primary**: the company's own filing, exchange notice or regulator release
  (or the official document it links to), not a blog, aggregator or reseller.
- **Dated**: the page shows the publication or event date, and the row records
  it as `date` (YYYY-MM-DD). An undated page does not prove a dated figure.

### The check that catches a missing source

`python3 scripts/validate_data.py` fails on a missing or bad source. For example:

- an evidence row with no `source_url` fails with `row <id> missing source_url`;
  a non-https link fails with `row <id> source is not https`;
- an extra source with no label or `https://` URL fails with
  `row <id> extra source missing label or https url`;
- an asset with no `source` or `source_note` fails with
  `asset <id> missing source` (or `missing source_note`);
- a company missing a required field fails with `company <id> missing <field>`.

`python3 scripts/check_links.py --slow` then fetches every cited URL and reports
dead links, document date/title mismatches, and allowlisted bot blocks.

## The two commands to run before a pull request

```bash
python3 scripts/run_fast_gates.py        # all blocking gates; CI runs this exact command
python3 scripts/check_links.py --slow    # fetch every cited link; slow, non-gating network lane
```

The first is the single fast-gate runner used locally and by GitHub Actions. It
runs `validate_data.py`, `check_doc_numbers.py`, `check_universe.py`,
`check_ipo_pipeline.py`, `check_physical_layer.py`, `check_product_surface.py`,
`check_freshness.py`, `check_site.py`, `check_provenance.py --static`, every
`check_slice*_values.py`, and `check_links.py --blocking`. Every gate blocks;
the summary prints each exit code and repeats the failing gate's own line. Run
it until it exits 0. CI also runs `python3 scripts/check_refresh_gate_coverage.py`:
it declares the required fast gates and their exact arguments independently in
`REQUIRED_FAST_GATES`, compares them with `run_fast_gates.gate_commands()` in
both directions (failing on any missing, extra, renamed or re-argumented gate),
and fails when a required gate or `check_physical_ui.py` is not reachable from
`refresh.py`'s command list.

The second is the slow link lane. It is left out of CI because it fetches the
network; run it before a pull request and mention any unexpected dead link,
document mismatch or network drift in the pull request. Tolerated failures and
the allowlisted bot blocks are documented in `data/link_allowlist.json`.

## Reporting a wrong figure or a bad source link

Open an issue with one of the two forms:

- **Wrong figure**: page and tab, the figure as shown, the correct figure, the
  primary source link that proves it, and the date.
- **Wrong or dead source link**: page and tab, the source link as shown, what is
  wrong, what you saw, the date checked, and an optional replacement primary
  source link.

The footer prints the short build commit; include it with a wrong-figure report
so the build that printed the figure can be traced.

## Pull requests

- **Build-commit check on pull requests.** `check_build_commit.py` compares the
  footer commit with `git log -1 -- <served input files>`. On a pull request,
  GitHub checks out a synthetic merge commit rather than the branch head, and a
  branch that restores an input to main's content resolves to main's commit for
  that path (the branch has no diff against main there). No special-casing is
  used; this is how the commit lookup behaves on the PR merge ref.
- Keep each pull request to one change: one company, one data refresh, or one
  code fix.
- Describe the free, primary, dated source for every new figure in the pull
  request body.
- Do not edit existing values without a source, and do not weaken a check to
  make CI green.
- Code is vanilla HTML, CSS, and JavaScript with no build step and no external
  scripts. Keep it that way unless there is a strong reason not to.
- By contributing, you agree your contribution is licensed under the MIT License
  in [LICENSE](LICENSE).
