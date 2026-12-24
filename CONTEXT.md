# Context for whoever works on Pop Rocks next

Read this first, then `data/MANIFEST.md`. This file says what Pop Rocks is, how it is built, what the owner
wants it to look like, and what to do next.

## What it is

Pop Rocks is a site scout for automated factories. You say what the plant makes, how big it is and where. It ranks 9,000
open, flat sites across the lower 48 by whether the grid around them can feed it. The map answers while the plant is
being sized, and opening a site drops you into a holographic blueprint of the plant running on that grid for a day.

It is a portfolio project: Henry's words are "a personal project to show im technical" and "a real estate x ai/robotics
buildout tool". It should be impressive to look at and poke at, and still do something useful. It is not for one company
any more (it began as a demo for the site team at Atoms).

The problem, in one breath: robots run day and night, land gets picked before anyone checks the power, and the utility
then needs 6 to 18 months to study the load and 18 to 60 to extend a line (one Midwest grid company's numbers, quoted by
Berkeley Lab). The first screen says this.

## How it is built

- `poprocks/` is the engine, in Python: FastAPI, numpy, shapely and SQLite through SQLAlchemy. `python -m poprocks` serves
  the API and the built web app on 127.0.0.1:47615.
- `web/` is the app: Vite, TypeScript, React for the panel and plain three.js for everything drawn. Screenshots need
  about 15 seconds after a site opens when there is no graphics card.
- `electron/main.cjs` is the Mac window. It starts the engine on a free port. `scripts/build-engine.mjs` packs the engine
  with PyInstaller, so each kind of Mac chip is built on its own machine.
- `data/app/` and `data/sites.db` ship with the app. The scripts that make them are in `scripts/`, and `training/` holds
  the site model.

What each part of the engine decides:

- `plants.py`: MW for each kind of plant. Battery cells use the loads two real plants asked for. The rest use EIA survey kWh a square foot, times 2 for running nonstop, times 1.2 to ask the utility for.
- `power.py`: Likely yes, Possibly or Unlikely. A utility's published spare capacity wins for loads up to 10 MW. Otherwise a rule on
  voltage and distance. Nothing past 300 MW is ever a likely yes. `/api/check` runs it on every site for the map.
- `scout.py`: the score. Power 35, land 15, workers 15, price 15, freight 10, looks like factory land 10. Cut in half when the
  land or the power fails.
- `energy.py`: 12 months by 24 hours, with and without roof solar and a 4 hour battery. The ask to the utility never shrinks
  because of solar or the battery, since a cloudy week still happens.
- `layout.py`: the floor plan the blueprint draws, in meters, and where it sits so no real wire, rail or road runs through it.
- `report.py`: every line of the panel, each with its source or marked as an estimate. Who serves a spot comes from
  `serving.py` (87% right in a hidden test, 94% when it says it's sure). In states where industry picks its own supplier
  the price is the state average, because the utility's own number only covers the small customers who never picked.
- Site ids are made from the coordinates, so a saved site means the same field after the list is rebuilt.

## The owner's design rules (keep to them)

- No icons, no tabs, no double filters, no bubbles, no "1 2 3" steps. One scrolling side panel.
- It should not look obviously AI made. Keep it simple.
- Colors: electric green and deep pine (Henry, December 23, 2026, "green and energy related"). Pine ink `#0B1F17`, green
  `#16C479`, glow `#4DF5A5`, green text `#0B6B45`, page `#F3F8F5`, night `#05130D`. Power has one color per source
  everywhere: grid green, battery blue, sun amber.
- The look he pointed to is https://useagave.com: pale page, dotted US map, ringed markers, white rounded cards.
- The map stays central ("the map visual i think was still a winner?").
- The blueprint is a hologram of power in and out, not a realistic building.
- The logo is Block P, his pick. `brand/logo.svg` is the source: change it, then run `npm run icons`. Keep it flat.
- The name stays Pop Rocks for now.
- No underwriting feature. Don't bring it back or suggest it.
- No local AI for now. It may come back later.
- Writing: plain words, no em dashes, no middle dots as separators, no lists of three.

## Working rules

- Commit as hkozloff4, with no co-author lines. Small, clear commits.
- He likes changes pushed to main, once he has said yes. Don't cut a release unless he asks. The public download is still 1.3.
- Only public data from the publisher's own site, logged in `data/MANIFEST.md`. Never invent a number, and say so in the app
  when something isn't covered.

## Known gaps

- Spare capacity is published for five utility areas only. PG&E and SDG&E need free accounts the owner has to make.
- Zoning and flood maps cover ten metro areas (`data/markets.json`). The zoning readings in `data/zoning_districts.csv`
  are all `verified=no`, and the app says so.
- Land cover is from 2021. `build_sites.py` drops land with a big building on it since (Overture, December 2026), but a site
  that was only graded still counts as open. It misses small wetlands, and there is nothing on soil, owners or asking prices.
- Chip plants are sized from a survey average, so the newest fabs draw far more than the app says. No fab has published both
  its load and its floor space.
- The transmission lines come from an undated copy of HIFLD.
- The power plant list is EIA-860M for October 2026. `fetch.py eia860m` and `build_plants.py` refresh it, but eia.gov is blocked from the cloud.
