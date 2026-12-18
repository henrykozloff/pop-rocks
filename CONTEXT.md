# Context for whoever works on Pop Rocks next

Read this first, then `data/MANIFEST.md`. This file says what Pop Rocks is, who it is for, how it
is built, what the owner wants it to look like, and what to do next.

## What it is

Pop Rocks is a Mac app that shows, for any site in the lower 48 states, whether the power grid
nearby can carry the building you want to put there. It opens on the quick check: one card where you
type a site and the MW it needs and get one answer (Likely yes, Possibly or Unlikely), the facts behind
it, the utility to call and the best spots nearby. The full map behind "Open the full map" is the
deeper tool: you pick what you're building (warehouse,
fleet depot, factory or heavy plant), the app maps the lines, substations and plants
around it, adds the utility, its power price, the county's interconnection queue, the zoning
district, freight rail, the flood zone, the water system and nearby brownfields, scores spots with
trained tree models, and writes a short summary of the site straight from those numbers, ending with what to ask the
utility. Everything runs on the user's Mac: no account, no API keys and no AI model writing text.

## Who it is for

Anyone who has to know whether a site can get enough power before spending money on it: industrial brokers and site
selectors, data center developers, fleets planning charging depots for electric trucks and buses, and manufacturers picking a
new plant. It started as a demo for the site team at Atoms (atoms.co) and was broadened in December 2026, when Henry put it in
his portfolio as a tool and wanted it useful beyond one company. Pop Rocks measures room for new load, not room to export
power, so it is not pitched to solar or battery developers.

Pitch, for the README and the demo (keep it about this short):

> Pop Rocks tells you whether the grid near any US site can power what you want to build there, using public data on lines,
> substations, plants and each utility's own spare capacity. It turns a day of digging through utility maps into a few clicks,
> so you can rule out land that can't get power before paying for a load study.

## Where it stands (December 2026, branch data-national)

- Map of the lower 48: about 92,000 transmission lines, substations from OpenStreetMap (with
  names and owners) plus estimates from line ends where OSM has none, 14,500 plants plus 1,600
  planned ones (EIA-860M, October 2026), every interstate and freeway (FHWA National Highway
  System), gas pipelines (EIA), urban areas, counties.
- Spare capacity for five utilities in one schema in MW (`scripts/build_capacity.py`): SCE
  (Southern California), Con Edison (New York City, Westchester), National Grid (upstate New York
  and Massachusetts) and Rhode Island Energy. MA and RI publish MVA, converted at a 0.9 power
  factor. Everywhere else the site report says it is not published.
- Every site report names the utility and its 2025 industrial price (EIA-861), the county's
  interconnection queue (Berkeley Lab, end of 2025) and, in the ten preset markets, the zoning
  district with what it likely allows. Houston and Texas outside cities are called unzoned.
  Zoning readings in `data/zoning_districts.csv` are all `verified=no` and the app says so.
  Unincorporated LA County is an eleventh zoning area (its map was last fully refreshed in 2014).
- Freight rail (BTS/FRA North American Rail Network, October 2026) and 241 rail to truck
  terminals on the map and in the report, with owner and trackage rights. Rail distance is a
  model input too, computed the same way in Python and in the app.
- FEMA 100 year flood zones for the ten market boxes, the EPA water system serving each site
  (lower 48, one file per state, loaded on demand) and EPA brownfields within 1 and 3 miles.
- The site report also gives the nearest gas transmission pipeline and its operator, the nearest
  interstate or freeway, the nearest of the Army Corps' 150 principal ports (2023 tonnage),
  industrial parcels within a mile on the New Jersey and Allegheny County tax rolls (acreage,
  address, use; no dollar values) and county jobs and pay for manufacturing, warehousing and
  trucking (BLS QCEW, 2026 Q2). Line files (rail, gas, freeways) share one decoder, `lib/chain.ts`.
- Three site models: data centers, warehouses and depots, factories. Each benchmarks XGBoost,
  LightGBM and a random forest (same twelve inputs, same direction rules) with one Census division
  held out at a time, and ships the best. December 2026: LightGBM for warehouses (AUC 0.877),
  XGBoost for factories (0.877), random forest for data centers (0.864), against 0.69 to 0.75 for
  the rule score. Rail distance is the top input for warehouses and factories, and freeway
  distance (from the National Highway System, not Natural Earth) is now second for data centers.
  Results are in the README.
  `tests` do not cover the Python side; compare a few points in Python and the app after changes
  to the features (they matched to 4 decimals in December 2026).
- No local AI. It was removed in December 2026 (Henry's call: it added a 2 GB download and a risk of made up numbers just
  to rephrase figures the app already had). `lib/summary.ts` writes the site summary from the report's own numbers and ends
  it with questions for the utility. "Copy report as text" copies the summary plus every fact with its source.
- Address search through the free Census geocoder.
- Built to answer "why not just ask ChatGPT?" (December 2026): a site list upload
  (`lib/sitelist.ts`, drop a CSV or use `public/sample-sites.csv`) that ranks every row with the
  same rules and models as the report; best spots for a whole metro (top 20 in view, CSV export);
  a source and date under every number in the report (`lib/sources.ts`); and a blind test (`python/backtest.py` writes `public/data/backtest.json`): with one region
  hidden at a time, the factory model's top 10 picks per region were real 87 of 90 times,
  warehouses 78, data centers 67, against about 22 by chance. Rerun it after retraining.

Still missing: PJM and ISO-NE live queues (PJM needs a free API key, ISO-NE timed out), load
capacity for PG&E and SDG&E (free accounts the owner has to create), any free load map for
Texas, Georgia, Florida, Pittsburgh or Indianapolis, and zoning outside the ten markets. Flood
zones cover only the ten market boxes. HIFLD gas utility territories, compressors and hubs are
only on NASA's IPv6 server. Industrial parcels cover New Jersey and Allegheny County only
(Houston's HCAD and other Texas counties are manual downloads).

## What to do next

1. Check the zoning readings in `data/zoning_districts.csv` against each city's use tables and
   flip `verified` to yes row by row.
2. Add load capacity for more markets: PG&E and SDG&E once the owner has accounts, then New
   Jersey (PSE&G, JCP&L), Maryland (Exelon), Illinois (Ameren, ComEd). See MANIFEST.
3. Add the PJM queue once there is a `PJM_API_KEY`, and retry ISO-NE.
4. Zoning for the suburbs (New Jersey, Allegheny County, Miami-Dade cities, California through
   the statewide OPR file) and the City of Dallas.
5. Rerun `fetch.py eia860m` and `scripts/build_plants.py` each month EIA posts a new file.
6. Fix utility names: the HIFLD territories overlap and `lib/grid-context.ts` picks the smallest,
   which names Garland for Irving, San Bernard Electric Coop for Houston, Homestead for Miami and
   an Arizona irrigation district for the Inland Empire. The Python features use the same lookup
   for price, so change both and retrain.
7. Parcel acreage looks like square feet for some New Jersey parcels (75,000+ acres). Check
   `scripts/build_parcels.py`.

## The owner's design rules (their words, keep to them)

- No icons. No double filters. One scrolling side panel. No tabs.
- The site summary sits under the zoning card, with what to ask the utility right under it. There is no chat since
  the local AI was removed in December 2026.
- No "1 2 3" steps, no bubbles, nothing that looks "super AI obvious".
- Keep it simple: pick an asset class, map the nearby grid.
- The underwriting feature was removed on purpose. Don't bring it back or suggest it.
- The first run setup took ideas from Ghost Pepper, but Pop Rocks is completely different and
  should stay that way.
- Colors: Carolina blue (#4B9CD3) accent, the red candy mascot in `brand/`.
- Writing in the app: plain words, no em dashes.

How the app looks now (December 2026), so it stays custom rather than template-like:

- Type: Inter (Henry prefers it to Overpass, which was tried and dropped), with tabular figures
  for numbers (`num` in `app/globals.css`).
- Colors (December 2026, after Henry called the gray navy look "washed" and "dry"): taken from the
  mascot. Deep blue-black shell (`--background` #060b16, panels #0a1324, map ink #050912), Carolina
  blue for what matters, amber (#ffbb33) for "possible", coral (#ff5a47) for "no". Backbone lines hot
  pink (#ff3d7f), regional lines electric yellow (#ffc21a), both with a soft glow (`lines-glow` in
  `map-view.tsx`), local lines steel blue. Candy red (#ee2a3c) is the brand: the logo and a thin edge
  across the top of the quick check card and the full map's side panel. The answer sits on a
  Carolina blue band. Warm colors at low opacity turn gray on navy, so tinted boxes stay blue or navy.
- Rounded corners everywhere (Henry asked for them back). The map fills the window and
  everything floats over it on see-through navy panels (86% opaque with a soft blur): the
  side panel on the left, search and the Shortlist button along the top, the map key at the
  bottom, the site report on the right. Built from the Figma design (December 2026, file
  "Pop Rocks app design", page "Pop Rocks v2"). The Mac window buttons sit in the side panel's top
  corner (`trafficLightPosition` in `electron/main.cjs`, `.traffic-space` in `globals.css`).
- Side panel: building types with a small load bar on a log scale, markets and spots as rounded
  rows with a light blue fill when picked, On and Off text instead of pill switches, no badges or
  step dots. Best spots carry the same 01 to 05 numbers on the map. Data counts sit at the
  bottom of the panel. Shared pieces live in `components/atlas/parts.tsx`
  (Heading, Fold, Choice, Toggle).
- Site report (Henry likes the round score gauge and rounded bars, keep them): the question for the picked building
  ("Can the grid here power a fleet depot (2 to 10 MW)?") over a score ring beside the answer (Likely yes, Possibly or
  Unlikely), its reason and the site model bar, then a row of rounded bars for fit by building, four distances, spare
  capacity, zoning, the summary and what to ask the utility, with the details in folds below.
- Kitchen is no longer offered as a building type (too small for the grid to matter). `BUILDINGS` in
  `lib/fit.ts` is the list the pickers use; the fit rules still compute it.
- The first screen is the quick check (`components/check/quick-check.tsx`, December 2026). Henry went back and forth:
  the full map felt like "too much going on", a bare card with only the answer was "too simple". The middle ground is
  one card with the answer, a line under it saying "From the utility's own numbers" or "Rule of thumb", a few facts,
  who to call and the three best spots nearby, over a map that shows only lines, substations and capacity. Keep new
  features off this card unless they help answer the one question; put them on the full map instead.
- The full map (`app/map/page.tsx`) has no welcome card: the quick check is the welcome.
- "Heavy plant" stays the name for 50 MW and up even though data centers are its main users, because the zoning readings
  for that type are for heavy industry and would mislabel districts where data centers are allowed.

## How it's built

- Next.js 16 (App Router, static export to `out/`), React, MapLibre GL, shadcn/ui, Tailwind.
  This Next version has breaking changes: read `AGENTS.md` and `node_modules/next/dist/docs/`.
- `lib/data.ts` loads `public/data/*.json` (compact arrays built by `scripts/build_data.py` and
  `scripts/build_capacity.py`). `lib/score.ts` builds a site report, `lib/fit.ts` judges fit per
  building type, `lib/capacity.ts` reads spare capacity, `lib/grid-context.ts` finds the utility,
  price and county queue, `lib/zoning.ts` loads a market's zoning on demand and finds the district,
  `lib/flood.ts` and `lib/water.ts` do the same for flood zones and water systems (all three on
  `lib/polygons.ts`), `lib/rail.ts` finds the nearest rail line and terminal, `lib/brownfields.ts`
  counts brownfields,
  `lib/summary.ts` writes the site summary, the questions for the utility and the plain text report, `lib/sources.ts` names each
  layer's source and date, `lib/sitelist.ts` reads and ranks an uploaded site list, `lib/model.ts` runs the
  exported trees (XGBoost, LightGBM or random forest) in the browser.
- The quick check lives in `components/check/quick-check.tsx` with its rules in `lib/answer.ts` (the answer,
  its basis, the facts, who to call, best spots nearby and the copy text). The full map lives in
  `components/atlas/` (`site-atlas.tsx` holds the page, `map-view.tsx` the map, shared with the quick
  check, `sidebar.tsx` the side panel, `site-panel.tsx` the site report).
- Electron wraps the static site: `electron/main.cjs`. `scripts/package-mac.mjs` builds the app,
  `scripts/make-dmg.mjs` the .dmg. Both sign with a Developer ID and notarize when the Apple
  settings in `scripts/apple.mjs` are set, and fall back to an ad hoc signature otherwise.
- Python in `python/`: `build_training.py` and `train.py` (benchmarks XGBoost, LightGBM and a
  random forest, SQLite via SQLAlchemy in `poprocks/db.py`), `explorer.py` (Streamlit).
  `train.py --all` exports the three winning models to `public/data/`. XGBoost and LightGBM need
  `brew install libomp` on a Mac.
- Data download: `scripts/data/fetch.py`, documented in `data/MANIFEST.md`. Each layer then has
  its own builder in `scripts/`: `build_substations.py`, `build_capacity.py`,
  `build_utilities.py`, `build_queue.py`, `build_zoning.py`, `build_plants.py`, `build_rail.py`,
  `build_flood.py`, `build_water.py`, `build_brownfields.py`.

Commands: `npm install`, `npm run dev`, `npm run build`, `npm run desktop`,
`npm run package:mac`, `npx tsc --noEmit`, `npm test`. There is no lint script.

Tests live in `tests/` and cover the scoring rules and best spots on a small made up grid
(`tests/fixtures.ts`). They run with Node's test runner through tsx. `.github/workflows/test.yml`
runs them, plus a build, on every pull request and on pushes to `main`. If you change a rule or a
weight, update the test that covers it.

## Releases

- Bump `version` in `package.json`, push to `main`.
- On GitHub, Actions > Release > Run workflow with a tag like `v1.2.0`. It builds arm64 and x64
  .dmg and .zip on macOS and attaches them to the release. The README buttons point at
  `releases/latest/download/`, so they update by themselves.
- The Release workflow signs and notarizes the app once the five Apple secrets are in the repo
  (listed under "Signed releases" in the README). That needs a paid Apple Developer account.
  Without the secrets it builds unsigned and the first launch is blocked. The README explains:
  press Done, System Settings > Privacy & Security > Open Anyway. Keep those steps under the
  download button for older releases and local builds.

## Working rules for this repo

- Commit as the owner (hkozloff4). Keep commit messages plain.
- Download data only from each publisher's own site and record it in `data/MANIFEST.md`.
- Don't put API keys or paid services in the app. It must stay free to run for anyone.
- Don't open pull requests unless asked; push to `main`.
