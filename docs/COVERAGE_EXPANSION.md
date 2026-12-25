# Coverage expansion: the missing international small-cap firms

Open-source research tool, not investment advice. As of 25 December 2026 the
ledger covers 14 companies: Japan 4 (Nittetsu Mining, Nippon Soda, Nihon
Yamamura Glass, Toho Zinc), Korea 3 (Young Poong, Taekwang Industrial,
Dongkuk Steel), Europe 7 (Salzgitter, Bekaert, Heidelberger Druckmaschinen,
Wacker Neuson, Ponsse, Bulten, Danieli). That is a starter universe, not
coverage. The full international small-cap pond is roughly 2,007 MSCI EAFE
Small Cap constituents plus 1,742 MSCI Emerging Markets Small Cap
constituents at 30 November 2026, before Canada, frontier markets and the
junior-market microcaps no global index holds. Covering all of them is a
multi-year, many-contributor job; this document is the map: which named firms
to add next, in which order, from which primary filing source, and which
upcoming IPOs, spin-offs and carve-outs will enter the universe in 2027.

Rules that apply to every name below: candidates are not covered companies.
Market cap, free float, liquidity, controlling holders and investability must
be re-verified in primary filings before a name enters `data/companies.json`.
Asset-heavy, orphan, low-coverage names with a named physical asset rank
first because the ledger can check them; that bias is deliberate and should
be corrected over time with consumer, healthcare and services names. Rumored
deals are labelled rumored and are not facts.

## Developed markets ex-US: 55 missing firms

As of 25 December 2026 the ledger covers 14 companies (Japan 4, Korea 3, Europe 7). The geographic holes are the United Kingdom, France, the Nordics beyond Finland and Sweden, the Netherlands, Switzerland, Spain, Ireland, Australia, New Zealand, Canada, Israel, Singapore and Hong Kong. The 55 firms below are expansion candidates, not covered companies: identity, ticker, exchange and broad business fit were checked in December 2026 research, but market cap, free float, liquidity, controlling holders, debt and filing evidence still need company-level checks before any name enters `data/companies.json`.

Classification rule: developed status depends on the provider. Korea is Developed under FTSE Russell and Emerging under MSCI; Taiwan is Emerging (MSCI) / Advanced Emerging (FTSE), so Taiwan names sit in the EM section as an adjacent watchlist. Greece became FTSE Developed on 21 September 2026 with MSCI Developed scheduled at the May 2027 review; Poland is FTSE Developed and MSCI Emerging. The ledger tags classification-sensitive countries instead of hiding the choice. [FTSE vs MSCI classification](https://vwrp.co.uk/ftse-vs-msci-country-classification/)

| Company | Ticker / exchange | Country | Sector | Why it fits | Primary filing source |
|---|---|---|---|---|---|
| Severfield | SFR / LSE Main | United Kingdom | Structural steel | Fabrication plants, backlog, construction exposure | FCA NSM, LSE RNS, Companies House |
| Ibstock | IBST / LSE Main | United Kingdom | Building materials | Clay brick plants, quarries, housing volumes | FCA NSM, LSE RNS, Companies House |
| Forterra | FORT / LSE Main | United Kingdom | Building materials | Bricks, blocks, precast capacity and dispatch | FCA NSM, LSE RNS, Companies House |
| James Halstead | JHD / AIM | United Kingdom | Flooring manufacturing | Factories, warehouses, export footprint | LSE RNS, Companies House |
| Vicat | VCT / Euronext Paris | France | Cement, aggregates | Plants, quarries, ready-mix; family control, upper-small-cap flag | AMF, ESEF annual report |
| Manitou BF | MTU / Euronext Paris | France | Materials-handling equipment | Telehandler factories, dealers, order intake | AMF, ESEF annual report |
| Samse | SAMS / Euronext Paris | France | Building-materials distribution | Branches, yards, trucks, local construction demand | AMF, ESEF annual report |
| Deutz | DEZ / Xetra | Germany | Engines, powertrains | Engine plants, test facilities, service network | Bundesanzeiger, BaFin, Deutsche Boerse |
| Suedzucker | SZU / Xetra | Germany | Sugar, agriculture processing | Sugar factories, beet supply, starch, CropEnergies | Bundesanzeiger, BaFin |
| Vossloh | VOS / Xetra | Germany | Rail infrastructure | Fastening, switches, sleepers, track investment | Bundesanzeiger, BaFin |
| BE Group | BEGR / Nasdaq Stockholm | Sweden | Steel distribution | Service centers, inventory, processing lines | Nasdaq Nordic, Swedish OAM, ESEF |
| Lindab International | LIAB / Nasdaq Stockholm | Sweden | Ventilation, building systems | Duct/profile plants, branch network | Nasdaq Nordic, Swedish OAM, ESEF |
| Austevoll Seafood | AUSS / Euronext Oslo | Norway | Fishing, seafood processing | Vessels, quotas, fishmeal/oil plants, landings | Euronext Oslo NewsWeb, Finanstilsynet OAM |
| Klaveness Combination Carriers | KCC / Euronext Oslo | Norway | Shipping | Combination carriers, fleet and utilization checks | Euronext Oslo NewsWeb, OAM |
| Sligro Food Group | SLIGR / Euronext Amsterdam | Netherlands | Foodservice wholesale | Cash-and-carry sites, distribution centers, trucks | AFM, ESEF annual report |
| ForFarmers | FFARM / Euronext Amsterdam | Netherlands | Livestock feed | Feed mills, farm customers, raw-material intake | AFM, ESEF annual report |
| Recticel | RECT / Euronext Brussels | Belgium | Insulation materials | Board/panel plants, construction and energy link | FSMA, ESEF annual report |
| Vetropack Holding | VETN / SIX | Switzerland | Glass containers | Furnaces, bottle output, cullet, energy intensity | SIX disclosures, annual/half-year reports |
| Implenia | IMPN / SIX | Switzerland | Construction | Tunnelling, civil sites, equipment, backlog | SIX disclosures |
| Zehnder Group | ZEHN / SIX | Switzerland | Heating, ventilation | Radiator/ventilation plants, renovation demand | SIX disclosures |
| Tubacex | TUB / BME Madrid | Spain | Stainless-steel tubes | Seamless tube mills, energy backlog | CNMV, BME |
| Vidrala | VID / BME Madrid | Spain | Glass containers | Furnaces, beverage-container volumes; upper-small-cap flag | CNMV, BME |
| Cementos Molins | CMO / BME Madrid | Spain | Cement, construction materials | Plants, quarries, aggregates, concrete; size flag | CNMV, BME |
| Sabaf | SAB / Euronext STAR Milan | Italy | Appliance components | Gas-cooking component plants, customer concentration | CONSOB, eMarket Storage, ESEF |
| Zignago Vetro | ZV / Euronext Milan | Italy | Glass containers | Furnaces, container output, customer mix | CONSOB, eMarket Storage, ESEF |
| Cembre | CMB / Euronext STAR Milan | Italy | Electrical connectors, tools | Connector/tool manufacturing, exports, working capital | CONSOB, eMarket Storage, ESEF |
| Origin Enterprises | OIZ / Euronext Growth Dublin (AIM: OGN) | Ireland | Agri-inputs, agronomy | Branches, fertilizer/seed volumes, land use | Central Bank of Ireland OAM, AIM RNS |
| Mincon Group | MIO / Euronext Growth Dublin (AIM: MCON) | Ireland | Rock-drilling tools | Plants, service centers, mining/construction demand | Central Bank of Ireland OAM, AIM RNS |
| Daido Steel | 5471 / TSE | Japan | Specialty steel | Mills, product mix, energy costs | EDINET, JPX TDnet |
| Yamato Kogyo | 5444 / TSE Prime | Japan | Steel sections, rail track | Sections and rail components; size flag | EDINET, JPX TDnet |
| Tokuyama | 4043 / TSE | Japan | Chemicals, cement | Chemical/cement/electronic-material plants | EDINET, JPX TDnet |
| Meiji Shipping Group | 9115 / TSE | Japan | Shipping | Fleet, charters, vessel sales, freight | EDINET, JPX TDnet |
| Hokuto | 1379 / TSE | Japan | Mushroom production | Facilities, substrate, retail channels | EDINET, JPX TDnet |
| Poongsan | 103140 / KOSPI | Korea | Copper products | Copper/alloy mills, metal prices, defense demand | DART/OpenDART, KRX KIND |
| KG Dongbu Steel | 016380 / KOSPI | Korea | Coated steel | Cold-rolled/coated lines, restructuring history | DART/OpenDART, KRX KIND |
| Pan Ocean | 028670 / KOSPI | Korea | Dry-bulk shipping | Fleet, charter coverage, grain operations | DART/OpenDART, KRX KIND |
| Brickworks | BKW / ASX | Australia | Building products, investments | Brick plants, property, cross-holdings | ASX announcements |
| Elders | ELD / ASX | Australia | Rural services | Branches, livestock, wool, crop inputs | ASX announcements |
| Sims | SGM / ASX | Australia | Metal recycling | Shredding yards, scrap intake, exports; size flag | ASX announcements |
| Steel & Tube Holdings | STU / NZX | New Zealand | Steel distribution | Processing, galvanizing, inventory | NZX announcements |
| Napier Port Holdings | NPH / NZX | New Zealand | Port operations | Berths, cranes, log/container volumes | NZX announcements |
| Scales Corporation | SCL / NZX | New Zealand | Horticulture, logistics | Orchards, packhouses, cold storage, exports | NZX announcements |
| Algoma Steel Group | ASTL / TSX, Nasdaq | Canada | Steel | Integrated mill, plate/HR output, capex, trade | SEDAR+, SEDI |
| Russel Metals | RUS / TSX | Canada | Metals distribution | Service centers, processing, inventory; size flag | SEDAR+, SEDI |
| Algoma Central | ALC / TSX | Canada | Shipping | Great Lakes/coastal fleet, cargo, vessel capex | SEDAR+, SEDI |
| ADF Group | DRX / TSX | Canada | Structural steel fabrication | Fabrication plants, backlog | SEDAR+, SEDI |
| Mehadrin | MEDN / TASE | Israel | Agriculture, packing | Orchards, packing houses, cold storage, water | ISA MAGNA, TASE MAYA |
| Rami Levy Chain Stores | RMLI / TASE | Israel | Supermarket retail | Stores, logistics, private label; size flag | ISA MAGNA, TASE MAYA |
| Plasson Industries | PLSN / TASE | Israel | Plastic fittings, livestock systems | Fittings, poultry/livestock equipment, exports | ISA MAGNA, TASE MAYA |
| Delfi | P34 / SGX | Singapore | Chocolate manufacturing | Factories, brands, distribution, cocoa costs | SGXNet |
| Marco Polo Marine | 5LY / SGX | Singapore | Offshore marine, shipyard | Vessels, shipyard, charter and repair work | SGXNet |
| Samudera Shipping Line | S56 / SGX | Singapore | Container feeder shipping | Feeder fleet, port calls, volumes | SGXNet |
| Pacific Basin Shipping | 2343 / HKEX | Hong Kong | Dry-bulk shipping | Handysize fleet, vessel days, charter coverage; size flag | HKEXnews |
| Vitasoy International | 345 / HKEX | Hong Kong | Plant-based beverages | Plants, distribution, mainland exposure | HKEXnews |
| Yue Yuen Industrial | 551 / HKEX | Hong Kong | Footwear manufacturing | Factories, orders, labor, customer concentration | HKEXnews |

Ticker traps verified: Recticel is RECT not REC, Vetropack is VETN not VET, Mincon is MIO in Dublin and MCON on AIM, Origin Enterprises is OIZ in Dublin and OGN on AIM.

Excluded traps: Irish Continental Group delisted 23 November 2026 after take-private; Kloeckner & Co delisted from Frankfurt 12 August 2026 after the Worthington Steel takeover; NS United Kaiun (9110) was designated a Security Under Supervision by TSE from 31 July 2026 on a takeover/delisting path. Do not add any of the three.

### Universe methodology: what covering all of them takes

Layer 1, global discovery sets (counts overlap, never add them together; licensed constituent files may not be republishable, so publish methodology and independently gathered identifiers, and use ETF holdings only as a cross-check):

| Discovery set | Count | Note |
|---|---:|---|
| MSCI EAFE Small Cap | 2,007 at 30 Nov 2026 | Developed ex-US and ex-Canada, about 14% of free-float cap per country. Canada and Korea need other sources under an MSCI rule. [MSCI](https://www.msci.com/documents/10199/255599/msci-eafe-small-cap-index.pdf) |
| FTSE Developed Small Cap ex US Liquid | 2,316 at 30 Sep 2026 | Roughly bottom 10% of eligible universe, USD 150m minimum free-float cap; FTSE counts Canada and Korea as Developed. |
| S&P Developed Ex-U.S. SmallCap | not used | Lowest 15% of float-adjusted cap per developed country. |
| S&P Developed Ex-U.S. Under USD 2 Billion | 3,310 at 30 Nov 2024 | USD 100m to USD 2bn total cap; broader and more microcap-heavy than a small-cap definition. |

Layer 2, local indices and junior markets, where the orphans actually live: FTSE SmallCap and AIM in the UK (AIM had 605 companies at end-June 2026); Euronext Growth and Access (more than 500 small/mid caps on Growth in December 2025); SDAX and Scale in Germany; Nasdaq First North, Spotlight, NGM and Euronext Growth Oslo in the Nordics (Nasdaq Nordic/Baltic: 682 main-market and 421 First North companies in Q3 2026 statistics); SIX tail in Switzerland; BME Growth/Scaleup in Spain; FTSE Italia Small Cap, STAR and Growth Milan in Italy; TSE Standard (1,556) plus TSE Growth (596) in Japan at 25 December 2026, the largest orphan reservoir in scope; KOSPI tail, KOSDAQ (about 1,752 companies) and KONEX in Korea; S&P/ASX Small Ordinaries (about 200) inside roughly 2,000 ASX listings, plus the NZX tail; S&P/TSX SmallCap and TSX Venture in Canada; TASE, SGX Mainboard tail and Catalist, HKEX Main Board tail (2,461) and GEM (303) at 27 November 2026, with strict domicile/operations filters for mainland issuers.

Layer 3, exchange master files and filters: union all three layers; deduplicate by LEI, then ISIN, then legal name plus domicile; keep the primary listing canonical; exclude funds, ETFs, investment trusts, SPACs, shells, preferred-only lines, depositary receipts where the primary line is elsewhere, and issuers under takeover, suspension or delisting notice; tag rather than silently exclude banks, insurers, REITs, royalty and holding companies; apply dated screens (starting band USD 50m to USD 3bn market cap, at least 15-20% free float, a market-specific traded-value floor, at least two years of filings; below the liquidity floor is a microcap watchlist, not claimed coverage); score physical reality (named plants, mines, quarries, vessels, ports, stores, orchards, warehouses, fleets, concessions, production volumes, capacity, segment capex/assets); require primary-source evidence before promotion (annual and interim reports, share count, controlling holder, free float, segment assets, capex, debt, payout policy, related-party exposure, kill criteria); refresh index membership at each provider review, exchange files monthly, takeover status before every addition; report coverage honestly as covered operating companies over the filtered operating-company universe, by country and sector. Raw issuer counts are not a denominator.

Primary filing map, developed: UK FCA NSM + LSE RNS + Companies House (AIM needs heavier Companies House work); France/Belgium/Netherlands/Ireland home-state OAM + ESEF + Euronext news via AMF/FSMA/AFM/Central Bank of Ireland; Germany Bundesanzeiger + Unternehmensregister + BaFin + Deutsche Boerse + ESEF; Nordics Nasdaq Nordic announcements + national OAM (Norway: Euronext Oslo NewsWeb + Finanstilsynet OAM); Switzerland SIX disclosures (outside EU ESEF); Spain CNMV + BME; Italy CONSOB + Euronext Milan + eMarket Storage + ESEF; Japan EDINET (annual securities reports, large holders, tenders) + JPX TDnet (timely disclosure, guidance, buybacks); Korea DART/OpenDART + KRX KIND; Australia ASX announcements incl. Appendix 4E/4D and substantial-holder notices; New Zealand NZX + Companies Office; Canada SEDAR+ + SEDI; Israel ISA MAGNA + TASE MAYA; Singapore SGXNet (Catalist also sponsor announcements); Hong Kong HKEXnews (GEM needs stricter filters).

---

## Emerging, frontier and the 2027 listing pipeline

*As of 25 December 2026. Screening list for research prioritisation, not investment advice. Ticker/exchange existence was checked against the web sources cited; market capitalisation, free float, liquidity, analyst coverage, foreign-ownership limits and investability were **not** re-verified name-by-name and must be checked in primary filings before adding any name to `companies.json`. Several names are borderline small/mid-cap by index-provider definitions. Current ledger coverage is 14 names: Japan 4, Korea 3, Europe 7, with no EM/frontier names.*

## Universe context: how big is the pond?

| Index | Constituents | Coverage / methodology note | Source |
|---|---:|---|---|
| MSCI Emerging Markets Small Cap | 1,742 at 30 Nov 2026 | Small-cap representation across 24 EM countries; about 14% of free-float-adjusted market cap in each country. Largest constituent about USD 7.3bn float-adjusted, so “small cap” here reaches well into mid-cap territory. | [MSCI factsheet](https://www.msci.com/documents/10199/255599/msci-emerging-markets-small-cap-index.pdf) |
| FTSE Emerging Small Cap | 2,544 at 30 Nov 2026 | Small-cap slice of FTSE Emerging All Cap (4,839 constituents). FTSE small-cap net market cap USD 891.6bn, median constituent USD 168m, largest USD 4,145m, smallest USD 16m. Semi-annual reviews in March and September; actual free float applied and liquidity screened. | [FTSE Russell factsheet](https://research.ftserussell.com/Analytics/Factsheets/Home/DownloadSingleIssue?issueName=GALLE&IsManual=false) |
| MSCI EM Small Cap Value | 1,059 at 30 Nov 2026 | Useful value-tilt cross-check for asset-heavy orphans; targets 14% coverage of MSCI EM free-float market cap. | [MSCI factsheet](https://www-cdn.msci.com/documents/10199/3d51381f-6224-4476-bf41-4bab8eaa777f) |

Implication for the ledger: a 50-name expansion is still only about 2-3% of the index-provider EM small-cap universe. Prioritise by (1) a named physical asset that can be checked (kiln, mine, smelter, mill, plant, port, quarry), (2) a primary filing source with English or machine-translatable disclosure, (3) state/family control or a thin float that explains orphan status, and (4) a governance or capital-allocation hinge. Cement, steel, mining and glass dominate below because they score highest on physical checkability; that is a deliberate bias to correct later with consumer, healthcare and industrial-services names.

## Task A: 50 candidate additions

Citation keys refer to the verification sources listed after the table. “Primary filing source” is where the ledger should pull financials and announcements, not the verification source.

### China A/H, India, Taiwan

| Company | Ticker | Exchange | Country | Sector | Why it fits | Primary filing source |
|---|---|---|---|---|---|---|
| BBMG Corporation | 2009 | HKEX | China | Cement, building materials, property | Beijing municipal SOE; kilns and quarries are satellite-checkable; H-share discount / orphan structure [C1] | HKEXnews; SSE for A shares |
| West China Cement | 2233 | HKEX | China | Cement | Western-China kiln network plus overseas plants; classic low-coverage cement orphan [C1] | HKEXnews |
| Maanshan Iron & Steel | 323 | HKEX | China | Steel | Baowu-system integrated steelworks; blast furnaces, coke and rolling lines are physical-reality assets [C1] | HKEXnews; SSE for A shares |
| Chongqing Iron & Steel | 1053 | HKEX | China | Steel | Single-site integrated mill story; restructuring and related-party history make it an evidence-ledger case [C1] | HKEXnews; SSE for A shares |
| Liuzhou Iron & Steel | 601003 | Shanghai SE | China | Steel | Pure A-share small-cap steelmaker; Guangxi mill, thin English coverage [C13] | SSE / CNINFO |
| MOIL | MOIL / 533286 | NSE / BSE | India | Manganese mining | State-controlled manganese miner; named underground mines, production volumes disclosed [C2] | NSE / BSE filings |
| KIOCL | KIOCL | NSE / BSE | India | Iron-ore pellets | Pellet plant and port logistics; feedstock dependence is a clean kill criterion [C2] | NSE / BSE filings |
| Gujarat Mineral Development Corp. | GMDCLTD | NSE / BSE | India | Lignite, bauxite, minerals | State miner with named lignite mines; land, rehabilitation and dispatch are checkable [C2] | NSE / BSE filings |
| Sandur Manganese & Iron Ores | SANDUMA | NSE / BSE | India | Manganese / iron ore, ferroalloys | Family-controlled miner-smelter; mine leases and furnace utilisation drive value [C2] | NSE / BSE filings |
| Shree Digvijay Cement | SHREDIGCEM / 502180 | NSE / BSE | India | Cement | Single-plant Gujarat cement orphan; capacity, fuel mix and dispatch are observable [C2] | NSE / BSE filings |
| Feng Hsin Steel | 2015 | TWSE | Taiwan | EAF steel, rebar | Scrap-based mini-mill; electricity use and rebar spreads are physical proxies [C3] | TWSE MOPS |
| Tung Ho Steel Enterprise | 2006 | TWSE | Taiwan | EAF steel, sections | Family-influenced EAF producer with overseas mill exposure; low English coverage [C3] | TWSE MOPS |

### ASEAN

| Company | Ticker | Exchange | Country | Sector | Why it fits | Primary filing source |
|---|---|---|---|---|---|---|
| Semen Baturaja | SMBR | IDX | Indonesia | Cement | State cement maker in South Sumatra; kiln lines and grinding units are checkable [C4] | IDX / OJK disclosure |
| PT Timah | TINS | IDX | Indonesia | Tin mining and smelting | State tin miner; dredges, smelters and export volumes are physical evidence [C4] | IDX / OJK disclosure |
| Krakatau Steel | KRAS | IDX | Indonesia | Steel | State integrated steelworks at Cilegon; restructuring, blast-furnace status and debt are the ledger story [C4] | IDX / OJK disclosure |
| VICEM Ha Tien Cement | HT1 | HOSE | Vietnam | Cement | State cement leader in the south; plants, terminals and clinker lines are mappable [C5] | HOSE / SSC disclosure |
| Pomina Steel | POM | UPCoM | Vietnam | Steel | Distressed steelmaker; restricted/alert trading status and negative equity reported in Dec 2026, so treat as special-situation only and verify tradability first [C5] | HNX UPCoM / SSC disclosure |
| Lam Thao Fertilizers & Chemicals | LAS | HNX | Vietnam | Fertilizers, chemicals | Vinachem-controlled superphosphate/NPK plant dating to 1962; single-site asset, thin liquidity [C5] | HNX / SSC disclosure |
| TPI Polene | TPIPL | SET | Thailand | Cement, petrochemicals | Family-controlled cement and resin complex; kilns, quarries and waste-fuel use are checkable [C6] | SET disclosure |
| Tata Steel (Thailand) | TSTH | SET | Thailand | Long steel | Tata subsidiary orphan; mini-mills and rebar/wire-rod volumes, parent-support question [C6] | SET disclosure |
| Cahya Mata Sarawak | 2852 (CMSB) | Bursa Malaysia Main | Malaysia | Cement, construction materials | Sarawak cement monopoly-type asset plus associates; state-linked, low coverage [C10] | Bursa Malaysia announcements |
| Ann Joo Resources | 6556 | Bursa Malaysia Main | Malaysia | Steel | Integrated long-steel producer; blast furnace / EAF utilisation is the physical hinge [C10] | Bursa Malaysia announcements |
| Philex Mining | PX | PSE | Philippines | Copper-gold mining | Padcal mine life, tailings and Silangan project are classic physical-reality items [C7] | PSE EDGE |
| Atlas Consolidated Mining | AT | PSE | Philippines | Copper mining | Carmen Copper / Toledo mine and concentrator; throughput and grade are disclosed operating evidence [C7] | PSE EDGE |

### Latin America

| Company | Ticker | Exchange | Country | Sector | Why it fits | Primary filing source |
|---|---|---|---|---|---|---|
| Ferbasa | FESA4 | B3 | Brazil | Ferroalloys, forestry | Bahia ferrochrome/ferrosilicon furnaces plus eucalyptus and charcoal chain; family control [C8] | CVM RAD / B3 |
| Kepler Weber | KEPL3 | B3 | Brazil | Grain storage equipment | Silo and dryer factories tied to harvest volumes; order backlog is checkable against crop data [C8] | CVM RAD / B3 |
| Tupy | TUPY3 | B3 | Brazil | Cast-iron components | Foundries in Brazil/Mexico/Portugal; pension-fund holders and capacity utilisation are the story [C8] | CVM RAD / B3 |
| Schulz | SHUL4 | B3 | Brazil | Compressors, auto castings | Joinville compressor and foundry complex; family control, export exposure [C8] | CVM RAD / B3 |
| Grupo Simec | SIMEC.B | BMV | Mexico | Special steels | Industrias CH subsidiary; mini-mills in Mexico/US/Canada/Brazil, very thin float and coverage [C9] | BMV / CNBV filings |
| Vitro | VITRO.A | BMV | Mexico | Glass | Historic glassmaker; note reports of a sought delisting, so verify listing status before inclusion [C9] | BMV / CNBV filings |
| CAP | CAP | Santiago SE | Chile | Iron ore, steel, cement | Huachipato steel, iron-ore mines and ports; state/family history and plant-closure risk are ledger material [C14] | CMF Chile |
| Molibdenos y Metales (Molymet) | MOLYMET | Santiago SE | Chile | Molybdenum processing | Roasting plants in Chile/Mexico/Germany/Belgium/China; tolling volumes are physical evidence [C14] | CMF Chile |
| Cementos Pacasmayo | CPACASC1 | Lima SE (also NYSE: CPAC) | Peru | Cement | Northern-Peru kilns and quarries; ADR gives an English filing bridge [C14] | SMV Peru; SEC Form 20-F |
| Cementos Argos | CEMARGOS | Bolsa de Valores de Colombia | Colombia | Cement, concrete | Colombian kilns plus US/Caribbean assets; Grupo Argos control and cross-holdings are the governance hinge [C14] | SFC Colombia / BVC |

### EMEA and frontier

| Company | Ticker | Exchange | Country | Sector | Why it fits | Primary filing source |
|---|---|---|---|---|---|---|
| PPC | PPC | JSE | South Africa | Cement | Southern-African kilns and quarries; energy, logistics and plant reliability are observable [C11] | JSE SENS |
| Sephaku Holdings | SEP | JSE | South Africa | Cement associate, ready-mix | Small listed stub over Dangote Cement South Africa associate plus Métier ready-mix; holding-company discount case [C11] | JSE SENS |
| Afrimat | AFT | JSE | South Africa | Aggregates, mining, cement | Quarries, iron-ore and anthracite assets; acquisition-led, asset-heavy, low coverage [C11] | JSE SENS |
| Kardemir Karabük | KRDMD | Borsa Istanbul | Turkey | Integrated steel | Karabük integrated works, coke and rail products; multi-class share structure is a governance case [C12] | KAP (Public Disclosure Platform) |
| Borusan Birleşik Boru | BRSAN | Borsa Istanbul | Turkey | Steel pipe | Pipe mills in Turkey/US/Romania; energy-pipe order book is checkable [C12] | KAP |
| Nuh Çimento | NUHCM | Borsa Istanbul | Turkey | Cement | Hereke kiln complex and port; family/foundation control, export volumes [C12] | KAP |
| Cognor Holding | COG | GPW Warsaw | Poland | Scrap, EAF steel | Scrap yards plus steel mills; restructuring and energy costs are the evidence trail [C15] | GPW ESPI / ESEF |
| Stalprodukt | STP | GPW Warsaw | Poland | Electrical steel, profiles | Bochnia electrical-steel plant; niche product, thin float [C15] | GPW ESPI / ESEF |
| ElvalHalcor | ELHA | Athens SE | Greece | Copper and aluminium rolling | Viohalco-group rolling mills; metal spreads, capex and related-party structure [C15] | ATHEX / HCMC |
| Alumil Aluminium Industry | ALMY | Athens SE | Greece | Aluminium extrusion | Extrusion plants in Greece and abroad; family control, construction-cycle exposure [C15] | ATHEX / HCMC |
| Najran Cement | 3002 | Saudi Exchange (Tadawul) | Saudi Arabia | Cement | Southern kiln lines and grinding unit; regional demand and export permits are checkable [C16] | Saudi Exchange / CMA |
| Tabuk Cement | 3090 | Saudi Exchange (Tadawul) | Saudi Arabia | Cement | Northwestern plant near Duba/NEOM logistics; small-cap cement orphan [C16] | Saudi Exchange / CMA |
| Gulf Cement | GCEM | ADX | UAE | Cement | Ras Al Khaimah plant at Khor Khuwair by limestone quarries and Saqr Port; tender-offer history to verify [C17] | ADX disclosure |
| National Cement Co. | NCC | DFM | UAE | Cement | Dubai cement asset under a live conditional cash offer in Dec 2026-Jan 2027; event-driven, verify float after offer [C17] | DFM disclosure |
| Sinai Cement | SCEM | EGX | Egypt | Cement | Sinai kiln complex; energy mix, export routes and state/military-linked demand are physical checks [C18] | EGX / FRA disclosure |
| Misr Cement (Qena) | MCQE | EGX | Egypt | Cement | Upper-Egypt kilns; regional pricing and fuel allocation drive earnings [C18] | EGX / FRA disclosure |
| Beta Glass | BETAGLAS | NGX | Nigeria | Glass containers | Furnaces in Agbara/Delta; gas supply, cullet and bottle volumes are observable [C19] | NGX filings |
| East African Portland Cement | PORT | Nairobi SE | Kenya | Cement | Athi River plant; state stakes, land value and plant reliability are the ledger story [C19] | NSE Kenya / CMA |
| Crown Paints Kenya | CRWN | Nairobi SE | Kenya | Paints, coatings | Paint factories in Kenya/Tanzania/Uganda/Rwanda; frontier consumer-industrial orphan [C19] | NSE Kenya / CMA |

Count check: 12 + 12 + 10 + 19 = 53 rows, of which Pomina, Vitro and National Cement are flagged event/status-risk, leaving 50 clean candidates.

### Excluded or deferred, with reasons

- China Shanshui Cement (691 HK): long suspension / governance history was not re-verified as cleanly tradable in this pass; do not add until HKEX status is confirmed.
- Hail Cement (3001 Saudi): acquired by Qassim Cement in 2024 per company-site summaries; not a standalone candidate.
- Lafarge Africa (Nigeria): sources conflict on a post-Huaxin name/ticker change (WAPCO vs HBMNG) and market value is no longer small-cap; verify on NGX before any use.
- Dangote Cement, BUA Cement, Cemex, Gerdau, China Steel, Hoa Phat, Semen Indonesia: asset-heavy but too large for a small-cap ledger; useful only as physical benchmarks.
- Korea/Japan/Europe additions: deliberately deferred; the gap is EM/frontier.

### Verification sources for Task A

- [C1] Hong Kong materials listings incl. 2009, 2233, 323, 1053: https://www.tradingview.com/markets/stocks-hong-kong/sectorandindustry-sector/non-energy-minerals/
- [C2] India mining/cement tickers incl. MOIL, KIOCL, GMDCLTD, SANDUMA, SHREDIGCEM: https://www.stockkar.in/stocks/sector/mining and https://nsearchives.nseindia.com/corporate/MOIL_29072026164132_Q1_Results_2026-27.pdf
- [C3] Taiwan materials incl. 2015, 2006: https://www.asiastock.com/rankings/taiwan/materials
- [C4] IDX listings incl. SMBR, TINS, KRAS: https://hakapro.id/en/stocks
- [C5] Vietnam HT1, POM, LAS: https://stockcity.vn/en/stocks/HT1 , https://stockbiz.vn/en/news/pom-company-affiliated-with-chairman-of-the-board-of-directors-do-duy-thai-transfers-12-million-pom-shares/43049853 , https://vwealth.vn/should-i-buy-las-lam-thao-fertilizers-stock-analysis/
- [C6] Thailand TPIPL, TSTH: https://stockanalysis.com/quote/bkk/TPIPL/ and https://StockAnalysis.com/quote/bkk/TSTH/
- [C7] Philippines PX, AT: https://documents.pse.com.ph/wp-content/uploads/sites/15/2023/01/CN_2023-0003.pdf (index list; re-verify current listing on PSE EDGE)
- [C8] Brazil FESA4, KEPL3, TUPY3, SHUL4: https://dadosb3.com/ativos/acoes/setor/materiais-basicos?lang=en
- [C9] Mexico SIMEC.B, VITRO.A: https://www.bmv.com.mx/en/issuers/corporativeinformation/SIMEC-5685-CGEN_CAPIT and https://www.tradingview.com/symbols/BMV-VITRO%2FA/?solution=43000699502
- [C10] Malaysia 2852, 6556: https://www.sc.com.my/api/documentms/download.ashx?id=4a6a5978-297e-491b-a50f-f2ffd6ea36c6
- [C11] South Africa PPC, SEP, AFT: https://www.businessday.co.za/shares/ and https://senspdf.jse.co.za/documents/2026/JSE/ISSE/SEP/FY2026.pdf
- [C12] Turkey KRDMD, BRSAN, NUHCM: http://analysthero.com/heatmap/sectors/basic-materials/turkey/month
- [C13] China A-share 601003: https://stockanalysis.com/quote/sha/601003/statistics/
- [C14] Chile/Peru/Colombia CAP, MOLYMET, CPACASC1, CEMARGOS: https://huggingface.co/datasets/kjhq/Chile-Stock-Symbols-and-Metadata , https://StockAnalysis.com/quote/bvl/CPACASC1/ , https://huggingface.co/datasets/kjhq/Colombia-Stock-Symbols-and-Metadata
- [C15] Poland/Greece COG, STP, ELHA, ALMY: https://polandinsight.com/markets/cognor-holding/ and https://huggingface.co/datasets/kjhq/Greece-Stock-Symbols-and-Metadata
- [C16] Saudi 3002, 3090: http://analysthero.com/heatmap/industries/building-materials/saudi-arabia/6-months
- [C17] UAE GCEM, NCC: https://www.adx.ae/en/main-market/company-profile/gcem/shareholder-and-board and https://al-ghurair.com/en/newsroom-hub/newsdetail/Al-Ghurair-Investment-launches-AED-10.00-per-share-voluntary-conditional-offer-for-National-Cement-Company
- [C18] Egypt SCEM, MCQE: https://fra.gov.eg/en/fra_news/%d8%aa%d8%ad%d8%af%d9%8a%d8%af-80-%d9%88%d8%b1%d9%82%d8%a9-%d9%85%d8%a7%d9%84%d9%8a%d8%a9-%d9%85%d8%b9%d8%aa%d9%85%d8%af%d8%a9-%d9%85%d9%86-%d9%85%d8%a4%d8%b4%d8%b1-egx100-%d9%85%d8%b3%d9%85%d9%88%d8%ad-%d8%a8%d8%a5%d9%82%d8%b1%d8%a7/
- [C19] Nigeria/Kenya BETAGLAS, PORT, CRWN: https://ngxgroup.com/exchange/trade/equities/listed-companies/ and https://africandividends.com/site-map/

## Task B: IPO / spin-off / carve-out pipeline, late Dec 2026 into 2027

Status key: **Filed/priced** = prospectus, DRHP, listing application or priced offer found. **Announced** = company/exchange announcement without a priced offer. **Rumored/reported** = press or people-familiar reporting only; do not treat timing or size as confirmed. Sizes are offer size unless labelled valuation.

### Confirmed filed, priced or scheduled

| Company / deal | Venue | Status | Expected timing | Size if known | Small-cap ledger relevance | Source |
|---|---|---|---|---|---|---|
| Kunlun New Energy Materials (3917) | HKEX Main Board | Priced / expected listing | 29 Dec 2026 | About HKD 403.5m offer | Battery-electrolyte plant assets; enters H-share small-cap universe immediately | https://www.ipox.com/ipo-calendar?mode=all |
| PRM Technology (3257), Youibot Robotics (3671), CVA Innovation (6155), XTX Technology (6678), Alkaidsemi (9875) | HKEX | Priced or expected | 29-30 Dec 2026 | About HKD 360m-592m each | Industrial testing, robotics, chips, memory; asset-light vs ledger bias, but true small-cap entrants | https://www.ipox.com/ipo-calendar?mode=all |
| KTC Group Holdings | SGX | Priced | 12 Jan 2027 | SGD 61.48m offer | Civil-engineering contractor; physical project backlog | https://www.ipox.com/ipo-calendar?mode=all |
| Manda Resources (MRL) | ASX | Filed, prospectus open | 6 Jan 2027 | A$26.5m raise at A$0.50 | Gold/antimony/potash exploration; pre-revenue, physical-asset option only | https://www.asx.com.au/listings/upcoming-floats-and-listings.html |
| ABC Commodities (ABC) | ASX | Filed | 22 Jan 2027 | A$5m raise at A$0.20 | Mineral exploration micro-cap | https://www.asx.com.au/listings/upcoming-floats-and-listings.html |
| XLR8 Metals (XL8) | ASX | Filed | 29 Jan 2027 | A$6m raise | Leonora gold exploration | https://smallcaps.com.au/upcoming-ipos |
| Indigo Metals (IGM) | ASX | Filed | 24 Feb 2027 | A$7m raise | Gold/antimony/molybdenum/copper/silver projects | https://smallcaps.com.au/upcoming-ipos |
| Bumhan Mecatec | KOSDAQ | Filed, price band set, postponed once | Book-building 14-20 Jan 2027; retail 25-26 Jan; listing date not published | KRW 198.4-243.6bn offer | Pressure vessels, towers, heat exchangers for energy plants; best physical-asset fit in Korea pipeline | https://www.preipovaluation.com/markets/korea/ipo-calendar/ |
| JNTG | KOSDAQ | Filed / approved | Price 12 Jan 2027; retail 13-14 Jan | About USD 68m | Carbon materials for batteries/fuel cells | https://www.preipovaluation.com/markets/korea/ipo-calendar/ |
| CIS Chemical | KOSDAQ | Filed / approved | Retail 21-22 Jan 2027; listing reported 3 Feb | About USD 17m | Fine-chemical plant assets | https://www.preipovaluation.com/markets/korea/ipo-calendar/ |
| PGT Co. | KOSDAQ | Filed, amended 16 Dec 2026 | Retail 26-27 Jan 2027 | KRW 21.0-25.2bn raise | Fine chemicals; KRX preliminary approval 19 Nov 2026 | https://investember.com/analysis/ipo/kr/pgt-co-ltd |
| Chandan Steel | India mainboard (NSE/BSE) | DRHP/UDRHP filed 21 Dec 2026 | 2027, not announced | Not stated in source | Stainless-steel plant; direct ledger fit | https://gmptoday.in/ipo-drhp-filings/ |
| Saffron Speciality Papers | India (SEBI/BSE SME track) | DRHP filed 18 Dec 2026 | 2027, not announced | Not stated in source | Paper mill assets; SME-to-mainboard candidate | https://gmptoday.in/ipo-drhp-filings/ |
| Bhagya Machine Tools; MRC Infracon; Ask Food & Beverages; Doit Industries | BSE SME / India SME | Drafts filed Nov-Dec 2026 | 2027, not announced | Not stated in source | True micro/small-cap entrants; machine tools and infra are physical, food is not | https://gmptoday.in/ipo-drhp-filings/ and https://www.ipomarket.in/ipo-pipeline |
| South Eastern Coalfields | India mainboard | DRHP received 4 Nov 2026; Coal India subsidiary carve-out, offer for sale only | 2027, not announced | OFS only; size not stated in source | Coal mines, washeries, rail sidings; large, but a physical-asset carve-out to track | https://eqmint.com/upcoming-ipos-india/ |
| Inox Air Products | India mainboard | DRHP received 1 Oct 2026, addendum 17 Dec 2026; OFS | 2027, not announced | OFS up to 7.72 crore shares | Air-separation plants on customer sites; excellent physical-reality candidate | https://eqmint.com/upcoming-ipos-india/ |
| Hindustan Coca-Cola Holdings | India mainboard | Draft received 7 Nov 2026; OFS | 2027 | OFS up to 99.75 crore shares; about USD 1bn reported raise | Bottling plants and distribution assets; likely mid/large-cap, track as benchmark | https://eqmint.com/upcoming-ipos-india/ |
| Quest Global | India mainboard | DRHP filed 24 Dec 2026 | Early 2027 queue, timetable not announced | Up to INR 10,766 crore (about USD 1.16bn) | Engineering services, asset-light; include only for pipeline completeness | https://hedgeco.net/news/12/2026/carlyle-backed-quest-global-files-draft-papers-with-sebi-for-up-to-1-16-billion-india-ipo.html |
| PhonePe, Razorpay, Navi, Acko | India mainboard | DRHP/UDRHP filed; PhonePe/Razorpay have SEBI observations | Reported Q1/Feb 2027 for PhonePe/Razorpay; Navi/Acko not announced | PhonePe OFS only; Razorpay fresh INR 2,700 crore plus OFS; Navi fresh INR 3,000 crore; Acko fresh up to INR 1,250 crore plus OFS | Fintech/insurtech, not asset-heavy; they will absorb India IPO liquidity and index attention | https://ceoindiamagazine.com/startup-ipos-to-watch-in-2027/ |

India queue scale: SEBI listed 93 draft offer documents awaiting observations on 18 Dec 2026, and one pipeline tracker counts 160 companies in the 2027 queue. Treat any single-name timing as provisional until RHP/pricing. Sources: https://eqmint.com/upcoming-ipos-india/ and https://www.ipomarket.in/ipo-pipeline

### Announced spin-offs / carve-outs, not yet priced

| Company / deal | Venue | Status | Expected timing | Size if known | Relevance | Source |
|---|---|---|---|---|---|---|
| BK Holding (Lion Finance spin-off) | AIM, London | Announced / reported admission imminent | Late Dec 2026 in source; verify whether admitted | About GBP 70m target market cap, GBP 7.7m raise | Tbilisi housing redevelopment; small-cap property/industrial orphan, frontier exposure via Georgia | https://ceofrontier.com/articles/70m-georgian-developer-bk-holding-plots-aim-float-via-lion-finance-spin-off |
| Kingsgate Consolidated: Nueva Esperanza spin-out | ASX | Announced plan; terms not shared | Key terms early 2027 | Not disclosed | Chilean silver-gold project in Atacama; physical asset, pre-development | https://finimize.com/content/kingsgate-plans-asx-ipo-for-its-nueva-esperanza-project |
| Davion Healthcare IP spin-off | Nasdaq (proposed) | Announced 3 Dec 2026 in SEC 6-K | Early Feb 2027, subject to Nasdaq approval | 4 new shares per 5 held; no raise stated | IP portfolio, not physical; listed for spin-off completeness only | https://www.sec.gov/Archives/edgar/data/2039072/000168316826009270/davion_6k.htm |

### Rumored / reported only: mark as unconfirmed

| Company / deal | Venue | Status | Expected timing | Size / valuation if reported | Relevance | Source |
|---|---|---|---|---|---|---|
| Syngenta Group | HKEX | Rumored/reported | Early 2027 | About USD 5bn raise; valuation at least USD 66bn reported | Agrochemical plants and seeds; large-cap, not small-cap, but a major H-share supply event | https://cpanel.mwcradio.com/news/articles/2026/dec/15/ai-reality-check-shifts-asia-2027-ipo-spotlight-to-safer-bets/1562698/?refer-section=technology |
| Asia OneHealthcare | Malaysia (reported) | Rumored/reported | As early as Q1 2027 | Over USD 2bn raise | Private hospitals; physical assets but likely mid/large-cap | Same Reuters summary as above |
| AWC Lifestyle Property REIT | Thailand (reported) | Rumored/reported | Early 2027 | Up to USD 1bn | Hotel/property REIT; asset-heavy, income-vehicle rules differ from operating companies | Same Reuters summary as above |
| Mapletree Investments vehicle | Singapore (reported) | Rumored/reported | As early as Q1 2027 | At least SGD 1bn (about USD 771m) | Real-estate assets; REIT/fund structure to verify | Same Reuters summary as above |
| Logisteed Holdings | Japan (reported) | Rumored/reported | From 2027 | About USD 4bn | Logistics warehouses and fleet; large-cap carve-out benchmark | Same Reuters summary as above |
| Inox Clean Energy | India (reported) | Rumored/reported | 2027 | About USD 1bn | Renewable generation assets; distinguish from filed Inox Air Products above | Same Reuters summary as above |
| DeepSeek | Shanghai (reported) | Rumored/reported filing aim | File by early Feb 2027, reported | About USD 250bn valuation sought | Not small-cap and not physical-asset; pipeline context only | https://www.alpha-sense.com/api/html-embed/file-346b18b9a987917a5edf4c33478239bc657d97c9-html/ |
| Uniper re-privatisation | Frankfurt (reported) | Rumored/reported dual-track IPO or 75% stake sale; government not confirmed | Possible Apr 2027 IPO; binding stake bids Feb 2027 | About EUR 12bn valuation reported | Power/gas assets; large-cap, but a European supply and orphan-float precedent. Note: already listed with tiny float in some reports, so “IPO” means re-float/sell-down, verify structure | https://www.ipox.com/news/ipo-news-germany-delays-uniper-ipo-to-april-to-allow-stake-bids |
| Plenitude (Eni), Golden Goose | Euronext Milan | Watchlist/rumored; no confirmed pricing date or ticker found | 2027, unconfirmed | Plenitude about EUR 8bn equity value context; Golden Goose about EUR 1bn prior raise target | Energy retail/renewables and luxury; not small-cap | https://wealthorbitcenter.com/upcoming-italian-ipos-in-2027-top-borsa-italiana-piazza-affari-companies-to-watch/ |
| Morse Micro, Swipejobs, Winning Group | ASX | Reported potential floats | H1 2027 / deferred into 2027 | A$500m-600m-plus, A$2bn, A$1bn indications reported | Mostly asset-light; ASX small/mid pipeline context | https://gomarkets.com/en/articles/upcoming-asx-ipos-to-watch |

### Junior-market flow already entering the universe

Euronext Growth admissions in Dec 2026 included Aqualis (Oslo, 18 Dec), Groma (Milan, 18 Dec), Vantiva (Paris, 11 Dec) and Nord Gas Solutions (Oslo, 9 Dec; NOK 537.5m secondary placement at NOK 21.50). These are already listed, so they belong in a “new entrants to screen” bucket rather than the forward pipeline. Source: https://live.euronext.com/en/ipo-showcase and https://www.ad-hoc-news.de/boerse/news/corporate-news/mutares-successfully-places-shares-in-nord-gas-solutions-ahead-of-planned-listing-on-euronext/70617996

HKEX context: 130 listings and HKD 410.3bn IPO fundraising in the first 11 months of 2026, with IPO application validity extended from six to 12 months under a waiver arrangement, which should lengthen the visible filed pipeline into 2027. Source: https://www.hkex.com.hk/News/News-Release/2026/261221news?sc_lang=en

### Gaps and monitoring list

- **TSE Growth (Japan), AIM beyond BK Holding, Euronext Growth forward calendar:** no verified named Jan 2027 priced pipeline was found in this pass. Monitor JPX new-listings, LSE AIM admission notices and Euronext IPO showcase weekly; do not backfill with rumored names.
- **India SME:** the filed-draft trackers are the best source, but names churn quickly. Re-pull SEBI/BSE SME/NSE Emerge drafts before adding any SME name, and check minimum lot, market-maker and migration rules.
- **KOSDAQ:** dated deals are filing-driven and can move; Bumhan Mecatec already postponed once. Use DART registration statements as primary source.
- **ASX:** ASX upcoming-floats page only records formal listing applications and warns dates/codes can change; use it as the primary calendar and prospectuses for asset detail.
- **HKEX:** application proofs are the primary source; priced Dec 2026 deals above should be moved to “listed, screen for ledger” once trading and first filings are confirmed.

## Suggested sequencing for the ledger

1. **First wave (English filings, physical assets, clean tickers):** MOIL, Sandur, Feng Hsin, Tung Ho, TPI Polene, Tata Steel Thailand, Cahya Mata Sarawak, Philex, Atlas, Ferbasa, Kepler Weber, Cementos Pacasmayo, PPC, Afrimat, Kardemir, Cognor, ElvalHalcor, Najran Cement, Sinai Cement, Beta Glass.
2. **Second wave (language/state-control work):** BBMG, West China Cement, Maanshan, Chongqing Iron & Steel, Liuzhou Steel, KIOCL, GMDC, Semen Baturaja, Timah, Krakatau Steel, Ha Tien Cement, Lam Thao, Ann Joo, Tupy, Schulz, Grupo Simec, CAP, Molymet, Cementos Argos, Sephaku, Borusan, Nuh Çimento, Stalprodukt, Alumil, Tabuk Cement, Gulf Cement, Misr Cement Qena, East African Portland, Crown Paints Kenya.
3. **Event/status bucket, verify before any thesis:** Pomina (restricted/alert), Vitro (reported delisting seek), National Cement UAE (live conditional offer closing 9 Jan 2027 unless extended).
4. **Pipeline watch:** Bumhan Mecatec, Chandan Steel, Saffron Speciality Papers, Inox Air Products, South Eastern Coalfields, Kingsgate Nueva Esperanza spin-out, BK Holding admission status, and the HKEX 29-30 Dec 2026 listings once trading.
