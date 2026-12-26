# Contributing to Smallcap Codex

Smallcap Codex is an open-source evidence ledger for international small-cap
stocks. Contributions are welcome from anyone interested in the space: new
companies, new evidence rows, better checks, translations of filing summaries,
and UI improvements.

This is a research tool, not investment advice. Nothing here is a recommendation
to buy, sell, or hold any security.

## Ground rules for data

- **Primary sources only.** Every evidence row links to a company filing, exchange
  notice, or regulatory release, with the document date and an as-of date.
- **Free data only.** Do not add paid feeds or data you do not have the right to
  redistribute. Link out instead of copying source documents.
- **Missing stays missing.** If a figure is not checked, write "not checked" or
  "not enough data". Never estimate silently. Derived figures state their inputs.
- **No personal data.** No email addresses, phone numbers, or private contact
  details in published files. The checks scan for these.
- **Physical Reality stays honest.** Scene availability is not change detection.
  Do not claim a plant is busy, idle, expanding, or damaged without a measured,
  reproducible method and a human review of the result.

## Adding a company or evidence row

1. Add the company to `data/companies.json` with thesis, kill criteria, market cap
   and free float each carrying a source or marked "not checked".
2. Add evidence rows to `data/evidence.json` with company, country, event, date,
   magnitude, primary source link, confidence, and the decision it touches
   (Enter, Hold, Add, Trim, or Exit).
3. Register physical assets in `data/assets.geo.json` with an address or
   coordinates source named per asset.
4. Run the blocking checks below. The blocking check set must be green for a
   merge. Fix every blocking failure before opening a pull request.
5. If a figure in `docs/WALKTHROUGH.md` moved, run
   `python3 scripts/refresh.py --update-doc` and include the updated doc.

## Checks

```bash
python3 scripts/validate_data.py      # offline data and privacy checks
python3 scripts/check_site.py         # static and served smoke test
python3 scripts/check_doc_numbers.py  # walkthrough figures match data/*.json
python3 scripts/check_links.py --blocking  # blocking: self-test and allowlist validation only
python3 scripts/check_links.py --slow      # slow network lane, non-gating: fetch, retry and drift evidence
```

The `check_links.py --slow` network lane is a slow lane and does not gate a
merge. It reports each URL, retries each failing URL once with fetch time, HTTP
code and retry code, and records a batch timeout that answers on retry as
network drift, not a data failure.

The headless-Chromium checks (`check_live_figures.py`, `check_provenance.py`,
`check_ui_states.py`) need Playwright and Chromium installed once; see the
"Re-run the checks" section of the README.

## Pull requests

- Keep each pull request to one change: one company, one data refresh, or one
  code fix.
- Describe the primary source for every new figure in the pull request body.
- Code is vanilla HTML, CSS, and JavaScript with no build step and no external
  scripts. Keep it that way unless there is a strong reason not to.
- By contributing, you agree your contribution is licensed under the MIT License
  in [LICENSE](LICENSE).
