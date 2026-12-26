# Context for whoever works on Pop Rocks next

Read this first, then `data/MANIFEST.md`. This file says what Pop Rocks is, how it is built, how it should
look, and what is still missing.

## What it is

Pop Rocks answers one question about a real building: how much automation can it power, and what would power the rest?
You type an address or click a building on the map, pick what to run in it, and a hologram of the building rises on its true
outline and lights up as far as its power reaches. The older search for open land is still there behind a quiet link.

It is a personal project that shows what public data, Python and three.js can do on a real problem. It should be impressive to
look at and poke at, and still do something useful.

The problem, in one breath: warehouses were wired for lights and forklifts, listings rarely say what a building can carry,
and by the time an electrician finds out the lease is on the table.

## How it is built

- `poprocks/` is the engine, in Python: FastAPI, numpy, shapely and SQLite through SQLAlchemy. `python -m poprocks` serves
  the API and the built web app on 127.0.0.1:47615.
- `web/` is the app: Vite, TypeScript, React for the panel and plain three.js for everything drawn. Screenshots need
  about 15 seconds after a site opens when there is no graphics card.
- `electron/main.cjs` is the desktop window. It starts the engine on a free port. `scripts/build-engine.mjs` packs the
  engine with PyInstaller, so Windows and both kinds of Mac are each built on their own machine.
- The Windows installer comes from `scripts/windows.iss`. Files are read as UTF-8 in so many words, or as bytes, because
  Windows assumes something else.
- `data/app/`, `data/buildings.db` and `data/sites.db` ship with the app. The scripts that make them are in `scripts/`, and `training/` holds
  the site model.

What each part of the engine decides:

- `streets.py`: the named streets around those buildings, for the map and the ground under the blueprint.
- `buildings.py`: the 219,145 buildings of 50,000 square feet and up, by click, address or name.
- `shortlist.py`: picks the buildings in a town or a state for a client's need, so many square feet of automation. A tenant always gets an even share of
  the building's amps, here and on the building's page (`main` is the whole building's service, `amps` the tenant's).
  With a date, `dated` puts the ones that run it today first, then those likely to by then. Within 2% of the need counts as
  running it (`ROOMY` in `engine.py`, `openMatch` in `app.tsx`), so the list and the building's page say the same.
  Named plants, low roofs and shops come after the rest, and `unfit.py` keeps mills, refineries, power stations and data centers
  from being suggested. They stay on the map.
- `comps.py`: the real listings closest in size, shown beside the guess.
- `service.py`: what a building's electrical service likely is (from its size) and the biggest share of the floor it can run.
  A client's own service (`wants`, a `service.Asked`) takes the place of what the floor would take, on every page and file.
  It keeps the words they used, like "1,200 amps at 208 volts" or "3 MW", and `web/src/format.ts` reads and writes the same.
  The rest of the floor counts as a plain warehouse. The guess is in amps at 480 volts, and another voltage keeps the power
  and changes the amps. `scripts/benchmark.py` checks the guess against real listings.
- `records.py`: what is on file about one building's own power, by its spot on the map: city permits that name the service,
  the amps on its own listing, the power in its contract, the solar on its roof and a year on its meter. A permit for the
  whole building beats a listing, a listing beats a contract for all of its power, and each of them beats the guess. A permit
  or contract for some of it or a meter only raises the guess, and typed amps beat them all.
  `has["by"]` says which one an answer rests on. `scripts/build_records.py` makes the file.
  What somebody noted by hand (`noted` in `saved.db`, by the same spot) comes before all of that. `Engine.learn` puts it
  into the running engine and drops the cached answers. In the panel `learned` in `app.tsx` marks every earlier screen as
  old, so going back works it out again. A number keeps where it was read, and never words out of a list, since those name
  people and a building's page goes to clients. Every answer cached with `kept` belongs to the notes it was asked under.
  Amps in a listing that may be one suite's, another building's or a whole park's carry `whose` (`roster.whose`). They stay
  on their page, and only become a note once somebody says they are this building's.
- `plants.py`: MW for each kind of plant. Five kinds of factory use the middle peak of real plants that never stop (Department of
  Energy visits), at 200,000 square feet, less for each one in a bigger plant. Robot warehouses use the meters of nine real ones,
  battery cells the loads two real plants asked for, chips EIA's manufacturing survey, cold stores its commercial one. All times
  1.2 to ask the utility for. `scripts/benchmark_meters.py` prints the plan against the meters.
- `contacts.py`: each utility's phone number and its page for new or bigger service, by its everyday name and state, for the
  report's "Who to call next". `data/truth/contacts.csv` holds every row with the words around the number and the page it was
  read on, always the utility's own. `scripts/build_contacts.py` packs it, and `--check` opens every page again. A number
  nobody could read there stays empty, and the app says so.
- `owners.py`: who owns a building and everything that owner has, from `data/owners.db`. Landlords keep each building in a
  company of its own, so owners meet by `desk`, which is the address their landlord gets its tax bills at, and `known` is the
  name people know there. Every owner is in exactly one such group. Never add sale prices or values.
- `scripts/build_owners.py` asks every map in `scripts/owner_sources.json` which parcel lies under each building (`fetch`),
  then packs the answers. `scripts/owner_names.py` cleans them: a private person's name never leaves the fetch, and such a
  building only gets `person` and its parcel number. `scripts/landlords.py` puts the names together. Tax advisers and
  registered agents share one address among many landlords, so there the name has to match too (`ADVISER`, `SHARED`), and
  `scripts/landlords.json` holds the big landlords that were checked by hand, with their addresses.
- `letters.py`: the letter to the owner and the email to the utility, filled in from the report. A list becomes one letter per
  landlord (`Engine.letters`, grouped by the owner's `one`, the address and the landlord it goes to), and `word.py` puts them
  in a Word file. When no map has a full address the letter leaves a blank and never guesses one. A pasted row that was only matched
  by its street, or whose address belongs to several landlords, gets none, because it could be somebody else's building.
- `web/src/panel/book.tsx`: the PDF for a client, from a pasted list or the saved buildings. `bind` reads the
  buildings, `draw` makes the pictures while the map stays on screen (`drawing` and `atlas` in `stage.ts`), and `publish`
  saves the file through `electron/preload.cjs`, or prints it in a plain browser. The book is laid out behind the page
  first, so each picture is drawn as tall as the words on its sheet leave room for. It goes to someone else's client, so
  it never shows an owner or a note, not even one typed right behind an address (`roster.for_client`
  only prints names the map has, streets that exist and parts like "Suite 200", never what was typed), and closest
  matches stay out.
- `tour.py`: the saved buildings as drives. Stops more than 60 miles from all the others get a drive of their own, and a drive
  has at most ten, which is what a Google Maps link takes. `table` picks the sizes of switchgear and transformers worth
  printing for a building. `web/src/panel/tour.tsx` lays it out on the same paper as the book. It has owners and notes in
  it, so it is the broker's own and never the client's.
- `earth.py`: any list as a KML file for Google Earth, with the outlines from `Buildings.corners`. `answered` and `mapped` in
  `api.py` fill it. It gets passed on, so it never has an owner, a note or anything somebody typed.
- `mix.py`: what the power plants around a site run on, from EPA's eGRID. True of a region, never of one building.
- `power.py`: Likely yes, Possibly or Unlikely. A utility's published spare capacity wins for loads up to 10 MW. Otherwise a rule on
  voltage and distance. Nothing past 300 MW is ever a likely yes. `/api/check` runs it on every site for the map.
- `scout.py`: the score. Power 35, land 15, workers 15, price 15, freight 10, looks like factory land 10. Cut in half when the
  land or the power fails.
- `listing.py`: reads a pasted listing for its address, size and power with plain rules. Checked against the 210 real quotes in
  `data/truth/services.csv`.
- `waits.py`: how long more power takes, in months, from what others publish. A quote goes in only after it was read on
  the page itself. A month a client has to be running by travels as `by`, with the months left (`waits.when`), and
  `report.on_the_day` says what to count on then. Each wait has a `window`: too late before the first month, likely in time
  only from the second, which is the long end times `SPARE` (1.5, about four jobs in five in SCE's own filing). A median is
  never likely, and neither is anything where the grid outside may have to grow. `ask_by` turns it into the last month to ask.
- `flyers.py`: the words in a broker's PDF, so it can be read like a pasted listing (`Engine.flyer`). It puts wrapped lines back
  together, says what is on every page only once, and leaves out the address that looks like the broker's office (`whose`).
  `columns.py` puts the tables in one back together from where each word stands on the page. Real flyers carry brokers' names
  and phone numbers, so none of them goes in the repo: the tests make their own PDFs with invented ones.
- `needs.py`: reads what a client wrote they are looking for: the kind, the size, the amps, the month and the places. It only
  runs on text that asks for something and names no building, and leaves empty what the message doesn't say. The other places
  a message names come along as links. What brokers call a market is in `MARKETS` in `places.py`.
- `roster.py`: reads a broker's own list, as pasted rows, an email or an Excel file, and says what each row asks of its
  building. A column is told by its name and by what is in its cells, and no row is dropped without a word. `placing.py`
  finds the building: by its address in the town, ZIP code or state that was typed, never in another state, or by its street
  and size when only one roof fits. `on_street` lists the buildings on a street when the number typed isn't on the map. Rows that can't be placed are answered from their size and town, and wrong matches are
  worse than none. `scripts/benchmark_list.py` measures it, and `scripts/benchmark_paste.py` how well an email is cut into its buildings.
- `energy.py`: `shares` answers for every building at once, for the map. `plan` is one site: 12 months by 24 hours, with and without roof solar and a battery. In a building that already stands, both are sized
  for a dull day (`dull` in climate.json), and the battery is the smallest that gets as far as the biggest. The ask to the utility never shrinks
  because of solar or the battery, since a cloudy week still happens.
- `layout.py`: the floor plan the blueprint draws, in meters. `fit` lays it out inside a real outline, `plan` and `place` put a
  new plant on open land clear of real wires, rail and roads.
- `serving.py`: who serves a spot. 21 states publish a map of it, and there that map decides (`service_areas.npz`, from
  `scripts/service_areas.json`). Everywhere else it is the national outlines, held against who owns the substations nearby.
  Those name the right utility for 85% of the buildings in the 21 states, so the panel only says "the utility is" where
  nobody else is drawn over the spot but a town. That holds 96 times in 100. `scripts/check_serving.py` measures both.
  A change to `utilities.json` renumbers it, so run `build_service_areas.py` and `build_serving.py` after it.
- `report.py`: every line of the panel, each with its source or marked as an estimate. In states where industry picks its own supplier
  the price is the state average, because the utility's own number only covers the small customers who never picked.
- One building that fails never takes the list down (`_tried` in `engine.py`). It goes in `poprocks.log`, next to the saved
  sites.
- `scripts/sweep.py` opens random buildings, fields, searches and lists and looks for a crash or a sentence that reads wrong.
  Run it before a release.
- Site ids are made from the coordinates, so a saved site means the same field after the list is rebuilt.

## How it should look

- One scrolling side panel. No icons, no tabs, no double filters, no bubbles and no numbered steps.
- Colors: electric green and deep pine. Pine ink `#0B1F17`, green `#16C479`, glow `#4DF5A5`, green text `#0B6B45`, page
  `#F3F8F5`, night `#05130D`. Power has one color per source everywhere: grid green, battery blue, sun amber.
- A pale page with a dotted US map, ringed markers and white rounded cards. The map stays central.
- The blueprint is a hologram of power in and out, not a realistic building. Light means power: what has none is gray pencil,
  what the roof or the battery adds wears their color, and a line's cross section grows with the megawatts in it. The wires
  come from `one_line` in `layout.py`, so nothing is drawn twice.
- The logo is a flat Block P. `brand/logo.svg` is the source: change it, then run `npm run icons`.
- No underwriting feature, and no local AI for now.
- Writing: plain words, no em dashes, no middle dots as separators, no lists of three.

## Working rules

- Small, clear commits. The tests and the packaged Mac and Windows apps all have to pass on GitHub before anything goes to
  main.
- Only public data from the publisher's own site, except the power lines, logged in `data/MANIFEST.md`. Read a publisher's
  terms before its data goes in, and add what it asks for to `CREDITS.md`, which the app shows too. Never invent a number,
  and say so in the app when something isn't covered.

## Known gaps

- A building's amps are a guess until someone types them. Against 210 listings, 112 of 147 warehouses and 38 of
  63 factories fall between half and twice the guess. More listings in `data/truth/services.csv` would sharpen it.
- 31% of the buildings have no address on the map, so a search for one offers the buildings on that street, then the ones in
  its town. Most are called by the street they stand on. Their town is a neighbor's (right 94 times in 100) or, with none
  within 3 km, the closest ZIP code's (75 in 100).
- Owners are missing for more than half of the buildings. No map of California or New Jersey names owners, and some
  places forbid copying them or using them to sell to people. `data/MANIFEST.md` lists
  which and why. The maps can lag a sale by months, and Ohio's statewide one is from 2023.
- The two robot warehouse loads rest on nine buildings, eight of them Amazon's. Nothing public says which buildings are for lease.
- Spare capacity covers Southern California Edison and Con Edison only. National Grid and Rhode Island Energy publish theirs, but
  their terms forbid passing it on without written permission. PG&E and SDG&E need free accounts.
- What the grid runs on is a yearly mix for one of 22 regions, from 2023, the newest EPA has. It says nothing about one hour.
- Zoning and flood maps cover ten metro areas (`data/markets.json`). In Dallas Fort Worth only five
  cities have zoning, each from its own open data: Dallas, Fort Worth, Arlington, Grand Prairie and Garland. The zoning
  readings in `data/zoning_districts.csv` are all `verified=no`, and the app says so.
- Land cover is from 2021. `build_sites.py` drops land with a big building on it since (Overture, December 2026), but a site
  that was only graded still counts as open. It misses small wetlands, and there is nothing on soil, owners or asking prices of open land.
- Chip plants are sized from a survey average, so the newest fabs draw far more than the app says. No fab has published both
  its load and its floor space.
- The transmission lines come from an undated copy of HIFLD.
- The power plant list is EIA-860M for October 2026. `fetch.py eia860m` and `build_plants.py` refresh it, but eia.gov is blocked from the cloud.
