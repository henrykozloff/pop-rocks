# Context for whoever works on Pop Rocks next

Read this first, then `data/MANIFEST.md`. This file says what Pop Rocks is, who it is for, how it
is built, what the owner wants it to look like, and what to do next.

## What it is

Pop Rocks is a Mac app that answers one question for any place in the lower 48 states: can the grid
there power what you want to build? It is one map and one scrolling panel. You type a place (or click
the map), pick a use and its size, and get Likely yes, Possibly or Unlikely with the reason, whether
the utility's own numbers or a rule of thumb decided it, the utility to call with questions to ask,
and better spots nearby. The rest of the site report sits in closed folds below that. Everything
runs on the user's Mac: no account, no API keys and no AI model writing text.

## Who it is for

Anyone with a power question about a place: someone building homes or adding EV chargers, a fleet planning a truck
depot, a broker or manufacturer comparing land, a data center developer. It started as a demo for the site team at Atoms
(atoms.co). In December 2026 Henry put it in his portfolio as a tool, asked for "utility to all", and it was rebuilt around
six everyday uses. It stays a grid and land tool. Pop Rocks measures room for new load, not room to export power, so it
is not pitched to solar or battery developers.

Pitch, for the README and the demo (keep it about this short):

> Can the grid power it? Type any US place and what you want to build, from a street of homes to a data center, and Pop Rocks
> answers from public data on lines, substations, plants and each utility's own spare capacity. It tells you who to call and
> where a better spot is, so you can rule land in or out before paying for a load study.

## Where it stands (December 2026)

- Map of the lower 48: about 92,000 transmission lines, substations from OpenStreetMap (with
  names and owners) plus estimates from line ends where OSM has none, 14,500 plants plus 1,600
  planned ones (EIA-860M, October 2026), every interstate and freeway (FHWA National Highway
  System), gas pipelines (EIA), urban areas, counties.
- Spare capacity for five utilities in one schema in MW (`scripts/build_capacity.py`): SCE
  (Southern California), Con Edison (New York City, Westchester), National Grid (upstate New York
  and Massachusetts) and Rhode Island Energy. MA and RI publish MVA, converted at a 0.9 power
  factor. Everywhere else the site report says it is not published.
- Every site report names the utility and its 2025 industrial price in that state (EIA-861), the county's
  interconnection queue (Berkeley Lab, end of 2025) and, in the ten preset markets, the zoning
  district with what it likely allows. Houston and Texas outside cities are called unzoned.
  Zoning readings in `data/zoning_districts.csv` are all `verified=no` and the app says so.
  Unincorporated LA County is an eleventh zoning area (its map was last fully refreshed in 2014).
- Which utility serves a spot (December 2026 fix): the HIFLD territories overlap, and picking the
  smallest one was right only 24.5% of the time. `scripts/build_serving.py` now places every OSM
  substation whose operator matches a territory it sits in, plus the utilities' capacity maps, in
  `serving.json`. `lib/grid-context.ts` and `python/poprocks/serving.py` pick the territory with the
  most proof nearby (the same rule in both, so the price feature matches the app). `--check` hides each
  substation in turn: 86.6% right, 93.7% when it says it's sure, 67% when it says "most likely".
  `lib/utility-names.ts` turns legal names into the name on the bill (ComEd, Eversource, Dominion).
- Place search (`lib/places.ts`) works offline: 16,298 towns of 1,000+ people and 40,532 ZIP codes
  from GeoNames through two npm packages (`scripts/build_towns.mjs`), plus counties and states.
  geonames.org itself is blocked from the cloud; a fresh download on a normal connection would update
  the 2020 populations. Only street addresses go to the Census geocoder.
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
  held out at a time, and ships the best. Retrained December 21, 2026 on the corrected prices: XGBoost
  for warehouses (AUC 0.876) and factories (0.878), random forest for data centers (0.865), against
  0.69 to 0.75 for the rule score. Rail distance is the top input for warehouses and factories, and
  freeway distance (from the National Highway System, not Natural Earth) is second for data centers.
  Results are in the README.
  `tests` do not cover the Python side; compare a few points in Python and the app after changes
  to the features (they matched to 4 decimals in December 2026).
- No local AI. It was removed in December 2026 (Henry's call: it added a 2 GB download and a risk of made up numbers just
  to rephrase figures the app already had). `lib/summary.ts` writes the site summary from the report's own numbers and ends
  it with questions for the utility. "Copy report" copies the summary plus every fact with its source.
- Built to answer "why not just ask ChatGPT?" (December 2026): a site list upload
  (`lib/sitelist.ts`, drop a CSV or use `public/sample-sites.csv`) that ranks every row with the
  same rules and models as the report; the 20 best spots in view with a CSV export; a source and
  date under every number (`lib/sources.ts`); and a blind test (`python/backtest.py` writes
  `public/data/backtest.json`): with one region hidden at a time, the factory model's top 10 picks
  per region were real 85 of 90 times, warehouses 79, data centers 69, against about 22 by chance.
  Rerun it after retraining.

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
6. Raise the 67% on sites where the utility is only "most likely". More substation operators in
   OpenStreetMap or a better territory file would do it.
7. Parcel acreage looks like square feet for some New Jersey parcels (75,000+ acres). Check
   `scripts/build_parcels.py`.

## The owner's design rules (their words, keep to them)

- No icons. No double filters. One scrolling side panel. No tabs.
- There is no chat since the local AI was removed in December 2026. What to ask the utility sits right under the facts.
- No "1 2 3" steps, no bubbles, nothing that looks "super AI obvious".
- Keep it simple: pick what you want to power, map the nearby grid.
- The underwriting feature was removed on purpose. Don't bring it back or suggest it.
- Logo colors: deep green (#052e22) and electric green (#00d26a). Henry moved the look to green and energy on
  December 23, 2026.
- The logo is clear and executive (Henry, same day). It replaced the cartoon candy mascot: a P folded from a solid
  block, like a building seen from the corner, with one side lit in electric green. `brand/logo.svg` is the source for the icons:
  change it, then run `npm run icons`. `brand/` also has the mark alone and the mark with the name, each for dark and
  light backgrounds. Keep it flat: no gradients, glow or outline.
- Writing in the app: plain words, no em dashes.

How the app looks now (December 2026), so it stays custom rather than template-like:

- Type: Inter (Henry prefers it to Overpass, which was tried and dropped), with tabular figures
  for numbers (`num` in `app/globals.css`).
- Colors (December 2026, after Henry called the gray navy look "washed" and "dry"): taken from the
  old candy mascot. Deep blue-black shell (`--background` #060b16, panels #0a1324, map ink #050912), Carolina
  blue for what matters and for yes, amber (#ffbb33) for possibly, coral (#ff5a47) for unlikely.
  Backbone lines hot pink (#ff3d7f), regional lines electric yellow (#ffc21a), both with a soft glow
  (`lines-glow` in `components/map/style.ts`), local lines steel blue. Candy red (#ee2a3c) is
  a thin edge across the top of the panel. The answer fills a solid band in its own
  color with dark text, so it reads from across the room, and the pin on the map wears the same color.
  Warm colors at low opacity turn gray on navy, so tinted boxes stay blue or navy.
- Rounded corners everywhere (Henry asked for them back). The map fills the window. One see-through navy
  panel floats on the left, and the map key runs along the top. The Mac window buttons sit in the panel's
  top corner (`trafficLightPosition` in `electron/main.cjs`, `.traffic-space` in `globals.css`).
- One panel, top to bottom: the place, six uses in a grid, the size, the answer band with the round score
  ring (Henry likes the ring and the rounded bars, keep them), key facts, who to call, best spots, then
  closed folds. Once a site is picked, each use shows its own answer in the grid.
- How it got here: the full map alone felt like "too much going on", and a bare card with one answer was
  "too simple". For a few days in December there were two screens, a quick check and a full map. The
  revamp of December 21 merged them. The rule since: the answer and what helps you act on it are open,
  everything else is a closed fold that shows its most useful number.
- On and Off text instead of pill switches, no badges or step dots, no icons. Shared pieces live in
  `components/panel/parts.tsx` (Heading, Fold, Row, Note).
- On a phone the map sits on top and the panel below it.
- A Figma file (December 2026, page "Pop Rocks v2") holds the earlier full map design. The app has moved on.

## How it's built

- Next.js 16 (App Router, static export to `out/`), React, MapLibre GL, Tailwind.
  This Next version has breaking changes: read `AGENTS.md` and `node_modules/next/dist/docs/`.
- `lib/data.ts` loads `public/data/*.json` in three steps, so the map shows first (states, lines,
  substations, towns), then what an answer needs, then everything else. ZIP codes load when someone
  types five digits. Zoning, flood and water files load per place.
- The answer: `lib/uses.ts` holds the six uses, how each turns into MW and where that number comes from.
  `lib/answer.ts` is the only place that decides Likely yes, Possibly or Unlikely, and how sites rank
  (`rate`). The uses grid, best spots (`lib/spots.ts`) and your own sites (`lib/sitelist.ts`) all call
  it. Its voltage steps are 60, 100, 220 and 345 kV because California runs 66 and 220 and Duke runs 100
  where others run 69, 115 and 230.
- The site report: `lib/score.ts` builds it from one file per kind of data (`capacity`, `grid-context`,
  `zoning`, `flood`, `water`, `rail`, `highways`, `gas`, `ports`, `labor`, `parcels`, `brownfields`).
  `lib/near.ts` holds the lookup grids that keep a site under 6 ms. `lib/summary.ts` writes the
  sentences, `lib/sources.ts` names each number's source, and `lib/model.ts` runs the exported trees.
- The screen: `components/app/pop-rocks.tsx` holds the state. `components/map/layers.ts` is one table that
  drives the switches, the key and the map layers, so a new layer is one entry there plus its drawing in
  `style.ts`. `components/panel/` has one file per part of the panel.
- What it remembers: the open site is in the address bar (`remember.ts`), saved sites in local storage
  (`use-sites.ts`). Local storage belongs to one port, so the Mac app always serves on 47615.
- Electron wraps the static site: `electron/main.cjs`. `scripts/package-mac.mjs` builds the app,
  `scripts/make-dmg.mjs` the .dmg. Both sign with a Developer ID and notarize when the Apple
  settings in `scripts/apple.mjs` are set, and fall back to an ad hoc signature otherwise.
- Python in `python/`: `build_training.py` and `train.py` (benchmarks XGBoost, LightGBM and a
  random forest, SQLite via SQLAlchemy in `poprocks/db.py`), `explorer.py` (Streamlit).
  `train.py --all` exports the three winning models to `public/data/`. XGBoost and LightGBM need
  `brew install libomp` on a Mac.
- Data download: `scripts/data/fetch.py`, documented in `data/MANIFEST.md`. Each layer then has
  its own builder in `scripts/`: `build_substations.py`, `build_capacity.py`,
  `build_utilities.py`, `build_serving.py` (run it after any of those three), `build_queue.py`, `build_zoning.py`, `build_plants.py`, `build_rail.py`,
  `build_flood.py`, `build_water.py`, `build_brownfields.py`.

Commands: `npm install`, `npm run dev`, `npm run build`, `npm run desktop`,
`npm run package:mac`, `npx tsc --noEmit`, `npm test`. There is no lint script.

Tests live in `tests/` and run on a small made up grid (`tests/fixtures.ts`), except `cities.test.ts`,
which checks the utility and the answer for real cities against the real data files. They run with Node's test runner through tsx. `.github/workflows/test.yml`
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
