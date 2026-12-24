<div align="center">

<img src="brand/logo.svg" width="96" alt="Pop Rocks logo, a white letter P folded from a solid block with one green side">

# Pop Rocks

**Can the grid power it?** Type any US town, address or ZIP code, say what you want to power, and Pop Rocks answers from
Likely yes to Unlikely. It works for a street of new homes and for a 300 MW data center. Under the answer is the reason, who to
call and what to ask them, and better spots nearby. It all runs on your Mac.

<a href="https://github.com/hkozloff4/pop-rocks/releases/latest/download/PopRocks-mac-arm64.dmg"><img src="https://img.shields.io/badge/Download_for_Mac-4B9CD3?style=for-the-badge&logo=apple&logoColor=white" alt="Download for Mac" height="40"></a>

macOS 12 or later on Apple Silicon. There is an [Intel build](https://github.com/hkozloff4/pop-rocks/releases/latest/download/PopRocks-mac-x64.dmg) too. Free and open source.

<sub>If your Mac says it can't verify Pop Rocks the first time, press <b>Done</b>, then go to <b>System Settings &gt; Privacy &amp; Security</b>, press <b>Open Anyway</b> and open the app again. <a href="#getting-started">Details below</a>.</sub>

![MIT license](https://img.shields.io/badge/license-MIT-4fd1c5)
&nbsp;
![Runs offline](https://img.shields.io/badge/runs-offline-ff3d9a)
&nbsp;
![Lower 48 states](https://img.shields.io/badge/lower_48-states-ffc93d)
&nbsp;
![Site models](https://img.shields.io/badge/models-XGBoost_%7C_LightGBM_%7C_random_forest-ff8a3d)
&nbsp;
![Next.js and MapLibre](https://img.shields.io/badge/built_with-Next.js_%2B_MapLibre-6b7a99)

</div>

<p align="center"><img src="docs/screenshot.jpg" alt="Pop Rocks answering Likely yes for 60 electric trucks in Ontario, California, from the utility's own capacity map"></p>

## Who it's for

Power is now one of the first things that can sink a project, and the facts are scattered across dozens of utility maps in
different formats. Pop Rocks is for anyone who needs a quick, honest first read before paying for a study or signing for land:

- **People building homes** or putting in EV chargers, who want to know if the grid close by is up to it
- **Fleets** planning a depot for electric trucks or buses
- **Brokers, site selectors and manufacturers** comparing land for a warehouse or a factory
- **Data center developers** looking for strong substations and big lines

It answers how much new load the grid can carry. It doesn't measure how much power the grid can accept, so it isn't built for
solar or battery projects that want to sell power.

## How it answers

- **The utility's own numbers first.** Where the utility publishes spare capacity (SCE, Con Edison, National Grid and Rhode Island Energy so far), its map decides loads up to 10 MW. Enough spare MW on a line within half a mile means Likely yes
- **A rule of thumb everywhere else.** Bigger loads, and places where nothing is published, are judged by the voltage and distance of the substations and lines nearby. The answer says so right under it

Everything is written straight from public data by plain rules. No AI model writes the text, so nothing is made up, and every
number shows its source and date.

## What you can do with it

- **Check a place.** Search for any town of 1,000 people or more, a ZIP code, a county, a street address or coordinates, or click the map
- **Say it your way.** Count homes, chargers, trucks or square feet, and Pop Rocks turns it into megawatts and shows where the number comes from. Type your own MW if you know it
- **See every use at once.** All six show their own answer for the spot, so you can tell what the land is good for
- **Know who to call.** The utility that serves the site, under the name on the bill, with questions about your load that name the real substation or line
- **Find somewhere better.** The three best spots within 8 miles, or the 20 best in whatever part of the map you're looking at, saved as a CSV if you like
- **Rank your own sites.** Save them as you go or drop in a spreadsheet of up to 200 addresses. The list re-ranks when you change what you want to power
- **Dig in when you want to.** Folds under the answer cover the grid, zoning, flood zone, water, roads, rail, ports, jobs and how the site was scored. Copy the whole report as text, or print it

<p align="center">
  <img src="docs/best-spots.jpg" alt="The 20 best spots for a 13 MW factory around Dallas, numbered on the map and listed in the panel">
</p>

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

**2. Ask about a place.** Type it, press Return, and pick what you want to power. Change the size if the starting one isn't yours. The answer comes first, and everything behind it is further down the same panel.

**3. Look around.** Turn on more under **Map layers**: power plants, freight rail, gas pipelines, zoning, flood zones and more. The app remembers the sites you save.

## How much power things need

| Use | Starts at | How it's sized |
| --- | --- | --- |
| Homes | 250 homes, 1 MW | 4 kW a home at the busiest hour, from [ERCOT](https://www.ercot.com/files/docs/2022/02/08/ERCOT_Fact_Sheet.pdf)'s count of 250 homes to a megawatt |
| EV charging | 8 fast chargers, 1.2 MW | 150 kW a charger, the federal minimum for highway fast charging ([23 CFR 680.106](https://www.law.cornell.edu/cfr/text/23/680.106)) |
| Warehouse | 500,000 square feet, 1 MW | 2 watts a square foot, from the average in [EIA's CBECS 2018](https://www.eia.gov/consumption/commercial/data/2018/ce/pdf/c14.pdf) with peak taken as three times average |
| Truck depot | 60 electric trucks, 6 MW | 100 kW a truck, the overnight rate in [NREL's depot study](https://www.osti.gov/biblio/1807669) |
| Factory | 1,000,000 square feet, 13 MW | 13 watts a square foot, from [EIA's MECS 2022](https://www.eia.gov/consumption/manufacturing/data/2022/) with peak taken as one and a half times average |
| Data center | 100 MW | Planned in MW, so you type it |

The step from average to peak is Pop Rocks' own assumption. Cold storage, metals, chemicals and chips need far more than these.

What each size needs nearby for a Likely yes, where no utility numbers are published:

| Load | Likely yes when |
| --- | --- |
| Up to 5 MW | any substation is within 4 miles |
| 5 to 10 MW | a 60 kV or stronger substation is within 3 miles |
| 10 to 50 MW | a 100 kV or stronger substation is within 3 miles |
| 50 to 300 MW | a 220 kV substation or a 345 kV line is within 2 miles, with 1,000 MW of power plants within 25 miles |
| Over 300 MW | never. Even next to the biggest lines it takes new transmission, so the best answer is Possibly |

The full rules are in [`lib/answer.ts`](lib/answer.ts).

## What stays on your Mac

| Part | Where it runs |
| --- | --- |
| Map data, place search, scores and site models | On your Mac, shipped inside the app |
| Answers and site summaries | On your Mac, written from the report's numbers |
| The sites you save | On your Mac, in the app's local storage |
| Street addresses | Sends only the address you type to the free [US Census Bureau Geocoder](https://geocoding.geo.census.gov/geocoder/) |

There are no accounts, no analytics and no tracking.

## Where it knows more

The grid, plants, utilities, prices and site models cover all of the lower 48. City zoning and FEMA flood zones cover ten metro areas so far: Los Angeles, the SF Bay Area, Seattle, Dallas Fort Worth, Austin, Houston, Pittsburgh, Indianapolis, Miami and New York. Everywhere else the report says there is no map loaded instead of guessing.

## How the scores work

**The grid score (0 to 100)**, the ring beside the answer, adds up four things you can check yourself. It shows how strong the grid is, not how much of it is free:

| Part | Points | Full points when |
| --- | --- | --- |
| Substation distance | 25 | a substation is within 1 mile (none past 10 miles) |
| Substation voltage | 20 | the strongest substation within 5 miles is 345 kV or more |
| High voltage line | 30 | a 220 kV or higher line is within half a mile (none past 15 miles) |
| Nearby generation | 25 | 4,000 MW of operating plants sit within 25 miles (log scale) |

**Site models (0 to 100)** say what share of nearby land a spot beats. There are three. They break ties between spots with the same answer, and homes and EV charging don't use one:

| Model | Used for | Trained on |
| --- | --- | --- |
| Warehouse and depot | Warehouse, Truck depot | 2,253 warehouses and truck terminals from the EPA Facility Registry (NAICS 493 and 484), at most 50 per state |
| Factory | Factory | 2,400 factories from the EPA Facility Registry (NAICS 31 to 33), at most 50 per state |
| Data center | Data center | 1,492 real data center sites with exact coordinates |

Each model compares its real sites with three times as many random points 3 to 25 miles from them, plus as many points spread across the country, all in 48 states and DC. It uses twelve measurements: substation distance, the strongest substation voltage and the number of substations within 5 miles, distance to 220 kV and 345 kV lines, generation within 25 miles, distance to the nearest interstate or freeway, distance to a city of 100,000 or more, whether the spot is in a built up area, the county's interconnection queue, the utility's industrial power price, and distance to freight rail. Grid measurements are held to a sensible direction (a closer substation never lowers the score). Queue, price and rail can go either way, and the warehouse and factory models are also free on generation and the high voltage backbone, which those buildings don't need.

Every model is benchmarked three ways on the same measurements: XGBoost, LightGBM and a random forest, all with the same direction rules. Each one is trained on eight Census divisions and tested on the ninth, nine times over, so the score is always on a part of the country the model never saw. The app ships the best one (highest held-out AUC, then the closer test against nearby land):

| Model | XGBoost | LightGBM | Random forest | Rule score | Shipped |
| --- | --- | --- | --- | --- | --- |
| Warehouse and depot | **0.876** (0.855) | 0.876 (0.854) | 0.874 (0.849) | 0.704 (0.646) | XGBoost |
| Factory | **0.878** (0.859) | 0.877 (0.858) | 0.876 (0.855) | 0.691 (0.636) | XGBoost |
| Data center | 0.865 (0.830) | 0.864 (0.829) | **0.865** (0.831) | 0.752 (0.688) | Random forest |

Held-out AUC against all background land, with real sites against land 3 to 25 miles away in brackets. The weakest single region scores 0.837 (warehouse), 0.822 (factory) and 0.810 (data center). All three models beat the rule score by a wide margin, and the three algorithms are within about 0.01 of each other, so the choice between them matters much less than the data.

What each model leans on (share of the shipped model's gain or impurity decrease):

| Measurement | Warehouse and depot | Factory | Data center |
| --- | --- | --- | --- |
| Freight rail distance | 43% | 44% | 14% |
| Substation distance | 23% | 29% | 41% |
| Freeway distance | 15% | 5% | 18% |
| Substations within 5 miles | 4% | 6% | 11% |
| Generation within 25 miles | 5% | 5% | 0% |
| Industrial power price | 2% | 4% | 6% |
| Queue in the county | 2% | 2% | 6% |
| Everything else | 6% | 7% | 5% |

Rail is the strongest sign of a real warehouse or factory: the median one sits 0.4 miles from track, against about 3 miles for the land around it. Freeways come next for warehouses and data centers: the median warehouse is 0.9 miles from an interstate or freeway and the median data center 0.7 miles, against 3.9 miles for the land around them. Part of that is history (industrial land grew up along rail lines), so read a high score as "this looks like where industry already is", not as a promise of rail service.

### Does the ranking work?

`python/backtest.py` tests the models the way a site team uses the app: in a market they have never seen. For each of the nine Census divisions, it trains the shipped model on the other eight, then has it rank the hidden division's real sites among the land 3 to 25 miles around them. If its top 10 picks in a region were random, about 2 or 3 would be real sites.

| Model | Real sites among its top 10 picks, 9 regions | By chance | Real site rated above nearby land | Real sites in the top fifth |
| --- | --- | --- | --- | --- |
| Factory (XGBoost) | **85 of 90** | about 22 | 86 times in 100 | 77% of 2,400 |
| Warehouse and depot (XGBoost) | **79 of 90** | about 22 | 85 times in 100 | 77% of 2,253 |
| Data center (random forest) | **69 of 90** | about 22 | 83 times in 100 | 69% of 1,492 |

The test splits by region, not by year. The public site lists carry no opening dates, and today's grid was partly built to serve the sites already there, so a split by year would flatter the model. The app shows the result under **How this was scored** in each report.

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
| Which utility serves a site | The service areas overlap, so [`scripts/build_serving.py`](scripts/build_serving.py) settles it with who owns the substations around the site (OpenStreetMap operators) and the utilities' own capacity maps | December 2026 |
| Industrial power price | [EIA-861](https://www.eia.gov/electricity/data/eia861/) sales to ultimate customers: industrial revenue over industrial MWh for each utility in each state, or the state average where the utility only delivers power | 2025 |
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
| Towns and ZIP codes | [GeoNames](https://www.geonames.org/) (CC BY 4.0), by way of the npm packages `all-the-cities` and `zipcodes` | 2020 and 2018 copies |
| Urban areas, big cities | [Natural Earth](https://github.com/nvkelso/natural-earth-vector) 1:10m | v5 |
| States and counties | US Census boundaries via [us-atlas](https://github.com/topojson/us-atlas) | 2017 |
| Address search | [US Census Bureau Geocoder](https://geocoding.geo.census.gov/geocoder/), looked up live when you search an address | Live |

## Good to know

- **Some substations are estimated.** Most come from OpenStreetMap, which is volunteer mapped and good near cities. Where it has nothing within a mile, Pop Rocks marks an estimated substation where 69 kV+ lines end together, and says so in the report.
- **Power plants are utility scale only.** EIA lists generators of 1 MW and up, so rooftop solar and small backup units are left out. Planned plants are what owners report to EIA. Proposed ones often slip or get canceled, so the site report says how much of the planned power is already under construction.
- **No distribution lines.** Free data covers transmission (69 kV and up) only, so small loads are judged by distance to the nearest substation.
- **Spare capacity covers five utilities.** SCE, Con Edison, National Grid in upstate New York and Massachusetts, and Rhode Island Energy. PG&E and SDG&E publish it behind a free account, and the utilities in Texas, Georgia, Florida, Pittsburgh and Indianapolis publish no free load map, so the report says so instead of guessing. Utilities say their numbers are for information only and change often.
- **Zoning readings are not yet checked.** What each district allows comes from the district's name and type, not a line by line read of each city's use tables, and the report says so. Suburbs outside the ten metros and the City of Dallas have no zoning file yet.
- **Flood zones cover the ten metros only.** Outside them the report says no flood map is loaded. Inside them, check FEMA's map for recent changes before buying.
- **Water areas are partly estimated.** About 4 in 10 water service boundaries are EPA's estimates, not the utility's own map, and the report marks them.
- **Gas pipelines are the big lines only.** EIA's map has interstate and intrastate transmission pipelines (2020). The local gas company's mains, and HIFLD's gas utility territories, are not in the app.
- **Industrial parcels cover two places so far.** New Jersey (tax class 4B, which doesn't say the use) and Allegheny County. Houston and the rest of Texas need manual downloads, and other counties are not loaded. The report shows acreage, address and use, not assessed values.
- **County jobs are by place of work.** BLS counts jobs where the employer is, and hides an industry in a county with only a few employers; the report says so. Connecticut now reports by planning region, so its counties have no row yet.
- **Prices are averages.** The industrial price is what a utility's industrial customers in that state paid on average in 2025, not the tariff a new large load would get. Homes pay a different rate, so the price is left out for them.
- **Towns come from a 2020 copy.** Populations are a few years old. They only decide which names show first.
- **Site lists take most spreadsheet layouts.** Save yours as a CSV. Columns named address (or street, city, state and zip) are looked up with the Census geocoder, and columns named lat and lon are used as they are. A file with no header works if each row starts with coordinates. Up to 200 rows are ranked, and rows outside the lower 48 or not found are listed at the end with the reason.
- **The utility is a best guess where territories overlap.** Hiding each of 9,120 substations in turn and asking who serves that spot, Pop Rocks names its owner 87% of the time, and 94% when it says it's sure. When it isn't, it says "most likely" and names the other one too.
- **Nothing here confirms capacity.** A site that looks strong still needs a utility load study, and the queue for large loads can take years.

## Build it yourself

Pop Rocks is a [Next.js](https://nextjs.org) app with a [MapLibre GL](https://maplibre.org) map, wrapped in [Electron](https://www.electronjs.org) for the Mac app.

```bash
npm install
npm run dev            # web version at http://localhost:3000
npm run desktop        # build and open the desktop window
npm run package:mac    # build dist/PopRocks-mac-arm64.zip and dist/PopRocks-mac-x64.zip
npm run package:dmg    # on a Mac: also wrap each app in a drag-to-Applications .dmg
```

The web version is a static export (`npm run build` writes `out/`), so it can be hosted on Vercel or any static host. Street addresses need the desktop app, which passes the request along for the page. Towns, ZIP codes and the rest work anywhere.

To check your changes, run the tests and the type check. Both also run on every pull request.

```bash
npm test               # the answer rules, search, scoring and 18 real cities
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
| `scripts/build_serving.py` | `public/data/serving.json`, which utility serves each spot and its price by state. Add `--check` for the hidden test |
| `scripts/build_towns.mjs` | `public/data/towns.json` and `zips.json`, the place search |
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
| `app/`, `components/app/` | The one page, and what it remembers between visits |
| `components/map/` | The map: the table of layers (`layers.ts`), how each is drawn (`style.ts`) and the hover card |
| `components/panel/` | The panel, one file per part: place, uses, answer, spots, sites, details and layers |
| `lib/` | The answer rules (`answer.ts`), the uses and their sizes (`uses.ts`), place search (`places.ts`), the site report (`score.ts`), best spots (`spots.ts`), your own sites (`sitelist.ts`), the written report (`summary.ts`) and one file per kind of data |
| `electron/` | The desktop wrapper, which serves the app locally and passes address searches to the geocoder |
| `python/` | Model training and the Streamlit explorer |
| `public/data/` | The compact map data and trained models the app loads |
| `tests/` | Tests on a small made up grid, plus one file that checks real cities against the real data |
| `public/sample-sites.csv` | A sample site list to try the ranking with |

## Contributing

Ideas and fixes are welcome. See [CONTRIBUTING.md](CONTRIBUTING.md) for how to run it locally and what makes a good change, and [CHANGELOG.md](CHANGELOG.md) for what changed in each version.

## Acknowledgments

Built with [Next.js](https://nextjs.org), [MapLibre GL](https://maplibre.org), [Electron](https://www.electronjs.org), [XGBoost](https://xgboost.ai), [LightGBM](https://lightgbm.readthedocs.io) and [scikit-learn](https://scikit-learn.org), on public data from OpenStreetMap contributors, HIFLD, PNNL, EIA, Berkeley Lab, EPA, FEMA, BTS, FHWA, the Army Corps of Engineers, BLS, GeoNames, SCE, Con Edison, National Grid, the cities' zoning offices, New Jersey and Allegheny County, Natural Earth and the US Census Bureau.

## Why "Pop Rocks"?

The candy crackles when it hits power. So does a good site.

## License

MIT
