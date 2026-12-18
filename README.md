<div align="center">

<img src="brand/logo.png" width="112" alt="Pop Rocks mascot, a grinning red popping candy crackling with electricity">

# Pop Rocks

**Pop Rocks tells you whether the grid near any US site can power what you want to build there**, so you can rule land in or
out in minutes instead of waiting months on a utility study. Type an address and the MW your building needs, and Pop Rocks answers
from Likely yes to Unlikely. It says whether the utility's own numbers or a rule of thumb decided it, names the utility to call and
what to ask, and pins the best spots nearby. It all runs on your Mac.

<a href="https://github.com/hkozloff4/pop-rocks/releases/latest/download/PopRocks-mac-arm64.dmg"><img src="https://img.shields.io/badge/Download_for_Mac-4B9CD3?style=for-the-badge&logo=apple&logoColor=white" alt="Download for Mac" height="40"></a>

macOS 12+ · Apple Silicon (an [Intel build](https://github.com/hkozloff4/pop-rocks/releases/latest/download/PopRocks-mac-x64.dmg) is also available) · Free and open source

<sub>If your Mac says it can't verify Pop Rocks the first time, press <b>Done</b>, then go to <b>System Settings &gt; Privacy &amp; Security</b>, press <b>Open Anyway</b> and open the app again. <a href="#getting-started">Details below</a>.</sub>

![MIT license](https://img.shields.io/badge/license-MIT-4fd1c5)
&nbsp;
![Runs offline](https://img.shields.io/badge/runs-offline-ff3d9a)
&nbsp;
![Lower 48 states](https://img.shields.io/badge/lower_48-states-ffc93d)
&nbsp;
![Site models](https://img.shields.io/badge/models-XGBoost_%7C_LightGBM_%7C_random_forest-ff8a3d)
&nbsp;
![Next.js and shadcn](https://img.shields.io/badge/built_with-Next.js_%2B_shadcn-6b7a99)

</div>

<p align="center"><img src="docs/screenshot.jpg" alt="Pop Rocks answering Likely yes for a 6 MW fleet depot in Queens, from Con Edison's own capacity map"></p>

## Who it's for

Power is now the first thing that kills an industrial site. Before anyone pays for land, a load study or a letter of intent, someone
has to ask whether the grid there can carry the building, and the answer is scattered across dozens of utility maps in different
formats. Pop Rocks puts that in one place for anyone who asks that question:

- **Industrial brokers and site selectors** screening land for a client before a tour
- **Data center developers** looking for 50 MW and up near strong substations and high voltage lines
- **Fleet operators** planning charging depots for electric trucks and buses
- **Manufacturers** picking a new plant site

It answers how much new load the grid can take, not how much power it can accept, so it isn't built for solar or battery projects
looking to connect to the grid.

## How it answers

- **The utility's own numbers first**: where the utility publishes spare capacity (SCE, Con Edison, National Grid, Rhode Island Energy), its map decides loads up to 10 MW. Enough spare MW on a line within half a mile means Likely yes
- **A rule of thumb everywhere else**: bigger loads, and sites where nothing is published, are judged by the voltage and distance of the substations and lines nearby. The answer says "Rule of thumb, not the utility's numbers" right under it
- **The grid map**: every transmission line (HIFLD), substations from OpenStreetMap (estimated where lines end when it has none) and every power plant on EIA's October 2026 list
- **Best spots nearby**: about 250 points within 8 miles are checked the same way, and the three with the most room for the load are listed and pinned
- **The rest of the site**: utility and price, zoning and flood zone in the preset markets, and on the full map the county's interconnection queue, rail, freeways, water, site models and more

The answer and everything under it are written straight from those numbers. There is no AI model writing text, so nothing is made
up.

## Features

### The quick check

Pop Rocks opens on one card over the map.

- **One answer for one site**: type an address or coordinates, pick what you're building (or type the MW) and press **Check**. Clicking the map checks that spot
- **Where the answer came from**: right under it, either "From the utility's own numbers" with a link to the utility's map, or "Rule of thumb, not the utility's numbers"
- **The facts behind it**: the nearest and strongest substations, the nearest high voltage line and the power plants within 25 miles. Zoning and flood zone join them in the ten preset markets
- **Who to call**: the utility that serves the site, its industrial power price, and two questions to ask it about your load, naming the substation it would likely come from
- **Best spots nearby**: the three spots within 8 miles with the most room for your load, listed and pinned on the map. Click one to check it
- **Copy as text**: the whole answer with its facts, questions and sources, ready for an email or a deal memo

### The full map

**Open the full map** at the bottom of the card has everything else. **Quick check** at the top of its side panel brings you back.

- **The whole grid on one map**: 92,000 transmission lines colored by voltage, substations from OpenStreetMap with their names and owners, 14,500 power plants and 1,600 planned ones from EIA's October 2026 list, every interstate and freeway, gas pipelines and built up areas for the lower 48 states
- **Spare capacity from five utilities**: how many MW of new load each local line can take, from SCE (Southern California), Con Edison (New York City and Westchester), National Grid (upstate New York and Massachusetts) and Rhode Island Energy. Everywhere else the report says plainly that the utility does not publish it
- **Utility, price and queue for every site**: which utility serves it, its 2025 industrial power price from EIA, and how many MW of generators and batteries are waiting in the county's interconnection queue
- **Zoning in the ten preset markets**: the district under the site from the city's own zoning map (plus unincorporated LA County), and whether it likely allows a warehouse, depot, factory or heavy plant. Houston and Texas land outside cities are called out as unzoned
- **Rail, roads and ports**: the nearest freight line with its owner and the railroads that can use it, the nearest rail to truck terminal, the nearest interstate or freeway, and the nearest of the 150 principal US ports with its cargo tonnage
- **Land, flood and water**: FEMA's 100 year flood zones in the ten markets, the water system that serves the site, EPA brownfields nearby, and industrial parcels on the tax roll within a mile in New Jersey and Allegheny County (Pittsburgh)
- **Gas and labor**: the nearest natural gas transmission pipeline and who runs it, and jobs, average pay and how concentrated manufacturing, warehousing and trucking work is in the county
- **Pick what you're building**: Warehouse, Fleet depot, Factory or Heavy plant, each with the power it draws and the grid it needs
- **Best spots for a whole metro**: one button tests about 260 points across the current view and pins the top 20 for what you're building, each with its spare capacity and zoning. Export them as a ranked CSV
- **Rank your own site list**: drop a CSV of addresses or coordinates on the window (or pick one from the side panel) and every site is scored and ranked with the same rules and models as the site report. Sites zoned against the building drop to the bottom. Export the ranked list with each column's source and date in its header
- **A clear answer first**: the site report opens with whether the grid can power the building you picked, the reason, and the spare MW where the utility publishes it
- **A source and date under every number**: each figure in the site report says where it came from and how fresh it is, and a fold at the bottom links every source the report used
- **What to ask the utility**: a short summary of the site ends with the questions to take to the utility, naming the real circuits and MW figures for that spot. Copy the whole report as text for an email or a memo
- **Address search**: type a street address to jump to it and check it
- **Trained site models, blind tested**: one each for data centers, warehouses and depots, and factories, benchmarked across XGBoost, LightGBM and a random forest. Hidden from one region at a time, the factory model's top 10 picks in each region were real factories 87 times out of 90, against about 22 for random picks
- **Shortlist and export**: save sites, rank them side by side and export to CSV or paste straight into Excel
- **Works offline**: all map data ships inside the app, with no account and no API keys

## Getting started

**1. Install.** Download the .dmg with the button above and open it. Drag **Pop Rocks** onto the **Applications** folder in the window that appears.

Releases signed with Pop Rocks' Apple Developer ID open with a double click. Older releases and apps you build yourself aren't registered with Apple, so the first time you open one your Mac says it can't verify the app. To open it:

1. Press **Done** (not Move to Trash).
2. Open **System Settings**, then **Privacy & Security**, and scroll down to the Security section.
3. Next to the line about Pop Rocks being blocked, press **Open Anyway** and enter your Mac password.
4. Open Pop Rocks again and press **Open**. You only do this once.

If macOS still won't open it, run this once in Terminal:

```bash
xattr -cr "/Applications/Pop Rocks.app"
```

Each release also has a plain .zip of the app if you prefer that.

**2. Ask about a site.** Type an address or coordinates (like `40.7300, -73.9250`), pick what you're building and press **Check**. You can also type the MW yourself, or click anywhere on the map. The answer comes first, with the line under it saying where it came from. Below it are the facts behind it, who to call and the three best spots nearby. Press **Copy as text** to paste it all into an email.

**3. Go deeper on the full map.** Press **Open the full map** at the bottom of the card for every map layer, the top 20 spots in a metro and ranking your own site list from a CSV. Click any site there for the full report, with the utility's queue, rail, water, the site models and a source and date under every number.

<p align="center">
  <img src="docs/full-map.jpg" alt="The full map pinning the best fleet depot spots around Dallas Fort Worth">
</p>

## Building types

| Type | Power draw | What it needs from the grid | Example use |
| --- | --- | --- | --- |
| Warehouse | 1 to 5 MW | A substation within a few miles and a highway | Distribution centers and light assembly near customers |
| Fleet depot | 2 to 10 MW | A 69 kV+ substation close by, a highway and a city nearby | Charging and service depots for electric trucks and buses |
| Factory | 10 to 50 MW | A 115 kV or stronger substation close by | Assembly plants and production lines |
| Heavy plant | 50 MW and up | A 230 kV+ substation or a 345 kV line next door | Data centers and heavy industry, like chip fabs and steel mills |

In the quick check each type fills in a typical load (3, 6, 25 and 100 MW), and you can type any other. These are rules of thumb from typical loads. Where a utility publishes spare capacity (SCE, Con Edison, National Grid, Rhode Island Energy), Warehouse and Fleet depot also check it: a site whose nearby lines can't take the building's load drops from a good fit to possible. Only the utility can confirm real capacity.

Best spots skip any spot whose zoning district Pop Rocks reads as not allowing the building type, where it has the city's zoning.

## What stays on your Mac

| Part | Where it runs |
| --- | --- |
| Map data, scores and site models | On your Mac, shipped inside the app |
| Answers and site summaries | On your Mac, written from the report's numbers |
| Shortlist | On your Mac, in the app's local storage |
| Address search | Sends only the address you type to the free [US Census Bureau Geocoder](https://geocoding.geo.census.gov/geocoder/) |

There are no accounts, no analytics and no tracking.

## Preset markets

The full map's side panel offers ten big industrial metros: Los Angeles, the SF Bay Area, Seattle, Dallas Fort Worth, Austin, Houston, Pittsburgh, Indianapolis, Miami and New York. They are also the markets where Pop Rocks has city zoning and FEMA flood maps. You can search any city, county or address in the lower 48, and the grid, plants, utilities and site models cover all of it.

## How the scores work

**Power readiness (0 to 100)** is a transparent rule score:

| Part | Points | Full points when |
| --- | --- | --- |
| Substation distance | 25 | a substation is within 1 mile (none past 10 miles) |
| Substation voltage | 20 | the strongest substation within 5 miles is 345 kV or more |
| High voltage line | 30 | a 220 kV or higher line is within half a mile (none past 15 miles) |
| Nearby generation | 25 | 4,000 MW of operating plants sit inside the chosen radius (log scale) |

**Site models (0 to 100)** say what share of nearby land a spot beats. There are three, one per kind of building:

| Model | Used for | Trained on |
| --- | --- | --- |
| Warehouse and depot | Warehouse, Fleet depot | 2,253 warehouses and truck terminals from the EPA Facility Registry (NAICS 493 and 484), at most 50 per state |
| Factory | Factory | 2,400 factories from the EPA Facility Registry (NAICS 31 to 33), at most 50 per state |
| Data center | Heavy plant | 1,492 real data center sites with exact coordinates |

Each model compares its real sites with three times as many random points 3 to 25 miles from them, plus as many points spread across the country, all in 48 states and DC. It uses twelve measurements: substation distance, the strongest substation voltage and the number of substations within 5 miles, distance to 220 kV and 345 kV lines, generation within 25 miles, distance to the nearest interstate or freeway, distance to a city of 100,000 or more, whether the spot is in a built up area, the county's interconnection queue, the utility's industrial power price, and distance to freight rail. Grid measurements are held to a sensible direction (a closer substation never lowers the score). Queue, price and rail can go either way, and the warehouse and factory models are also free on generation and the high voltage backbone, which those buildings don't need.

Every model is benchmarked three ways on the same measurements: XGBoost, LightGBM and a random forest, all with the same direction rules. Each one is trained on eight Census divisions and tested on the ninth, nine times over, so the score is always on a part of the country the model never saw. The app ships the best one (highest held-out AUC, then the closer test against nearby land):

| Model | XGBoost | LightGBM | Random forest | Rule score | Shipped |
| --- | --- | --- | --- | --- | --- |
| Warehouse and depot | 0.876 (0.854) | **0.877** (0.855) | 0.874 (0.849) | 0.704 (0.646) | LightGBM |
| Factory | **0.877** (0.859) | 0.875 (0.857) | 0.877 (0.855) | 0.691 (0.636) | XGBoost |
| Data center | 0.862 (0.827) | 0.858 (0.821) | **0.864** (0.830) | 0.752 (0.688) | Random forest |

Held-out AUC against all background land, with real sites against land 3 to 25 miles away in brackets. The weakest single region scores 0.836 (warehouse), 0.816 (factory) and 0.810 (data center). All three models beat the rule score by a wide margin, and the three algorithms are within about 0.01 of each other, so the choice between them matters much less than the data.

What each model leans on (share of the shipped model's gain or impurity decrease):

| Measurement | Warehouse and depot | Factory | Data center |
| --- | --- | --- | --- |
| Freight rail distance | 46% | 45% | 14% |
| Substation distance | 23% | 32% | 41% |
| Freeway distance | 13% | 5% | 17% |
| Substations within 5 miles | 4% | 3% | 11% |
| Generation within 25 miles | 5% | 5% | 0% |
| Industrial power price | 2% | 3% | 6% |
| Queue in the county | 2% | 2% | 6% |
| Everything else | 6% | 6% | 4% |

Rail is the strongest sign of a real warehouse or factory: the median one sits 0.4 miles from track, against about 3 miles for the land around it. Freeways come next for warehouses and data centers: the median warehouse is 0.9 miles from an interstate or freeway and the median data center 0.7 miles, against 3.9 miles for the land around them. Part of that is history (industrial land grew up along rail lines), so read a high score as "this looks like where industry already is", not as a promise of rail service.

### Does the ranking work?

`python/backtest.py` tests the models the way a site team uses the app: in a market they have never seen. For each of the nine Census divisions, it trains the shipped model on the other eight, then has it rank the hidden division's real sites among the land 3 to 25 miles around them. If its top 10 picks in a region were random, about 2 or 3 would be real sites.

| Model | Real sites among its top 10 picks, 9 regions | By chance | Real site rated above nearby land | Real sites in the top fifth |
| --- | --- | --- | --- | --- |
| Factory (XGBoost) | **87 of 90** | about 22 | 86 times in 100 | 77% of 2,400 |
| Warehouse and depot (LightGBM) | **78 of 90** | about 22 | 85 times in 100 | 76% of 2,253 |
| Data center (random forest) | **67 of 90** | about 22 | 83 times in 100 | 69% of 1,492 |

The test splits by region, not by year. The public site lists carry no opening dates, and today's grid was partly built to serve the sites already there, so a split by year would flatter the model. The app shows the result under the building types and in the site model card of each report.

These scores are screening tools built from public data. They do not confirm available capacity, which needs a utility load study, and they do not cover zoning, parcels or land price. Zoning is in the site report where Pop Rocks has the city's map.

## Data sources

| Layer | Source | As of |
| --- | --- | --- |
| Transmission lines | HIFLD Electric Power Transmission Lines (US Dept. of Homeland Security), via a [public per-state GeoJSON copy](https://github.com/aveechahal/804hacks/tree/main/public/data/regions) | HIFLD release used in that copy |
| Substations | [OpenStreetMap](https://www.openstreetmap.org/copyright) substations through the Overpass API, with name, operator and voltage (© OpenStreetMap contributors, ODbL). Where OSM has none within a mile, Pop Rocks keeps its estimate from where 69 kV+ line ends meet, marked as estimated | Downloaded December 2026 |
| Power plants | [EIA-860M](https://www.eia.gov/electricity/data/eia860m/), EIA's monthly list of every US generator of 1 MW and up. Operating plants, plus planned ones with their expected online month and construction stage. Generators are summed into one dot per plant and fuel | October 2026 data, released November 24, 2026 |
| Data center sites (model training) | [ATLAS data center map](https://github.com/Ringmast4r/Global-Data-Center-Map) `datacenters.geojson`, exact coordinates only | Downloaded December 2026 |
| Factory and warehouse sites (model training) | [EPA Facility Registry Service](https://www.epa.gov/frs/epa-frs-facilities-state-single-file-csv-download) national file: manufacturing (NAICS 31 to 33), warehousing (493) and trucking (484) sites, at most 50 per state, with surveyed looking coordinates only | Downloaded December 2026 |
| Spare capacity, Southern California | SCE Integration Capacity Analysis, circuit segments, from SCE's [DRPEP](https://drpep.sce.com/drpep/) portal, load capacity column | June 2026 refresh |
| Spare capacity, New York City | [Con Edison](https://www.coned.com/en/business-partners/hosting-capacity) EV and storage load capacity map, MW per 3 phase feeder section | Downloaded December 2026 |
| Spare capacity, upstate New York | [National Grid NY System Data Portal](https://systemdataportal.nationalgrid.com/NY/), EV load serving capacity per feeder | Downloaded December 2026 |
| Spare capacity, Massachusetts and Rhode Island | [National Grid system data portals](https://systemdataportal.nationalgrid.com/): feeder rating minus this year's peak and queued load (MA), and Rhode Island Energy's potential load per feeder. Both are MVA, shown as MW at a 0.9 power factor | Downloaded December 2026 |
| Utility service areas | Electric retail service territories (HIFLD), from [PNNL's hosted copy](https://eedgis.pnnl.gov/arcgis/rest/services/Hosted/Electric_Service_Territories/FeatureServer/0) | HIFLD's last release |
| Industrial power price | [EIA-861](https://www.eia.gov/electricity/data/eia861/) sales to ultimate customers: industrial revenue over industrial MWh per utility, or the state average where the utility only delivers power | 2025 |
| Interconnection queue | Berkeley Lab [Queued Up](https://emp.lbl.gov/queues) data: active projects per county from every grid operator | Through the end of 2025 |
| Zoning | Each city's own zoning map: NYC Planning, LA City, DataSF, Seattle, Austin, the [Texas Zoning Atlas](https://www.mercatus.org/state-and-regional-zoning-atlas-datasets) for Dallas Fort Worth cities, Pittsburgh (WPRDC), Indianapolis, City of Miami and Miami-Dade, plus [LA County Regional Planning](https://planning.lacounty.gov/maps-and-gis/gis-net-public/) for unincorporated land (last fully refreshed in 2014). Full list in [data/MANIFEST.md](data/MANIFEST.md) | Downloaded December 2026 |
| Freight rail | BTS/FRA [North American Rail Network](https://geodata.bts.gov/) lines with owner and trackage rights, and BTS intermodal (rail to truck) terminals | October 2026 |
| Flood zones | FEMA [National Flood Hazard Layer](https://msc.fema.gov/portal/search), 100 year zones and floodways, for the ten market boxes | Downloaded December 2026 |
| Water systems | EPA [community water system service areas](https://www.epa.gov/ground-water-and-drinking-water/community-water-system-service-area-boundaries), version 3 | March 2026 |
| Brownfields | EPA brownfield properties (ACRES records in the [Facility Registry Service](https://www.epa.gov/brownfields)) | Downloaded December 2026 |
| Interstates and freeways | FHWA [National Highway System](https://geodata.bts.gov/datasets/usdot::national-highway-system-nhs/about) via BTS, functional classes 1 and 2 | August 2025 |
| Gas pipelines | EIA [natural gas interstate and intrastate pipelines](https://www.eia.gov/naturalgas/data.php), as hosted by USDOT | 2020 |
| Ports | U.S. Army Corps of Engineers [Principal Ports of the United States](https://www.iwr.usace.army.mil/About/Technical-Centers/WCSC-Waterborne-Commerce-Statistics-Center/), tons of cargo by port | 2023 |
| Jobs and pay | BLS [Quarterly Census of Employment and Wages](https://www.bls.gov/cew/), private employers by county | 2026 Q2 |
| Industrial parcels | New Jersey parcel composite (NJ Office of GIS, tax class 4B) and Allegheny County assessments with parcel centroids ([WPRDC](https://data.wprdc.org/dataset/property-assessments)) | Downloaded December 2026 |
| Urban areas, cities | [Natural Earth](https://github.com/nvkelso/natural-earth-vector) 1:10m | v5 |
| States and counties | US Census boundaries via [us-atlas](https://github.com/topojson/us-atlas) | 2017 |
| Address search | [US Census Bureau Geocoder](https://geocoding.geo.census.gov/geocoder/), looked up live when you search an address | Live |

## Good to know

- **Some substations are estimated.** Most come from OpenStreetMap, which is volunteer mapped and good near cities. Where it has nothing within a mile, Pop Rocks marks an estimated substation where 69 kV+ lines end together, and says so in the report.
- **Power plants are utility scale only.** EIA lists generators of 1 MW and up, so rooftop solar and small backup units are left out. Planned plants are what owners report to EIA. Proposed ones often slip or get canceled, so the site report says how much of the planned power is already under construction.
- **No distribution lines.** Free data covers transmission (69 kV and up) only, so small loads are judged by distance to the nearest substation.
- **Spare capacity covers five utilities.** SCE, Con Edison, National Grid in upstate New York and Massachusetts, and Rhode Island Energy. PG&E and SDG&E publish it behind a free account, and the utilities in Texas, Georgia, Florida, Pittsburgh and Indianapolis publish no free load map, so the report says so instead of guessing. Utilities say their numbers are for information only and change often.
- **Zoning readings are not yet checked.** What each district allows comes from the district's name and type, not a line by line read of each city's use tables, and the report says so. Suburbs outside the ten markets and the City of Dallas have no zoning file yet.
- **Flood zones cover the ten markets only.** Outside those boxes the report says no flood map is loaded. Inside them, check FEMA's map for recent changes before buying.
- **Water areas are partly estimated.** About 4 in 10 water service boundaries are EPA's estimates, not the utility's own map, and the report marks them.
- **Gas pipelines are the big lines only.** EIA's map has interstate and intrastate transmission pipelines (2020). The local gas company's mains, and HIFLD's gas utility territories, are not in the app.
- **Industrial parcels cover two places so far.** New Jersey (tax class 4B, which doesn't say the use) and Allegheny County. Houston and the rest of Texas need manual downloads, and other counties are not loaded. The report shows acreage, address and use, not assessed values.
- **County jobs are by place of work.** BLS counts jobs where the employer is, and hides an industry in a county with only a few employers; the report says so. Connecticut now reports by planning region, so its counties have no row yet.
- **Prices are averages.** The industrial price is what a utility's industrial customers paid on average in 2025, not the tariff a new large load would get.
- **Site lists take most CSV layouts.** Columns named address (or street, city, state and zip) are looked up with the Census geocoder, and columns named lat and lon are used as they are. A file with no header works if each row starts with coordinates. Up to 200 rows are ranked, and rows outside the lower 48 or not found are listed at the end with the reason.
- **Some utility names are wrong.** The service territory map overlaps, and Pop Rocks picks the smallest territory under a site, which sometimes names a nearby city utility or co-op instead of the big utility (Garland near Dallas, for example). The price follows the same name.
- **Nothing here confirms capacity.** A site that looks strong still needs a utility load study, and the queue for large loads can take years.

## Build it yourself

Pop Rocks is a [Next.js](https://nextjs.org) app styled with [shadcn/ui](https://ui.shadcn.com) components and drawn with [MapLibre GL](https://maplibre.org), wrapped in [Electron](https://www.electronjs.org) for the Mac app.

```bash
npm install
npm run dev            # web version at http://localhost:3000
npm run desktop        # build and open the desktop window
npm run package:mac    # build dist/PopRocks-mac-arm64.zip and dist/PopRocks-mac-x64.zip
npm run package:dmg    # on a Mac: also wrap each app in a drag-to-Applications .dmg
```

The web version is a static export (`npm run build` writes `out/`), so it can be hosted on Vercel or any static host. Address search needs the desktop app, which passes the request along for the page.

To check your changes, run the tests and the type check. Both also run on every pull request.

```bash
npm test               # tests for scoring and best spots, in tests/
npx tsc --noEmit
```

### Signed releases

The Release workflow signs the Mac app with an Apple Developer ID and has Apple notarize it, so it opens with a double click and no Open Anyway step. It needs five repository secrets, added under **Settings > Secrets and variables > Actions**. Without them the workflow still builds the app, just unsigned, and says so in the run.

| Secret | What goes in it |
| --- | --- |
| `MAC_CERT_P12_BASE64` | Your Developer ID Application certificate and its private key, exported as a .p12 and base64 encoded |
| `MAC_CERT_PASSWORD` | The password you chose when exporting the .p12 |
| `APPLE_ID` | The email of the Apple Account in the developer team |
| `APPLE_APP_PASSWORD` | An app-specific password for that account, not its normal password |
| `APPLE_TEAM_ID` | The team's 10 character Team ID |

To make them, on a Mac with a paid [Apple Developer Program](https://developer.apple.com/programs/) membership:

1. In **Keychain Access**, choose **Keychain Access > Certificate Assistant > Request a Certificate From a Certificate Authority**. Enter your email and save the request to disk.
2. At [Certificates, Identifiers & Profiles](https://developer.apple.com/account/resources/certificates/add), add a **Developer ID Application** certificate from that request (pick G2 Sub-CA if it asks), then download it. Double click the download to add it to your keychain. Only the team's Account Holder can do this.
3. In Keychain Access under **My Certificates**, right click the **Developer ID Application** certificate and export it as a .p12 with a password. Run `base64 -i Certificates.p12 | pbcopy` and paste the result into `MAC_CERT_P12_BASE64`.
4. At [account.apple.com](https://account.apple.com), go to **Sign-In and Security > App-Specific Passwords** and generate one for `APPLE_APP_PASSWORD`.
5. Find the Team ID under **Membership details** on your [developer account](https://developer.apple.com/account) page.

Then run Release from the Actions tab. Notarizing takes a few extra minutes per file while Apple checks the app.

To sign a build on your own Mac instead, keep the certificate in your keychain and set the `APPLE_` secrets from the table as environment variables before `npm run package:dmg`.

### The site models (Python)

The models live in `python/` and use pandas, XGBoost, LightGBM, scikit-learn and SQLAlchemy (on a Mac, XGBoost and LightGBM need `brew install libomp`). Training data and run history go to SQLite by default, or to Postgres if you set `POP_ROCKS_DB`.

```bash
cd python
pip install -r requirements.txt
python build_training.py            # download the site lists and measure every site
python train.py --all               # benchmark and export all three models to public/data/
python backtest.py                  # blind test each shipped model on regions it never saw
streamlit run explorer.py           # explore the model and score any point
```

### Rebuilding the map data

`scripts/build_data.py` turns the raw public files into the compact files in `public/data`. See the top of that script for the inputs.

For power plants, run `python3 scripts/data/fetch.py eia860m` to download the newest EIA-860M month, then `python3 scripts/build_plants.py` to write `public/data/plants.json`. After that, run `python build_training.py --refresh` and `python train.py --all` in `python/` so the models see the same plants as the app. Do the same after rebuilding substations, rail or highways, which the models measure too.

Everything else starts with `python3 scripts/data/fetch.py all`, which downloads each public source into `data/raw/` (see [data/MANIFEST.md](data/MANIFEST.md) for each one and what failed last time). Install what the scripts need with `python3 -m pip install -r scripts/data/requirements.txt`, then run each layer's builder from the repo root:

| Script | Writes |
| --- | --- |
| `scripts/build_substations.py` | `public/data/substations.json` from OpenStreetMap plus line end estimates |
| `scripts/build_capacity.py` | `public/data/capacity.json` from each utility's `data/clean/load_capacity_<utility>.csv` |
| `scripts/build_utilities.py` | `public/data/utilities.json`, service territories with industrial prices |
| `scripts/build_queue.py` | `public/data/queue.json`, active queue MW per county |
| `scripts/build_zoning.py` | `public/data/zoning/`, one file per market, using `data/zoning_districts.csv` |
| `scripts/build_rail.py` | `public/data/rail.json`, freight lines in service and rail to truck terminals |
| `scripts/build_flood.py` | `public/data/flood/`, FEMA flood zones for each market in `lib/constants.ts` |
| `scripts/build_water.py` | `public/data/water/`, one file of water service areas per state |
| `scripts/build_brownfields.py` | `public/data/brownfields.json` |
| `scripts/build_highways.py` | `public/data/highways.json`, every interstate and freeway from the National Highway System |
| `scripts/build_gas.py` | `public/data/gas.json`, interstate and intrastate gas pipelines |
| `scripts/build_ports.py` | `public/data/ports.json`, the 150 principal ports and their areas |
| `scripts/build_labor.py` | `public/data/labor.json`, jobs and pay by county |
| `scripts/build_parcels.py` | `public/data/parcels.json`, industrial parcels in New Jersey and Allegheny County |

SCE's capacity is not in `fetch.py`: download the "ICA - Circuit Segments" shapefile from DRPEP, run `python tools/shrink_ica.py` to cut it down to CSVs in `python/raw/sce_ica/`, and `build_capacity.py` picks it up. Without it, the script reuses `data/clean/load_capacity_sce.csv`.

### Project layout

| Folder | What's in it |
| --- | --- |
| `app/`, `components/check/` | The quick check, the first screen (`quick-check.tsx`) |
| `app/map/`, `components/atlas/` | The full map: sidebar, site report and shortlist |
| `lib/` | The quick check's answer rules and best spots nearby (`answer.ts`), scoring, building type rules, site list ranking (`sitelist.ts`), each number's source and date (`sources.ts`), the site summary and data loading |
| `electron/` | The desktop wrapper, which serves the app locally and passes address searches to the geocoder |
| `python/` | Model training and the Streamlit explorer |
| `public/data/` | The compact map data and trained models the app loads |
| `tests/` | Tests for the scoring rules, best spots and site lists, run on a small made up grid |
| `public/sample-sites.csv` | A sample site list to try the ranking with |

## Contributing

Ideas and fixes are welcome. See [CONTRIBUTING.md](CONTRIBUTING.md) for how to run it locally and what makes a good change, and [CHANGELOG.md](CHANGELOG.md) for what changed in each version.

## Acknowledgments

Built with [Next.js](https://nextjs.org), [shadcn/ui](https://ui.shadcn.com), [MapLibre GL](https://maplibre.org), [Electron](https://www.electronjs.org), [XGBoost](https://xgboost.ai), [LightGBM](https://lightgbm.readthedocs.io) and [scikit-learn](https://scikit-learn.org), on public data from OpenStreetMap contributors, HIFLD, PNNL, EIA, Berkeley Lab, EPA, FEMA, BTS, FHWA, the Army Corps of Engineers, BLS, SCE, Con Edison, National Grid, the cities' zoning offices, New Jersey and Allegheny County, Natural Earth and the US Census Bureau.

## Why "Pop Rocks"?

The candy crackles when it hits power. So does good industrial land.

## License

MIT
