<div align="center">

<img src="brand/logo.svg" width="96" alt="Pop Rocks logo, a letter P folded from a solid block with one electric green side">

# Pop Rocks

**Find land that can power an automated factory.**

</div>

<p align="center"><img src="docs/blueprint.jpg" alt="A holographic blueprint of a battery cell plant outside Aurora, Colorado, with power flowing in from the grid, the roof and a battery"></p>

## The problem

Robots work day and night, so an automated factory is only as good as its power supply. Land usually gets picked first anyway. Then the utility has to study the load. One Midwest grid company, quoted by [Berkeley Lab](https://eta-publications.lbl.gov/sites/default/files/2026-06/lbnl_large_loads_speed_to_power_final_1.pdf), expects 6 to 18 months for that and 18 to 60 more if it has to extend a line. By the time anyone learns the site can't be powered, the site is already bought.

Pop Rocks turns that around and starts with the power. Say what the factory makes and how big it is, and it checks 9,000 open, flat pieces of land across the country against the real wires around each one. Then it shows your factory running there, hour by hour, on that grid.

It is a personal project, built to show how far public data, Python and three.js can go on a real problem in real estate and robotics.

## What it does

<p align="center"><img src="docs/map.jpg" alt="A map of the United States where every open site is a dot, greener where the grid can feed the plant, with the best ones ringed"></p>

- **Answers while you size the plant.** Every site is a dot on the map. Drag the slider or type a different load and each one rises or falls as the grid around it stops being enough.
- **Ranks land by power.** Every site gets a score out of 100, a plain answer (Likely yes, Possibly or Unlikely) and the reason behind it. Search the whole country, some states, or around a town, ZIP code or pair of coordinates.
- **Draws the blueprint.** Opening a site falls out of the daylight map into a hologram of the plant on its real ground, next to its real substations and lines. Power moves along each wire at the speed the simulation gives it. Where the grid can't feed the plant, the floor stays dark.
- **Runs the plant for a day.** Pick a month, play the day, and switch the roof solar or the battery off to see what the grid has to carry without them.
- **Checks any spot.** Click anywhere on the map and it is measured on the spot, the same way as the listed sites.
- **Tells you who to call.** Each report names the utility and the questions worth asking it, and copies out as plain text. Lists download as a CSV.

## How it works

```
public data ──> Python build scripts ──> data/app, data/sites.db
                                              │
                            FastAPI engine (poprocks/) on your computer
                                              │  JSON
                            three.js and React (web/) in the browser or the Mac app
```

**The power it needs.** Battery cell plants are sized from two real ones that have said what they need: Panasonic in De Soto, Kansas and BlueOval SK in Glendale, Kentucky. Together they come to 39 watts a square foot, so the 2,000,000 square foot plant the app opens with asks for 77 MW. Everything else comes from EIA's manufacturing survey, which has the electricity and the floor space of each industry. Dividing them gives kWh a square foot. The survey counts idle nights and weekends, so an automated plant is planned at twice that average, plus a fifth for the hottest day and motors starting up. A 1,000,000 square foot robot plant comes out at about 6 MW.

**Whether the grid can feed it.** Where a utility publishes its spare capacity, that number decides for loads up to 10 MW, and a bigger load gets a likely yes when the number covers it. Everywhere else a rule of thumb looks for a substation strong enough for the load and close enough to reach: 60 kV and up for 10 MW, 100 kV for 50 MW, 220 kV for 300 MW. A closer 138 kV substation can still earn a Possibly. Past 300 MW, nothing is ever a likely yes, because loads that big almost always need new transmission. The six long direct current lines, such as the Pacific Intertie, don't count, since a plant can't tap one.

**The score.** Power counts for 35 of the 100 points. Land, factory workers within 40 miles, and the power price count for 15 each. Freight and looking like factory land count for 10 each. The power part also asks whether there is a second substation to fall back on. If the land or the power fails outright, the score is cut in half, so nothing else can make up for it.

**The 9,000 sites.** `scripts/build_land.py` walks the land around every mapped substation of 60 kV and up in the lower 48 and looks for a square that satellites show as open, that the terrain shows as flat, that isn't a park, base, airport or reservation, and that nobody has built on since. `scripts/build_sites.py` measures each one and keeps the picture of its ground for the blueprint. The building is then slid and turned on its own land until it is clear of the real lines, rail and roads.

**The energy.** `poprocks/energy.py` runs 24 hours for each month of the year. Factory lines run flat out, and the building's cooling follows the weather. Sun and temperature are NASA's hourly averages for that spot, moved to local clock time. The battery shaves the highest hours and fills the lowest ones, and every hour has to balance.

## What is published and what is worked out

Every line in the app says where it came from, and anything Pop Rocks worked out itself is marked as an estimate.

| Published by someone else | Worked out by Pop Rocks |
| --- | --- |
| Lines, substations and their voltage, power plants | Whether the grid can likely feed the load |
| Spare capacity in five utility areas (parts of California, New York, Massachusetts and Rhode Island) | The power a plant needs, from the EIA survey |
| Each utility's average industrial price, or the state's where factories pick their own supplier | Hourly load, roof solar and battery |
| Land cover, height, freeways, rail, pipelines, jobs and pay | The score, and which land counts as open and flat |

It is a screen, not a utility study. A likely yes means the wires nearby are the kind that usually serve a load this size. Only the utility knows what is already promised to someone else. Pop Rocks doesn't know who owns a site or what they want for it, and its zoning and flood maps cover ten metro areas.

## Does the ranking hold up?

The "looks like factory land" part is a model trained on where 2,400 real American factories stand (EPA's facility list) against land they passed over. Three kinds of model were tested the hard way, by hiding one region of the country at a time and scoring it blind.

| Model | AUC on hidden regions | Worst region |
| --- | --- | --- |
| **XGBoost, the one that ships** | **0.878** | 0.822 (New England) |
| LightGBM | 0.877 | 0.815 (Mid-Atlantic) |
| Random forest | 0.876 | 0.816 (Mid-Atlantic) |
| Hand written rules | 0.691 | |

Asked for its ten best spots in each hidden region, 85 of 90 were real factories. Chance would get 22. What it leans on most is the distance to freight rail (44%), then the distance to a substation (28%). The rest is spread over ten smaller inputs, listed in `training/models/benchmark.json`.

This says the model knows what factory land looks like. It doesn't say a given site is for sale or can be powered, which is why it is only 10 points of the score.

## Run it

You need Python 3.11 or newer and Node 22.12 or newer.

```bash
git clone https://github.com/hkozloff4/pop-rocks.git
cd pop-rocks
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
npm install && npm run build
python -m poprocks --open
```

Everything stays on your computer. There is no account and no API key, and it works offline.

To change the web app, keep `python -m poprocks` running and start `npm run dev` beside it. The tests run with `pip install -r requirements-dev.txt` and `python -m pytest`.

### The Mac app

`npm run desktop` opens it in its own window. `npm run package:dmg` packs everything into a .dmg that needs neither Python nor Node. It builds for the kind of chip it runs on.

The [download on the releases page](https://github.com/hkozloff4/pop-rocks/releases) is still version 1.3, the older power map. This version hasn't been released yet.

An app you build yourself isn't registered with Apple, so the first time you open it your Mac says it can't verify it. To open it:

1. Press **Done** (not Move to Trash).
2. Open **System Settings**, then **Privacy & Security**, and scroll down to the Security section.
3. Next to the line about Pop Rocks being blocked, press **Open Anyway** and enter your Mac password.
4. Open Pop Rocks again and press **Open**. You only do this once.

If macOS still won't open it, run `xattr -cr "/Applications/Pop Rocks.app"` once in Terminal.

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

### Rebuilding the data

The app ships with its data, so this is only for refreshing it. [data/MANIFEST.md](data/MANIFEST.md) lists every source with its address, date and gaps.

```bash
pip install -r scripts/data/requirements.txt
python scripts/data/fetch.py --list       # grid, plants, prices, rail and the rest
python scripts/data/fetch_land.py         # land cover, terrain and land use, about 14 GB
python scripts/build_land.py              # finds open, flat land near substations
python scripts/build_sites.py             # measures it and writes data/sites.db
python scripts/build_map.py               # packs the map for three.js
```

The site model is trained in `training/`: `build_training.py` measures the real sites, `train.py --all` benchmarks and exports, and `backtest.py` runs the blind test.

## Where things live

| Folder | What's in it |
| --- | --- |
| `poprocks/` | The engine. Start with `power.py` (can the grid feed it), `energy.py` (the day) and `scout.py` (the ranking) |
| `web/src/three/` | The map, the blueprint and the move between them |
| `web/src/panel/` | The side panel and the controls under the blueprint |
| `scripts/` | Downloads, data builds and Mac packaging |
| `training/` | The site model, its benchmark and blind test |
| `tests/` | What has to stay true: hours that balance, answers that agree, plans that fit |
| `electron/` | The desktop window |

## Data

Substations are © [OpenStreetMap](https://www.openstreetmap.org/copyright) contributors and land use is from [Overture Maps](https://overturemaps.org/) (both ODbL). Transmission lines are HIFLD's. Power plants, prices and the manufacturing survey are EIA's. Land cover is [ESA WorldCover 2021](https://esa-worldcover.org/) (CC BY 4.0), terrain is from [Terrain Tiles](https://registry.opendata.aws/terrain-tiles/) on USGS data, and sun and temperature are [NASA POWER](https://power.larc.nasa.gov/)'s. Queues come from Berkeley Lab, rail, freeways and pipelines from the US Department of Transportation, jobs from BLS, flood zones from FEMA, and towns from GeoNames (CC BY 4.0). Spare capacity is from Southern California Edison, Con Edison, National Grid and Rhode Island Energy.

## Why "Pop Rocks"?

The candy crackles when it hits your tongue. A good site does the same when it hits power.

## License

MIT
