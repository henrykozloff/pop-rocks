# Context for whoever works on Pop Rocks next

Read this first, then `data/MANIFEST.md`. This file says what Pop Rocks is, who it is for, how it
is built, what the owner wants it to look like, and what to do next.

## What it is

Pop Rocks is a Mac app that shows, for any site in the lower 48 states, whether the power grid
nearby can carry the building you want to put there. You pick what you're building (kitchen,
warehouse, fleet depot, factory or heavy plant), the app maps the lines, substations and plants
around it, scores spots with XGBoost models, and writes a short memo about the site with a local
AI model. Everything runs on the user's Mac: no account, no API keys, no paid AI.

## Who it is for

The real estate and site selection team at Atoms (atoms.co), the physical AI company that builds
robots and automated facilities for food, mining and transport. They pick land for factories,
robot depots and warehouses across the US and abroad. Their first question about a site is
whether it can get enough power soon enough. Pop Rocks is being built as a working demo for that
team, so it has to look credible to someone who does this job.

Pitch, for the README and the demo (keep it about this short):

> Pop Rocks tells you, for any US site, whether the local grid can actually power a factory,
> robot depot or warehouse, using public data on lines, substations, plants and each utility's
> own spare capacity. It turns a day of digging through utility maps into a few clicks, so a site
> team can rule out land that can't get power before paying for a load study.

## Where it stands (v1.1.0, December 2026)

- Map of the lower 48: about 92,000 transmission lines, 54,000 substations (guessed from line
  endpoints, not real ones), 14,500 plants plus 1,600 planned ones (EIA-860M, October 2026),
  highways, urban areas, counties.
- Spare capacity for Southern California only: SCE's integration capacity analysis, about 94,500
  points across 3,063 circuits and 571 substations (`public/data/capacity.json`). The site report
  shows MW of new load the nearest SCE line can take, and the best within half a mile.
- Two XGBoost models: data center sites (1,492 real sites) and Amazon fulfillment centers (only 80,
  from about 2014; the weakest part of the app).
- Local AI: Ollama with Llama 3.2 3B writes the site memo and answers chat. A built in writer is
  the fallback when Ollama isn't installed.
- Address search through the free Census geocoder.

The owner's verdict: not ready to show Atoms. LA being the only market with real capacity data
won't work. It needs much better national data, a better map, and the two sentence pitch above.

## What to do next

1. Run `python3 scripts/data/fetch.py all` and fix whatever fails (see MANIFEST for each source).
2. Replace the guessed substations with real ones (NOAA 2017 HIFLD file, then OpenStreetMap for
   anything newer), keeping voltage.
3. Done in December 2026: plants now come from EIA-860M, operating plus planned. Rerun
   `fetch.py eia860m` and `scripts/build_plants.py` each month EIA posts a new file.
4. Add the utility that serves each site (HIFLD retail service territories) and its industrial
   power price (EIA-861) to the site report.
5. Add queue pressure near a site from the LBNL and ISO queues (how many MW are waiting at
   nearby substations or in the county).
6. Add load capacity for more markets, starting with Con Edison and National Grid NY (scripts
   ready), then New Jersey, Maryland, Illinois and PG&E once the owner has a GRIP account. Show
   clearly where no utility publishes this (Texas, Phoenix, Atlanta).
7. Retrain the warehouse model on real industrial sites (EPA FRS factories and warehouses,
   OpenStreetMap warehouses) instead of 80 Amazon sites, and check it on states it never saw.
8. Add zoning to the site report (see the zoning section of `data/MANIFEST.md`). Run
   `fetch.py zoning`, look up the district under each site, and map its code with
   `data/zoning_districts.csv` to whether each building type is allowed, conditional or not
   allowed, checked against each city's zoning code. Hand the district and that verdict to the
   memo and chat prompt so the local AI stops guessing about zoning. Say plainly where a site is
   unzoned (Houston, Texas outside cities) or where Pop Rocks has no zoning file.
9. Put the pitch at the top of the README and in the app's first screen.
10. Rebuild, test on Ontario and Fontana (CA) plus one site in each new market, release v1.2.0.

## The owner's design rules (their words, keep to them)

- No icons. No double filters. One scrolling side panel. No tabs.
- The chat sits under the site description.
- No "1 2 3" steps, no bubbles, nothing that looks "super AI obvious".
- Keep it simple: pick an asset class, map the nearby grid.
- The underwriting feature was removed on purpose. Don't bring it back or suggest it.
- The first run setup took ideas from Ghost Pepper, but Pop Rocks is completely different and
  should stay that way.
- Colors: Carolina blue (#4B9CD3) accent, the red candy mascot in `brand/`.
- Writing in the app: plain words, no em dashes.

## How it's built

- Next.js 16 (App Router, static export to `out/`), React, MapLibre GL, shadcn/ui, Tailwind.
  This Next version has breaking changes: read `AGENTS.md` and `node_modules/next/dist/docs/`.
- `lib/data.ts` loads `public/data/*.json` (compact arrays built by `scripts/build_data.py` and
  `scripts/build_capacity.py`). `lib/score.ts` builds a site report, `lib/fit.ts` judges fit per
  building type, `lib/capacity.ts` reads spare capacity, `lib/memo.ts` and `lib/nearby.ts` write
  the memo and chat prompt, `lib/model.ts` runs the XGBoost trees in the browser.
- UI lives in `components/atlas/` (`site-atlas.tsx` holds the page, `map-view.tsx` the map,
  `sidebar.tsx` the one side panel, `site-panel.tsx` the site report).
- Electron wraps the static site: `electron/main.cjs`. `scripts/package-mac.mjs` builds the app,
  `scripts/make-dmg.mjs` the .dmg. Both sign with a Developer ID and notarize when the Apple
  settings in `scripts/apple.mjs` are set, and fall back to an ad hoc signature otherwise.
- Python in `python/`: `build_training.py` and `train.py` (XGBoost, SQLite via SQLAlchemy in
  `poprocks/db.py`), `explorer.py` (Streamlit). `train.py` exports trees to `public/data/`.
- Data download: `scripts/data/fetch.py`, documented in `data/MANIFEST.md`.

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
