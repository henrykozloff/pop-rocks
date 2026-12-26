<div align="center">

<img src="brand/logo.svg" width="96" alt="Pop Rocks logo, a letter P folded from a solid block with one electric green side">

# Pop Rocks

**How much automation can this building power?**

<a href="https://github.com/henrykozloff/pop-rocks/releases/latest/download/PopRocks-mac-arm64.dmg"><img src="docs/download-mac.svg" alt="Download now for Mac"></a>&nbsp;&nbsp;<a href="https://github.com/henrykozloff/pop-rocks/releases/latest/download/PopRocks-windows-x64.exe"><img src="docs/download-windows.svg" alt="Download now for Windows"></a>

The Mac button is for Apple chips, M1 or newer. An older Mac with an Intel chip needs [this one](https://github.com/henrykozloff/pop-rocks/releases/latest/download/PopRocks-mac-x64.dmg).

</div>

<p align="center"><img src="docs/blueprint.jpg" alt="A holographic blueprint of a real building in Ontario, California. The floor its own service can run glows green, what a roof of solar and a battery add glows amber, and the rest is gray pencil"></p>

## The problem

Most warehouses were wired for lights and forklifts. Robots, test benches and ovens need far more, and a listing rarely says whether the building can carry them. Finding out usually means calling the landlord, then an electrician, then the utility, often after the lease is already on the table.

Pop Rocks gives a first answer in seconds. Type an address or click a building on the map, pick what you want to run inside, and it shows how much of the floor the building's power can run. If it falls short, it shows what would power the rest.

It is a personal project, built to show how far public data, Python and three.js can go on a real problem in real estate and robotics.

## Get it

| Your computer | Download |
| --- | --- |
| Mac with an Apple chip (M1 or newer) | [PopRocks-mac-arm64.dmg](https://github.com/henrykozloff/pop-rocks/releases/latest/download/PopRocks-mac-arm64.dmg) |
| Mac with an Intel chip | [PopRocks-mac-x64.dmg](https://github.com/henrykozloff/pop-rocks/releases/latest/download/PopRocks-mac-x64.dmg) |
| Windows 10 or 11 | [PopRocks-windows-x64.exe](https://github.com/henrykozloff/pop-rocks/releases/latest/download/PopRocks-windows-x64.exe) |

**On a Mac,** open the file, drag Pop Rocks into Applications and open it from there. It needs macOS 14 or later. The apple menu, then About This Mac, says which chip you have. The downloads are signed and checked by Apple, so they open with a double click, and the first time takes a minute or two.

**On Windows,** open the file and it installs itself, without questions or an administrator, and puts Pop Rocks in the Start menu and on the desktop. This one isn't signed, so Windows warns about it:

1. Your browser may say it isn't commonly downloaded. Choose **Keep**, and **Keep anyway** if it asks again.
2. Windows then says it protected your PC. Press **More info**, then **Run anyway**. You only do this once.

A PC with Smart App Control turned on blocks every app it doesn't know and has no button to open it anyway. There, [run it from the code](#run-it-from-the-code) instead.

Everything stays on your computer. There is no account and no API key, and it works offline.

## What it does

<p align="center"><img src="docs/map.jpg" alt="A map of the United States with a column for every square of big-building floor, green for the share that could run robots as it stands"></p>

- **Starts from a real building.** The map holds 219,145 American buildings of 50,000 square feet and up, 30 billion square feet in all, with their true outlines. Zoom from a skyline of the whole country down to the walls of one warehouse.
- **Answers in share of the floor.** Ten kinds of automation, from a robot warehouse to a chip plant. Each one gets a plain number: all of the floor, 48% of it, none of it.
- **Draws the blueprint.** The building rises as a hologram on its own outline, beside its real neighbors. Light is power: the floor glows as far as the building's service reaches, and everything past that is drawn in gray pencil. One line comes in through a meter that says how much of the service is in use, runs along the wall and branches to each part of the floor, thicker where it carries more. Point at a part to see what it draws. While the amps are a guess, two dashed arcs show how far half or twice as many would reach.
- **Shows what would power the rest.** Switch on a roof of solar and a battery and the floor they add lights up in amber, hour by hour, through any month. Or see what service to ask the utility for, and whether the grid outside looks able to bring it.
- **Says how long that takes.** A line of years shows how long a roof with a battery, or a bigger service, has taken others, from what utilities and national labs publish. Flip on the new service and the whole blueprint lights up, new transformers included.
- **Works back from a date.** Say which month the client has to be running, and every answer says what to count on by then, and the last month it still makes sense to ask the utility for more. Searches, pasted lists and the saved comparison all rank by it.
- **Uses the real number where there is one.** 6,516 of the buildings have a public record of their own power, and each page names it and links to it. 307 start from the electrical service on their own city permit, 113 from the one on their own listing, and 5,389 show what their meter counted in a year. On 184 it knows the power a utility or New York State promised someone there, and on 388 the solar that is already on the roof. That is still only 3 in every 100 buildings, because nobody has to publish this, so the rest start from a guess that says it is one.
- **Remembers what you learn.** The real amps are on a flyer, in a broker's list or on the plate you read on site. One press keeps them, and from then on every search, ranking and blueprint starts from your number, with the day you noted it. They stay on your computer, and they download as a list that a colleague can open and keep in theirs.
- **Says what the power is made from.** Gas, solar, water or the atom: each report shows what the power plants in that part of the grid ran on over the newest full year EPA has added up, and the blueprint says it on the line coming in from the street.
- **Checks its guess in front of you.** Beside its own guess, each building shows up to four real listings closest in size, with the amps they state and a link to each page, though brokers take pages down once a building is leased.
- **Points next door.** When a building falls short, it lists ones about the same size within 15 miles where the grid has more to give, and shows how much of each floor would run.
- **Finds buildings for a need.** Type a town or a state instead of an address, then how many square feet your client wants to automate. It lists the 24 best fits, each with its roof height, its use and whether it likely runs all of the need, only just would, or would if the lease promises more than an even share of the power. The map rings say the same. When no single building could do it, it says how many smaller ones would. One press leaves only the buildings whose power isn't a guess. The list downloads as a spreadsheet.
- **Takes the client's own words.** Paste the email where a client says what they need, or type it in one line like "200k SF near Phoenix, 4,000 amps". Pop Rocks reads the size, the power, the month, the place and what they would run, and fills in the search. It says what the message left out, and nothing leaves your computer.
- **Goes by the power they ask for.** Many clients name a number, like 4,000 amps or 3 MW. Type it in and every answer is about that number and not an estimate from the floor: which buildings likely have it, how far short the others fall and what to ask the utility for. The letters say it the way the client did, like 1,200 amps at 208 volts.
- **Ranks a broker's own list.** Paste the buildings that are available, straight out of a spreadsheet or an email, or open the Excel file. Pop Rocks finds each one on the map, uses the amps the list gives, says when the list and the roof disagree on the size, and puts the easiest to automate first. Suites get their share of the building's amps, or their own when the list gives them. Say how many square feet the client needs, and every bigger building is asked for just that part. Buildings without an address can go by their name or the one Pop Rocks gives them, and its own spreadsheets open here too, so you can cut rows from one and bring it back. Every row says how it was found, and one that isn't on the map still gets an answer from its size and its town. It downloads as a spreadsheet with your own columns, the answers beside them and the easiest building on top.
- **Reads a listing.** Paste a broker's listing into the address box. It picks out the address and the electrical service, opens that building and uses its real amps in place of the guess. If the map has no address for it, it offers the buildings in that town that match the listed size. An email about several buildings, or a flyer with several suites, opens as a ranked list, so each one keeps its own numbers. The text never leaves your computer.
- **Opens a broker's flyer.** Drop the PDF anywhere on the window, or open it from the first page. Pop Rocks finds the building in it, leaves out the broker's own office, and starts from the amps the flyer states. Drop a stack of flyers and they become one ranked list, and so does a brochure or an availability report with a whole table of buildings. It reads the words in a file and not the pictures, so a scan says that it is one. The file is read on your computer and kept nowhere.
- **Fits the lease.** Taking 100,000 of its 580,000 square feet? Type that in, and the blueprint shows your end of the building with the rest of it standing beside you.
- **Goes to a client.** The report prints as a clean document with the blueprint on top, and the blueprint saves as a picture with the answer written on it, ready for an email or a slide.
- **Compares a shortlist.** Save the buildings a client is weighing and read them against each other, all running the same thing, easiest to power first. Write down what the owner or the broker said about each one, and it stays with the building. The whole comparison copies out as text for an email, and downloads as a spreadsheet with your notes and the owners in it.
- **Makes the client a book.** One button turns a pasted list or the saved buildings into a PDF: a map with a number at every building, the ranking, and a page for each one that is on the map (the first 20 of a long list) with its blueprint, what its power runs, what would bring the rest and what to ask. Put your own line under the title. The owners and your notes stay out of it, also the ones typed right behind an address, because the book calls a building what the map calls it. One the map doesn't know goes by its street or its town.
- **Plans the tour.** The saved buildings become a sheet to take along: the stops in driving order with a map and a link that opens the drive in Google Maps, and half a page for each building. That says what every size of main breaker or transformer would mean there, so reading a plate on site answers the question on the spot. It also has room to write, the owner and your notes, so this one is for you and not for the client. Back at your desk, type the amps you read under each saved building, or the kVA of its transformer, and the list sorts itself again.
- **Opens in Google Earth.** Every list also downloads as a map file for Google Earth or Google My Maps. Each building stands there in its own outline and at its own height, colored by how much of the need its power runs, with its numbers a click away. The owners and your notes stay out of it, because a map gets passed on.
- **Tells you who to call.** Each report gives the utility's phone number and its page for new or bigger business service, both read on the utility's own website and linked. Under them are the few questions worth asking the utility, the landlord and an electrician. All of it copies out as plain text and prints with the page. 98% of the buildings have a number. Where none could be confirmed the card says so. An email to the utility is already written, with the address, the load and the questions in it. In 21 states, except for NV Energy's part of Nevada, the utility's name comes from the state's own map of who serves where.
- **Knows who owns it.** For 80,930 buildings, 37 in 100, the page names the owner and the address its tax bill goes to, from the parcel maps states and counties publish, and has a letter ready to send there. Private people stay unnamed, and nobody publishes an owner's phone number. Most of the rest are in places that publish no such map, or that don't allow copying it.
- **Shows everything a landlord has.** Type Prologis or Link Logistics and see all of their buildings on the map, the easiest to automate first. Landlords keep most buildings in companies of their own, so Pop Rocks goes by where the tax bills are mailed: Prologis has 1,063 here, under 335 names. The list downloads as a spreadsheet.
- **Writes to every owner at once.** A search, a pasted list, the saved buildings and a landlord's page all turn into a Word file with one letter for each owner. Someone with four buildings on the list gets one letter about all four. Each asks if the space is free and what its main switchgear is rated for, with your client's floor, automation and date filled in. You add your name and how to reach you, and check what it says. Where no map has a full address for the owner, the letter leaves that spot open.
- **Finds open land too.** With no building yet, it ranks 9,000 open, flat sites across the country by whether the grid could feed a new plant. An email that asks for acres in place of a building opens that search, filled in.

<p align="center"><img src="docs/book.jpg" alt="Two pages of a client's book. The first ranks eight buildings in a table and has the seven that are on the map numbered on it, the second is the page of 2500 N. Plaza Drive in Visalia, with its blueprint lit up to 76% of the floor"></p>

<p align="center"><img src="docs/owner.jpg" alt="The Prologis page: 1,063 buildings in 12 states under 335 names, and the 205 with room for a 300,000 square foot robot warehouse marked on the map"></p>

## How it works

```
public data ──> Python build scripts ──> data/app, data/buildings.db, data/sites.db
                                              │
                            FastAPI engine (poprocks/) on your computer
                                              │  JSON
                            three.js and React (web/) in the browser or the desktop app
```

**What the building has.** No national record lists a building's electrical service. Where no permit, listing or contract gives it, the app starts from what is usual for its size (about 2,000 amps at 200,000 square feet, 3,000 at 400,000 and 4,000 at 600,000, from what [Hines](https://www.hines.com/the-point/product-types/do-industrial-tenants-need-more-power) says warehouses were built with). Hines gives nothing finer below 200,000 square feet and nothing for the giants, so sliding down to 1,000 amps at 50,000 and up to 5,000 at a million is Pop Rocks' own guess, and so is 4,000 more for each further million. Real listings of those sizes are what it was checked on. A building marked or named as a factory starts from factories instead: in the middle one of 63 real ones, the service is 23 amps for every 1,000 square feet. At another voltage it keeps the same power and changes the amps. It says so on the screen, with what half or twice as many amps would mean, and anyone who knows the real number types it in. A tenant who takes only part of a building starts from an even share of its amps, and the report also says what the whole service would do. A service carries 80% of its rating around the clock, in or out, so roof power it can't send back counts as wasted.

**What the automation takes.** An automated plant never stops, so five kinds of factory are planned from 521 real ones that hardly do. Engineers visited them for the Department of Energy and wrote down the peak on their power bills. A bigger plant takes less for each square foot, and the plan follows that. Robot warehouses come from the public meters of nine real ones, counted by the floor and by the roof, since most have robots on several levels. Battery cells come from what two real plants asked for, chips from EIA's manufacturing survey, and cold stores and plain warehouses from EIA's survey of commercial buildings.

**The share of the floor.** The part that isn't automated goes on as a plain warehouse and still takes some power. What is left runs the automation. The answer is the biggest share that stays under the service in every hour of a typical day in each month, with the building's cooling following the local weather. Solar and a battery only count for what they would do on a dull day, one of the three darkest in a usual month, taken from NASA's daily sunlight since 2001. Panels cover a bit under half of the roof, which is what the National Renewable Energy Laboratory found a big building has room for.

**Whether the grid outside can bring more.** Where a utility publishes its spare capacity, that number decides for loads up to 10 MW. Everywhere else a rule of thumb looks for a substation strong enough and close enough: 60 kV and up for 10 MW, 100 kV for 50 MW, 220 kV for 300 MW. Past 300 MW, nothing is ever a likely yes.

**How long more power takes.** No building's own wait is public, so the app shows the range others have published and links to each page. California makes its big utilities file how long they really take, from the application to power on: 5 to 10 months on average for a new service line, and 14 to 16 when the line in the street has to grow too. Buildings there go by their own utility's numbers. For a megawatt and up, utilities typically quote 18 to 24 months. A load past three services of 4,000 amps needs its own feed, and one the grid outside can't carry needs a substation, which both run to years. For solar and batteries it's Berkeley Lab's median from asking to switching on, by state.

**Whether that makes the date.** Those numbers are averages, and an average hides the jobs that ran long. So more power only counts as likely in time when there is half as much time again as the long end of the range. At Southern California Edison, which also files how far its jobs spread, that covers about four in five. Anything closer could go either way, and a median, where half took longer, is never called likely. The dates count from asking the utility today, and installing the machines comes after.

**The open land.** `scripts/build_land.py` looks around every mapped substation in the lower 48 for a square that satellites show as open and flat, that isn't a park, base or reservation, and that nobody has built on since. Each site is scored on power (35 of 100 points), land, workers and price (15 each), freight and looking like factory land (10 each).

## What is published and what is worked out

Every line in the app says where it came from, and anything Pop Rocks worked out itself is marked as an estimate.

| Published by someone else | Worked out by Pop Rocks |
| --- | --- |
| Building outlines, heights and addresses | The service a building likely has, until a permit, its meter or you say what it really is |
| The service on 307 buildings' city permits, the power in 184 contracts, and a year on the meter of 5,389 | How much a service has to carry to let that much through |
| Lines, substations and their voltage, power plants | Whether the grid can likely feed the load |
| Spare capacity in two utility areas (Southern California Edison and Con Edison) | The power the automation needs, from real meters, power bills and the EIA surveys |
| Each utility's average industrial price, or the state's where factories pick their own supplier | Hourly load, roof solar and battery |
| Who owns 80,930 buildings and where the tax bill goes | Which of those names are the same landlord |
| Who serves where, in the 21 states that publish a map of it | Who most likely serves the spot in the others |
| Land cover, height, freeways, rail, pipelines, jobs and pay | The score, and which land counts as open and flat |

It is a screen, not a utility study. A likely yes means the wires nearby are the kind that usually serve a load this size. Only the utility knows what is already promised to someone else. Pop Rocks doesn't know who owns open land, what anyone wants for a building or whether it is for lease, and its zoning and flood maps cover ten metro areas.

## Does the guess at a building's power hold up?

`python scripts/benchmark.py` checks it against 210 real listings that say what the building has (`data/truth/services.csv`, each with its source).

| | Buildings | The guess against what it really has |
| --- | --- | --- |
| Warehouses | 147 | 112 fall between half and twice the real number. The guess is 92% of what the middle one has |
| Factories | 63 | 38 fall between half and twice. The guess was set by the middle one of these, so it is 100% of that |

So it is a fair starting point for a warehouse and a loose one for a factory, which is why the app shows what half and twice as many amps would mean. The guess for warehouses was there before 102 of these 147 were found, and held up on them. Only its step past a million square feet was set with the first 45 in view. The one for factories did not: it came from the national average of all factories, and turned out half again too high for the ones that come on the market, so these 63 set it now. Listings also lean toward buildings that have something to brag about, because a listing with weak power tends not to mention it. The fix is always the same: paste the listing, or read the number off the switchgear and type it in.

**Some buildings don't need the guess.** When someone puts in a new electrical service, the city's permit often says how big it is. Pop Rocks read the permits of 26 cities and two counties, and found 574 of its buildings in them. For 307 the permit covers the whole building, so the app starts from that number, names the permit and links to the city's file of them. Each one was read twice, separately, and only kept where both readings agree. For another 48 the permit names a service that may feed only some of the building, and there the guess starts no lower than that. Most of those come from New York City, which counts the big switches in a table of its own. Another 5,389 buildings have a year on the meter, nearly all because their owner had to report it. The app shows it, and when a meter says the guess is too small, the guess goes up.

The permits are also a second test of the guess. The middle one has 1.67 times what Pop Rocks would have guessed, and 62% fall between half and twice. Part of that is who files a permit: people who want more power, and only services of 600 amps and up were looked for. So a building with no record may well have more than the guess says, and seldom less. For the 37 buildings with both, a year on the meter always fits through the service on the permit.

## Does the power the automation needs hold up?

`python scripts/benchmark_meters.py` holds the plan against real electricity: 6,444 visits to plants and warehouses, and the yearly reports of 7,162 buildings.

| Plants that never stop | Measured | The middle one's peak, brought to 200,000 square feet | Half of them fall between |
| --- | --- | --- | --- |
| Robots and machinery | 55 | 7.4 watts a square foot | 4.6 and 14.4 |
| Metal parts | 101 | 9.0 | 4.9 and 13.2 |
| Vehicles and parts | 92 | 9.7 | 6.5 and 14.1 |
| Food | 207 | 11.6 | 7.2 and 17.3 |
| Electronics assembly (three shifts) | 66 | 6.1 | 4.2 and 8.7 |

Those middles are the plan. It used to be a rule of thumb, twice the industry's yearly average, which came out a third or more too low for machinery and metal plants and half too high for food. Two real plants of one kind can still be far apart, so the number to trust is the one on the machine maker's data sheet. For robot warehouses the first plan was a quarter of what real ones with several levels use, which is why there are now two kinds.

## Does it find the right building?

A ranked list is only as good as the buildings behind it, and a wrong match is worse than none. `python scripts/benchmark_list.py` takes 400 real buildings, writes each one down the way a broker might, and checks which roof comes back.

| What the row gives | Right | Wrong | Not placed |
| --- | --- | --- | --- |
| Address, town and state | 400 | 0 | 0 |
| The same, with a size up to 10% off | 400 | 0 | 0 |
| Only a ZIP code | 376 | 0 | 0 |
| Only a state | 399 | 0 | 1 |
| A suite's size and nothing else | 400 | 0 | 0 |
| A typo in Street, Road or Drive | 325 | 0 | 24 |
| No Street, Road or Drive | 370 | 0 | 10 |
| No North, South, East or West | 130 | 0 | 8 |
| House number off by 2 to 10 | 388 | 4 | 8 |
| Not on the map at all | 0 | 35 | 365 |

Some rows of the table have fewer than 400, because not every address has a street type, a direction or a ZIP code to leave out. A row that can't be placed says so and is answered from its size and its town. A match by street and size is marked as something to check, because that is where the wrong ones are. The last line is the hardest case: the building isn't on the map at all, and one next door is about the same size.

An email has to be cut into its buildings first. `python scripts/benchmark_paste.py` writes 1,000 emails out of real addresses, four to an email in ten different layouts, and 991 come back whole, each building with its own size and its own amps.

We also checked it blind. We wrote 302 made-up listings and lists the way brokers write them, put down the right answer for each one first, and only then let Pop Rocks read them. It got 186 of 202 listings and 90 of 100 lists right in every detail, and the amps right in 136 of the 137 listings that name them. Most misses left something empty. We have fixed those causes since, so the next check needs new texts.

The PDF reader has had that kind of test twice, each time on real flyers it had never seen, from the websites of brokers, cities and development agencies. The first 47 showed what to fix. Of the next 122, 109 are about a single building. It named the right one in 96 and gave the right amps in 81, and once it took a year for amps, in "2014 A" on a line about the roof. The causes of many of the misses are fixed since. What it still gets wrong are mostly flyers whose address is only in a picture, or that name several switchboards. So look at what it filled in before you rely on it: the page shows the words the amps came from.

## Does the land ranking hold up?

The "looks like factory land" part is a model trained on where 2,400 real American factories stand (EPA's facility list) against land they passed over. Three kinds of model were tested the hard way, by hiding one region of the country at a time and scoring it blind.

| Model | AUC on hidden regions | Worst region |
| --- | --- | --- |
| **XGBoost, the one that ships** | **0.878** | 0.822 (New England) |
| LightGBM | 0.877 | 0.815 (Mid-Atlantic) |
| Random forest | 0.876 | 0.816 (Mid-Atlantic) |
| Hand written rules | 0.691 | |

Asked for its ten best spots in each hidden region, 85 of 90 were real factories. Chance would get 22. What it leans on most is the distance to freight rail (44%), then the distance to a substation (28%). The rest is spread over ten smaller inputs, listed in `training/models/benchmark.json`.

This says the model knows what factory land looks like. It doesn't say a given site is for sale or can be powered, which is why it is only 10 points of the score.

## Run it from the code

You need Python 3.11 or newer and Node 22.12 or newer.

```bash
git clone https://github.com/henrykozloff/pop-rocks.git
cd pop-rocks
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
npm install && npm run build
python -m poprocks --open
```

On Windows, the third line is `python -m venv .venv; .venv\Scripts\activate`.

To change the web app, keep `python -m poprocks` running and start `npm run dev` beside it. The tests run with `pip install -r requirements-dev.txt` and `python -m pytest`, and `python scripts/sweep.py` opens a thousand random buildings to look for anything that breaks.

### The Mac app

`npm run desktop` opens it in its own window. `npm run package:dmg` packs everything into a .dmg that needs neither Python nor Node, once you ran `pip install -r requirements-dev.txt` for the tool that packs the engine. It builds for the kind of chip it runs on.

An app you build yourself isn't registered with Apple, so the first time you open it your Mac says it can't verify it. To open it:

1. Press **Done** (not Move to Trash).
2. Open **System Settings**, then **Privacy & Security**, and scroll down to the Security section.
3. Next to the line about Pop Rocks being blocked, press **Open Anyway** and enter your Mac password.
4. Open Pop Rocks again and press **Open**. You only do this once.

If macOS still won't open it, run `xattr -cr "/Applications/Pop Rocks.app"` once in Terminal.

If it opens and something goes wrong later, it writes down what happened in `~/Library/Application Support/Pop Rocks/poprocks.log`.

### The Windows app

`npm run package:win` makes the installer, on Windows, once you ran `pip install -r requirements-dev.txt` and installed [Inno Setup 6](https://jrsoftware.org/isinfo.php). `./scripts/try-windows.ps1` then installs it and opens it to see that it works, and removes it after. If something goes wrong while the app is open, it writes down what happened in `%APPDATA%\Pop Rocks\poprocks.log`. The buildings you save are in the same folder, and stay there when you uninstall it.

### Signed releases

The Release workflow signs the Mac app with an Apple Developer ID and has Apple notarize it, so it opens with a double click and no Open Anyway step. It needs five repository secrets, added under **Settings > Secrets and variables > Actions**. Without them it stops.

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

Raise the version in `package.json` and give it a part of its own in `CHANGELOG.md`, then run Release from the Actions tab with a matching tag. It builds for both kinds of Mac and for Windows, opens each app the way a person would to see that it works, and leaves the files on a draft that nobody else can see. Look it over and press **Publish release**. It won't replace a release that is already out. Notarizing takes a few extra minutes per file while Apple checks the app.

To sign a build on your own Mac instead, keep the certificate in your keychain and set the `APPLE_` secrets from the table as environment variables before `npm run package:dmg`.

### Rebuilding the data

The app ships with its data, so this is only for refreshing it. [data/MANIFEST.md](data/MANIFEST.md) lists every source with its address, date and gaps.

```bash
pip install -r scripts/data/requirements.txt
python scripts/data/fetch.py all          # grid, plants, prices, rail and the rest (--list names them)
python scripts/data/fetch_land.py         # land cover, terrain and buildings, about 15 GB
python scripts/build_land.py              # finds open, flat land near substations
python scripts/build_sites.py             # measures it and writes data/sites.db
python scripts/build_sites.py --again     # only measures the same sites again, after a grid or zoning file changed
python scripts/build_buildings.py         # outlines and addresses of big buildings, writes data/buildings.db
python scripts/data/fetch_land.py streets # the streets around those buildings
python scripts/build_streets.py           # writes data/app/streets.npz
python scripts/build_records.py           # city permits and meters, writes data/app/records.json
python scripts/build_owners.py fetch      # asks the parcel maps who owns each building, a few hours
python scripts/build_owners.py            # writes data/owners.db from the answers
python scripts/build_mix.py               # what each part of the grid makes its power from, writes data/app/mix.json
python scripts/build_map.py               # packs the map for three.js
```

`fetch.py` only downloads. Each file in `data/app/` is then made by the script in the "Built by" column of the manifest. `build_utilities.py`, `build_service_areas.py` and `build_serving.py` run in that order, before `build_sites.py --again`.

The site model is trained in `training/`: `build_training.py` measures the real sites, `train.py --all` benchmarks and exports, and `backtest.py` runs the blind test.

## Where things live

| Folder | What's in it |
| --- | --- |
| `poprocks/` | The engine. Start with `service.py` (what a building's service can run), `energy.py` (the day), `power.py` (can the grid bring more) and `scout.py` (the open land) |
| `web/src/three/` | The map, the blueprint and the move between them |
| `web/src/panel/` | The side panel and the controls under the blueprint |
| `scripts/` | Downloads, data builds and packaging |
| `training/` | The site model, its benchmark and blind test |
| `tests/` | What has to stay true: hours that balance, answers that agree, plans that fit |
| `electron/` | The desktop window |

## Data

Map data © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), [Overture Maps Foundation](https://overturemaps.org/). Power plants, prices and the energy surveys are EIA's, the lines are HIFLD's, the grid's yearly mix is EPA's, and sun and temperature are NASA's. [CREDITS.md](CREDITS.md) thanks everyone else and says what each of them asks for. [data/MANIFEST.md](data/MANIFEST.md) lists every file with its address and date.

## Why "Pop Rocks"?

The candy crackles when it hits your tongue. A good building does the same when it hits power.

## License

The code is MIT. The data keeps its publishers' terms, listed in [CREDITS.md](CREDITS.md).
