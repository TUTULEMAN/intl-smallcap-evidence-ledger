# Copy corrections record

Claims checked against primary sources. Last checked: 2026-12-25.

Scope: this record covers the public site (`index.html`, `app.js`, `data/*.json`)
and the repo docs. The corrected wording and sources are recorded here so any
future copy uses them.

## Corrected statements

| # | Item | Corrected wording | Source(s) |
|---|---|---|---|
| 1 | SEC alternative-data example | The example is Exhibit 19.1, the Americas Insider Trading policy of the Invesco DB Precious Metals Fund 10-K filed 2025-02-26. It is an Invesco Americas insider trading policy that contains an alternative-data example (satellite and drone imagery of crop fields and parking lots). | SEC EDGAR: https://www.sec.gov/Archives/edgar/data/1383057/000095017025027250/dbp-ex19_1.htm |
| 2 | SkySat tasking prices | Flexible tasking $12 per km2; assured tasking $40 per km2; minimum tasking area 25 km2 (area orders below 25 km2 are charged a 25 km2 minimum if fulfilled). | Planet tasking pricing: https://www.planet.com/pricing/satellite-tasking ; Planet support, minimum tasking area: https://support.planet.com/hc/en-us/articles/38625565163037-Choosing-what-to-buy ; SkySat AOI requirements: https://support.planet.com/hc/en-us/articles/37128019625629-Requirements-for-SkySat-tasking-AOIs |
| 3 | Demand scores and book share | The 7/10 and 8/10 demand scores and the 40% to 60% book-share figure are the author's estimates, not measured facts. They are not used on the site. | Author's estimate (spec, 24 Dec 2026); no measurement source. |
| 4 | Satellite cost range | The $75,000 to $500,000 a year range is dropped. It rested on secondary blogs only, with no verified primary source. It is not used on the site or in this repo. | Dropped. |

## Data that stays missing on purpose


- Free float: not checked for most names; where shown it is a labelled third-party snapshot or derived from stated figures.
- Market cap: not verified for Ponsse and Danieli; shown as "not verified".
- Prices, portfolio weights, valuation, entry price ladders, reporting calendar: not checked, not estimated.
- Physical Reality: archive availability check only, counted within about 650 m of a recorded point. The point is not the plant polygon for every asset. Point provenance is named on each card: OpenStreetMap Nominatim where a geocode is recorded, or the recorded source for Nippon Soda Takaoka (official domestic sites map link), Toho Onahama (official plant page map point), Young Poong Seokpo (public map place data), Salzgitter Flachstahl (Global Energy Monitor wiki) and Ponsse Vierema (GLEIF geocode); each card shows the matched place name where OpenStreetMap Nominatim was used. The Onahama point uses the map on the official Toho Zinc plant page (36.9484 N, 140.8738 E); the earlier town geocode matched the Onahama expressway interchange and was replaced. No change detection was run and no physical change is claimed.
