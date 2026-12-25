# Copy corrections record

Audit of the research spec against primary sources. Last checked: 2026-12-25.

Scope: this record covers the public demo site (`index.html`, `app.js`, `data/*.json`) and the repo docs.
Check run on 2026-12-24: none of the superseded spec lines described in items 1 to 10 appeared in the
published files. What is checked automatically is narrower: `scripts/validate_data.py` scans only
`README.md`, `CORRECTIONS.md`, `index.html` and `app.js` for six superseded phrases only (items 1 and 4,
plus the data-provider acronym typo). The six phrases are listed in `FORBIDDEN` at the top of that script.
It does not scan `data/*.json` and does not cover all ten items.
The corrected wording and sources are recorded here so any future copy uses them.

## Corrected statements

| # | Item | Corrected wording | Source(s) |
|---|---|---|---|
| 1 | Mandate and short book | Lizard Investors runs an international small cap long/short strategy alongside its other strategies. The sentence "derivatives will not be used for the purposes of leverage and the Fund's net exposure will never be short" applies to the Pengana Global Small Companies Fund only. No claim is made here about Lizard's short book, about a trading mandate, or about offsetting long and short exposure. | Zenith Product Assessment, Pengana Global Small Companies Fund, 27 Nov 2025 (notes the international small cap long/short strategy): https://pengana.com/wp-content/uploads/Final-Product-Assessment-Pengana-Global-Small-Companies-Fund.pdf ; Pengana PDS, Derivatives section: https://data.pengana.com/wp-content/uploads/forms/pds/PDS_Global-Small-Companies-Fund.pdf |
| 2 | Emerging markets strategy | The emerging markets strategy has a record since September 2012. Lizard acquired the strategy from Glovista Investments on 1 June 2024. | Lizard Investors, Disclosures: https://www.lizardinvestors.com/disclosures |
| 3 | Turnover | "40% to 50% a year over a market cycle." The fund facts state 40% a year; the Zenith analysis states approximately 50% a year. | Fund facts: Zenith assessment, Fund facts block (27 Nov 2025), https://pengana.com/wp-content/uploads/Final-Product-Assessment-Pengana-Global-Small-Companies-Fund.pdf ; 50%: same Zenith document, Viewpoint: "expected to average approximately 50% p.a. over a market cycle". PDS: https://data.pengana.com/wp-content/uploads/forms/pds/PDS_Global-Small-Companies-Fund.pdf |
| 4 | Stock count | Monthly report series, number of stocks: Oct 2025 39, Nov 2025 37, Dec 2025 38, Jan 2026 38, Feb 2026 37, Mar 2026 35, Apr 2026 35, May 2026 34, Jun 2026 32, Jul 2026 31, Aug 2026 30, Sep 2026 29, Oct 2026 29. The 12 reports from November 2025 to October 2026 range from 29 to 38. | Monthly reports: https://report.pengana.com/pdf/monthly-DD-MM-YYYY-pengsc.pdf (each month read on 2026-12-24, e.g. Oct 2025 https://report.pengana.com/global-small-companies-fund/monthly-31-10-2025-pengsc , Jan 2026 https://report.pengana.com/pdf/monthly-31-01-2026-pengsc.pdf , Sep 2026 https://report.pengana.com/global-small-companies-fund/monthly-30-09-2026-pengsc , Oct 2026 https://report.pengana.com/pdf/monthly-31-10-2026-pengsc.pdf ) |
| 5 | Ownership | "Primarily employee-owned." Jon (Jonathan) Moog is the majority owner. | Form ADV Part 2A brochure, Lizard Investors LLC, 30 Mar 2026, Item 4: https://files.adviserinfo.sec.gov/IAPD/Content/Common/crd_iapd_Brochure.aspx?BRCHR_VRSN_ID=1032273 ; Lizard Investors, Firm: https://www.lizardinvestors.com/firm |
| 6 | Zenith and the PDS are separate sources | Cite each document for its own numbers. A Zenith figure (for example the approximately 50% turnover) is never attributed to the Pengana PDS. | Zenith assessment: https://pengana.com/wp-content/uploads/Final-Product-Assessment-Pengana-Global-Small-Companies-Fund.pdf ; Pengana PDS: https://data.pengana.com/wp-content/uploads/forms/pds/PDS_Global-Small-Companies-Fund.pdf |
| 7 | SEC alternative-data example | The example is Exhibit 19.1, the Americas Insider Trading policy of the Invesco DB Precious Metals Fund 10-K filed 2025-02-26. It is an Invesco Americas insider trading policy that contains an alternative-data example (satellite and drone imagery of crop fields and parking lots). | SEC EDGAR: https://www.sec.gov/Archives/edgar/data/1383057/000095017025027250/dbp-ex19_1.htm |
| 8 | SkySat tasking prices | Flexible tasking $12 per km2; assured tasking $40 per km2; minimum tasking area 25 km2 (area orders below 25 km2 are charged a 25 km2 minimum if fulfilled). | Planet tasking pricing: https://www.planet.com/pricing/satellite-tasking ; Planet support, minimum tasking area: https://support.planet.com/hc/en-us/articles/38625565163037-Choosing-what-to-buy ; SkySat AOI requirements: https://support.planet.com/hc/en-us/articles/37128019625629-Requirements-for-SkySat-tasking-AOIs |
| 9 | Demand scores and book share | The 7/10 and 8/10 demand scores and the 40% to 60% book-share figure are the author's estimates, not measured facts. They are not used on the site. | Author's estimate (spec, 24 Dec 2026); no measurement source. |
| 10 | Satellite cost range | The $75,000 to $500,000 a year range is dropped. It rested on secondary blogs only, with no verified primary source. It is not used on the site or in this repo. | Dropped. |

## Data that stays missing on purpose

- Free float: not checked for most names; where shown it is a labelled third-party snapshot or derived from stated figures.
- Market cap: not verified for Ponsse and Danieli; shown as "not verified".
- Prices, portfolio weights, valuation, entry price ladders, reporting calendar: not checked, not estimated.
- Physical Reality: archive availability check only, counted within about 650 m of a recorded point. The point is not the plant polygon for every asset. Point provenance is named on each card: OpenStreetMap Nominatim where a geocode is recorded, or the recorded source for Nippon Soda Takaoka (official domestic sites map link), Toho Onahama (official plant page map point), Young Poong Seokpo (public map place data), Salzgitter Flachstahl (Global Energy Monitor wiki) and Ponsse Vierema (GLEIF geocode); each card shows the matched place name where OpenStreetMap Nominatim was used. The Onahama point uses the map on the official Toho Zinc plant page (36.9484 N, 140.8738 E); the earlier town geocode matched the Onahama expressway interchange and was replaced. No change detection was run and no physical change is claimed.
