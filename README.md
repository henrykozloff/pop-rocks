<div align="center">

<img src="brand/logo.png" width="112" alt="Pop Rocks mascot, a grinning red popping candy crackling with electricity">

# Pop Rocks

**Find power-ready industrial land** on a live map of the US electric grid. Pick what you're building, let Pop Rocks pin the best spots,
then score any site and ask a local AI about what's nearby. It all runs on your Mac.

<a href="https://github.com/hkozloff4/pop-rocks/releases/latest/download/PopRocks-mac-arm64.dmg"><img src="https://img.shields.io/badge/Download_for_Mac-4B9CD3?style=for-the-badge&logo=apple&logoColor=white" alt="Download for Mac" height="40"></a>

macOS 12+ · Apple Silicon (an [Intel build](https://github.com/hkozloff4/pop-rocks/releases/latest/download/PopRocks-mac-x64.dmg) is also available) · Free and open source

<sub>If your Mac says it can't verify Pop Rocks the first time, press <b>Done</b>, then go to <b>System Settings &gt; Privacy &amp; Security</b>, press <b>Open Anyway</b> and open the app again. <a href="#getting-started">Details below</a>.</sub>

![MIT license](https://img.shields.io/badge/license-MIT-4fd1c5)
&nbsp;
![AI runs locally](https://img.shields.io/badge/AI-runs_locally-ff3d9a)
&nbsp;
![Lower 48 states](https://img.shields.io/badge/lower_48-states-ffc93d)
&nbsp;
![XGBoost](https://img.shields.io/badge/model-XGBoost-ff8a3d)
&nbsp;
![Next.js and shadcn](https://img.shields.io/badge/built_with-Next.js_%2B_shadcn-6b7a99)

</div>

<p align="center"><img src="docs/screenshot.jpg" alt="Pop Rocks pinning the five best fleet depot spots around Dallas Fort Worth"></p>

## Features

- **The whole grid on one map**: 92,000 transmission lines colored by voltage, 54,000 substations, 14,500 power plants and 1,600 planned ones from EIA's October 2026 list, highways and built up areas for the lower 48 states
- **Spare capacity in Southern California**: SCE's own capacity map, showing how many MW of new load each local line can take, for about 3,000 circuits across LA County and the Inland Empire
- **Pick what you're building**: Kitchen, Warehouse, Fleet depot, Factory or Heavy plant, each with the power it draws and the grid it needs
- **Best spots**: one button tests about 100 points across the current view and pins the top five for what you're building
- **Ask the local AI**: chat about the site, like "what's the closest big power plant?" or "what should I ask the utility?" A model on your Mac answers from the site's facts
- **Address search**: type a street address to jump to it and check it
- **Two trained site models**: XGBoost models trained on 1,492 real data center sites and 80 Amazon fulfillment centers say how a spot compares with the land around real sites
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

**2. Set up the local AI.** The first time Pop Rocks opens, a short setup walks you through it. It checks for [Ollama](https://ollama.com/download), the free app that runs AI models on your Mac, and downloads Llama 3.2 3B (about 2 GB) with one button. It only downloads once. You can skip this step and Pop Rocks will write site memos with its simpler built-in writer until you come back to it from the **Local AI** button at the bottom of the window.

<p align="center">
  <img src="docs/setup-welcome.jpg" width="49%" alt="Pop Rocks welcome screen">
  <img src="docs/setup-ai.jpg" width="49%" alt="Setting up Ollama and the local model">
</p>

**3. Pick what you're building and where.** Choose a building type and a market, then press **Find the best spots in view**. Pop Rocks flies to the market and pins its top five picks. Click any pin, or anywhere on the map, to open a site report.

**4. Read the site report.** It says what the grid there can support and how the site scores, then gives a short written description of the land with a chat box under it for questions. Below that are the substations, lines, plants and roads nearby.

<p align="center">
  <img src="docs/site-report.jpg" width="40%" alt="Site report">
</p>

## Building types

| Type | Power draw | What it needs from the grid | Example use |
| --- | --- | --- | --- |
| Kitchen | Under 1 MW | Local power and a short drive to customers | Robot run delivery kitchens |
| Warehouse | 1 to 5 MW | A substation within a few miles and a highway | Parts, spares and finished goods near customers |
| Fleet depot | 2 to 10 MW | A 69 kV+ substation close by, a highway and a city nearby | Charging and service hubs for delivery robots and self driving trucks |
| Factory | 10 to 50 MW | A 115 kV or stronger substation close by | Robot and component assembly lines |
| Heavy plant | 50 MW and up | A 230 kV+ substation or a 345 kV line next door | Large scale manufacturing or AI compute |

These are rules of thumb from typical loads. Inside SCE's area, Kitchen, Warehouse and Fleet depot also check SCE's spare capacity: a site whose nearby lines can't take the building's load drops from a good fit to possible. Only the utility can confirm real capacity.

## The local AI

Pop Rocks talks to [Ollama](https://ollama.com) on your Mac. Nothing you ask leaves the computer.

| Model | Size | Notes |
| --- | --- | --- |
| **Llama 3.2 3B** (default) | about 2 GB | Downloaded from the setup screen or the memo box |
| Any model already in Ollama | varies | Pop Rocks uses it if Llama 3.2 3B is missing, including Hugging Face GGUF models such as `hf.co/bartowski/Qwen2.5-3B-Instruct-GGUF:Q4_K_M` |

The model gets a plain list of facts about the site: nearby substations and lines with distance and direction, the largest and closest power plants within 50 miles, planned plants nearby, nearby cities and the scores. It is told to answer only from those facts and to say when the data does not cover something, like zoning or real land prices.

## What stays on your Mac

| Part | Where it runs |
| --- | --- |
| Map data, scores and site models | On your Mac, shipped inside the app |
| Site memos and chat | On your Mac, through Ollama |
| Shortlist | On your Mac, in the app's local storage |
| Address search | Sends only the address you type to the free [US Census Bureau Geocoder](https://geocoding.geo.census.gov/geocoder/) |
| Model download | One time, from Ollama's library |

There are no accounts, no analytics and no tracking.

## Preset markets

The sidebar opens on US cities where Atoms, the robotics company, lists offices or has announced work, based on its public company profile (October 2026): Los Angeles (headquarters), the SF Bay Area, Seattle, Dallas Fort Worth, Austin, Houston, Pittsburgh, Indianapolis, Miami and New York. You can search any city, county or address in the lower 48.

## How the scores work

**Power readiness (0 to 100)** is a transparent rule score:

| Part | Points | Full points when |
| --- | --- | --- |
| Substation distance | 25 | a substation is within 1 mile (none past 10 miles) |
| Substation voltage | 20 | the strongest substation within 5 miles is 345 kV or more |
| High voltage line | 30 | a 220 kV or higher line is within half a mile (none past 15 miles) |
| Nearby generation | 25 | 4,000 MW of operating plants sit inside the chosen radius (log scale) |

**Site model (0 to 100)** is the share of nearby land a spot beats. The model compares 1,492 real data center sites (power hungry buildings that had to find grid capacity) with 4,476 random points 3 to 25 miles from those sites and about 1,500 random points across the country. It uses nine measurements: substation distance, voltage and count within 5 miles, distance to 220 kV and 345 kV lines, generation within 25 miles, highway distance, distance to a city of 100,000 or more, and whether the spot is in a built up area. Each measurement is held to a sensible direction (closer to the grid never hurts).

Tested on whole states it never saw, the data center model separates real sites from other land better than the rule score:

| Test | Site model AUC | Rule score AUC |
| --- | --- | --- |
| Real sites vs all background land | 0.84 | 0.75 |
| Real sites vs land 3 to 25 miles away | 0.80 | 0.69 |

**Warehouse model (0 to 100)** works the same way, trained on 80 Amazon fulfillment centers in 44 states (a public list of Amazon's published addresses, geocoded around 2014) against 240 nearby points and 80 random ones. The app uses it for kitchens, warehouses and fleet depots, and uses the data center model for factories and heavy plants. On held-out states it scores AUC 0.81 against 0.75 for the rule score. It is small, so treat it as a second opinion.

These scores are screening tools built from public data. They do not confirm available capacity, which needs a utility load study, and they do not cover zoning, parcels or price.

## Data sources

| Layer | Source | As of |
| --- | --- | --- |
| Transmission lines | HIFLD Electric Power Transmission Lines (US Dept. of Homeland Security), via a [public per-state GeoJSON copy](https://github.com/aveechahal/804hacks/tree/main/public/data/regions) | HIFLD release used in that copy |
| Substations | Estimated by Pop Rocks: points where transmission line ends meet within about 400 m, with the highest and lowest voltage of those lines | Built from the lines above |
| Power plants | [EIA-860M](https://www.eia.gov/electricity/data/eia860m/), EIA's monthly list of every US generator of 1 MW and up. Operating plants, plus planned ones with their expected online month and construction stage. Generators are summed into one dot per plant and fuel | October 2026 data, released November 24, 2026 |
| Data center sites (model training) | [ATLAS data center map](https://github.com/Ringmast4r/Global-Data-Center-Map) `datacenters.geojson`, exact coordinates only | Downloaded December 2026 |
| Warehouse sites (model training) | [Amazon distribution center locations](https://gist.github.com/alexwoolford/13c12ab92d8d63cb225e), lower 48 only, kept where the point matches the address's state | Gist from about 2014, saved as `python/data/amazon_fc_us.csv` |
| Spare capacity (SCE area) | SCE Integration Capacity Analysis, circuit segments, from SCE's [DRPEP](https://drpep.sce.com/drpep/) portal. Pop Rocks uses the load capacity column, grouped into cells about 300 m wide per circuit | June 2026 refresh |
| Highways, urban areas, cities | [Natural Earth](https://github.com/nvkelso/natural-earth-vector) 1:10m | v5 |
| States and counties | US Census boundaries via [us-atlas](https://github.com/topojson/us-atlas) | 2017 |
| Address search | [US Census Bureau Geocoder](https://geocoding.geo.census.gov/geocoder/), looked up live when you search an address | Live |

## Good to know

- **Substations are estimated.** Public substation data is not free to redistribute, so Pop Rocks marks a substation wherever transmission lines end together. Most real substations show up, but voltages and locations are approximate.
- **Power plants are utility scale only.** EIA lists generators of 1 MW and up, so rooftop solar and small backup units are left out. Planned plants are what owners report to EIA. Proposed ones often slip or get canceled, so the site report says how much of the planned power is already under construction.
- **No distribution lines.** Free data covers transmission (69 kV and up) only, so small loads are judged by distance to the nearest substation.
- **Spare capacity covers SCE only.** That is most of LA County and the Inland Empire. The City of LA (LADWP) and the rest of the country have no public line by line capacity map in the app yet. SCE says its numbers are for information only and change monthly. Field names in SCE's download are cut short, so the load column is Pop Rocks' reading of them.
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

The web version is a static export (`npm run build` writes `out/`), so it can be hosted on Vercel or any static host. Address search and the local AI need the desktop app, which passes those requests along for the page.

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

The models live in `python/` and use pandas, XGBoost, scikit-learn and SQLAlchemy. Training data and run history go to SQLite by default, or to Postgres if you set `POP_ROCKS_DB`.

```bash
cd python
pip install -r requirements.txt
python build_training.py            # download the site lists and measure every site
python train.py                     # data center model -> public/data/model.json
python train.py --target warehouse  # warehouse model -> public/data/warehouse_model.json
streamlit run explorer.py           # explore the model and score any point
```

### Rebuilding the map data

`scripts/build_data.py` turns the raw public files into the compact files in `public/data`. See the top of that script for the inputs.

For power plants, run `python3 scripts/data/fetch.py eia860m` to download the newest EIA-860M month, then `python3 scripts/build_plants.py` to write `public/data/plants.json`. After that, run `python build_training.py --refresh` and both `train.py` commands in `python/` so the models see the same plants as the app.

For spare capacity, download SCE's "ICA - Circuit Segments" shapefile from DRPEP, run `python tools/shrink_ica.py` to cut it down to CSVs in `python/raw/sce_ica/`, then `python scripts/build_capacity.py` to write `public/data/capacity.json`.

### Project layout

| Folder | What's in it |
| --- | --- |
| `app/`, `components/atlas/` | The app's screens: map, sidebar, site report, setup and shortlist |
| `lib/` | Scoring, building type rules, best spots, the AI prompts and data loading |
| `electron/` | The desktop wrapper, which serves the app locally and passes requests to Ollama and the geocoder |
| `python/` | Model training and the Streamlit explorer |
| `public/data/` | The compact map data and trained models the app loads |
| `tests/` | Tests for the scoring rules and best spots, run on a small made up grid |

## Contributing

Ideas and fixes are welcome. See [CONTRIBUTING.md](CONTRIBUTING.md) for how to run it locally and what makes a good change, and [CHANGELOG.md](CHANGELOG.md) for what changed in each version.

## Acknowledgments

Built with [Next.js](https://nextjs.org), [shadcn/ui](https://ui.shadcn.com), [MapLibre GL](https://maplibre.org), [Electron](https://www.electronjs.org), [XGBoost](https://xgboost.ai) and [Ollama](https://ollama.com), on public data from HIFLD, EIA, SCE, Natural Earth and the US Census Bureau.

## Why "Pop Rocks"?

The candy crackles when it hits power. So does good industrial land.

## License

MIT
