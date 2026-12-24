# Changelog

## 2.0.0 (December 2026)

### A new app
- Pop Rocks now answers one question: how much automation can this building power? Type an address or click one of 219,145 big American buildings, pick what to run in it, and see the share of the floor its power can carry
- The answer is a holographic blueprint on the building's true outline. Light spreads from where the power comes in, and whatever it can't reach is drawn in gray pencil. Play the day, change the month, or switch on roof solar and a battery and watch it reach further
- When a building falls short, the report says what service to ask for, whether the grid outside looks able to bring it, and which buildings nearby have more room on the grid
- The map is drawn from scratch in three.js: a skyline of the country's biggest buildings from far away, a dot for every building closer in, and real walls at street level
- Real streets with their names run between the buildings on the map and across the ground under the blueprint, so you can tell where you are
- No building yet? Type a town or a state and how many square feet your client wants to automate, and get the buildings whose power likely covers it, on the map and as a spreadsheet
- A building that falls short links to others nearby that fit the same need, and every open land site says what it is best and weakest on
- A building with no address is called by the street it stands on, and arenas, outlets and sports centers are off the list
- Paste a whole list of buildings, or open the Excel file, and get every one found on the map and ranked by how much automation its power can run. The spreadsheet comes back with the answers added on the right
- Paste a broker's listing into the address box and it finds the building and uses the amps the listing gives
- Take only part of a building: the answer, the amps and the blueprint all follow the space you would lease
- Every answer that rests on a guess says what half or twice as many amps would mean
- See how long a bigger service, or a roof with a battery, has taken others, and light the whole floor on the new service in the blueprint
- Pick the month a client has to be running, see what to count on by then and by which month to ask the utility. Searches, lists and saved buildings rank by it
- 307 buildings start from the service on their own city permit and 20 from the one on their own listing instead of a guess, and 4,348 show what their meter counted in a year. Each names the record and links to where it is published
- See what the local grid makes its power from, gas, solar, water, wind, coal or nuclear, on the page and on the line coming into the blueprint
- Four real listings closest in size sit beside every guess, with their stated amps and a link
- Take a roof of solar and a battery for what they do on a dull day, and see the number, the bar and the lit floor move together
- The blueprint gives the building's size, what each stage draws, where the power stops, and how far half or twice the amps would reach
- A meter on the line from the street says how much of the service is in use, and the floor that solar and a battery add wears their color
- Point at a part of the floor to see what it draws and how much of it has power, or click to move in
- Save the blueprint as a picture with the answer written on it, right away if you like: it always shows where the light ends up
- Offices, hotels, apartments and jails are off the map, New Jersey buildings carry their town instead of their county, and 32,900 buildings without an address carry the town of their closest neighbor
- Factories start from what American factories really use, so an old plant no longer looks as weak as a warehouse
- The report prints as a page for a client, with the blueprint on top
- A misspelled address still finds its building, and one the map doesn't have leads to the closest numbers on the same street, to the buildings there without a number, or to the ones in its town
- Saved buildings line up side by side under the same automation, easiest to power first, with the same colors on the map, and copy out as text for a client
- Ten kinds of automation, with robot warehouses on one level or several and cold storage joining the seven kinds of factory
- With no building yet, the open land search ranks 9,000 flat sites across the country by whether the grid could feed a new plant
- Every list and site has its own address, so a reload or a copied link opens the same one. A site the grid can't feed points to the closest one it can
- A new logo and a new look in electric green and deep pine

### A new engine
- The logic moved from the browser to Python: a FastAPI engine that runs on your computer, with the site list and your saved sites in SQLite
- Factories are sized from the power bills of 521 real plants that hardly ever stop, and a bigger one takes less for each square foot. Robot warehouses are sized from the meters of nine real ones, battery cell plants from what two real ones asked their utilities for, and the rest from EIA's surveys
- New data: building outlines, addresses and land use from Overture Maps, land cover from ESA WorldCover, terrain from the USGS, and hourly sun and temperature from NASA POWER
- Land that has been built on since the 2021 satellite pictures is left out, using Overture Maps buildings
- Python tests cover the energy balance, the rules, the floor plans and the API, and every push also packages the Mac app and opens it

### Gone
- The six everyday uses, the CSV upload, water systems, brownfields, ports and the county parcel lists. They belonged to the older, broader map
- Sites saved in 1.3 don't carry over
- Spare capacity from National Grid and Rhode Island Energy, whose terms don't let anyone pass it on. Southern California Edison's and Con Edison's stay
- The Mac app needs macOS 14 or later

## 1.3.0 (December 2026)

- Rank your own site list: drop a CSV of addresses or coordinates on the window, or pick one from the side panel, and every site is scored and ranked for the chosen building with the same rules and models as the site report. Land zoned against the building drops to the bottom. Switching the building re-ranks the list, and the ranked list exports to CSV. A sample list ships with the app
- Best spots now cover a whole metro: the top 20 spots in view instead of five, each with its spare capacity and zoning, and a ranked CSV export
- Every number in the site report shows its source and date in small type under it, and a new fold at the bottom lists and links every source the report used
- The local AI gets each fact's source and date and is asked to name them when it quotes a number
- A blind test of each site model (`python/backtest.py`): trained without one region at a time, the factory model's top 10 picks in each region were real factories 87 times out of 90, against about 22 by chance. The side panel and the site model card show the result, and the README has the table
- The Release workflow no longer stops when the signing certificate file already holds Apple's intermediate certificate

## 1.2.0 (December 2026)

- A new look from the Figma design: the map fills the window, and the side panel, search, shortlist, map key and site report float over it on see-through navy panels with round corners
- The site report opens with the power score ring beside the biggest building the grid can likely carry. Below it sit a row of fit bars by building and the four distances that matter most
- Best spots wear their list numbers on the map, and building types show their load on a small bar
- Kitchen is no longer offered as a building type
- Power plants now come from EIA-860M (October 2026) instead of the 2019 WRI list: 14,500 plants, up from 9,500, with about 174 GW of solar and 56 GW of batteries that the old list mostly missed
- Planned plants show as rings on the map, with their expected online month. The site report adds how much is planned nearby and how much of it is under construction
- Both site models retrained on the new plant list
- Substations now come from OpenStreetMap, with names, owners and voltages. Where OpenStreetMap has none within a mile, the old estimate from line ends stays and is marked as estimated
- Spare capacity for Con Edison (New York City, Westchester), National Grid (upstate New York and Massachusetts) and Rhode Island Energy joins SCE, all in one schema in MW. Where no utility publishes it, the site report says so
- Every site report names the utility that serves it, its 2025 industrial power price (EIA-861) and the county's interconnection queue (Berkeley Lab)
- Zoning for ten metro areas: the district under a site and whether it likely allows a warehouse, depot, factory or heavy plant, plus an industrial zoning layer on the map. Houston and Texas outside cities are called out as unzoned. Best spots skip land zoned against the building
- Utility service areas as a map layer
- Freight rail on the map and in the site report: the nearest line, who owns it, which railroads can run on it, and the nearest rail to truck terminal (BTS/FRA)
- FEMA 100 year flood zones for the same ten, on the map and in the site report, with floodways called out
- The water system that serves each site (EPA service areas for the lower 48), and EPA brownfields within 1 and 3 miles, with a brownfields map layer
- Zoning for unincorporated LA County
- Freight rail distance is a new input to all three site models
- Highways now come from FHWA's National Highway System: every interstate and freeway, named by route. The site models measure freeway distance from it and were retrained (warehouse and depot now ships LightGBM)
- The site report adds the nearest natural gas pipeline and its operator (EIA), the nearest of the 150 principal US ports with its cargo tonnage (Army Corps of Engineers), and a section on county jobs and pay for manufacturing, warehousing and trucking (BLS)
- Industrial parcels on the New Jersey and Allegheny County tax rolls: on the map once you zoom in, and counted within a mile of a site in the report
- A cleaner look: a navy shell with Carolina blue, a side panel ruled with hairlines, layer switches written as On and Off, and no step dots on the welcome screen
- Utility names read cleanly ("City of Garland", not "City Of Garland - (Tx)"), and the shortlist's Remove button is no longer cut off
- A natural gas pipeline map layer
- Three site models (data centers, warehouses and depots, factories), trained on national data and benchmarked across XGBoost, LightGBM and a random forest with whole regions held out. The Amazon list from 2014 is gone
- The local AI runs at temperature 0.2 and is told to use only numbers from the site's facts
- The welcome screen and side panel say what Pop Rocks does for a site team

## 1.0.0 (December 2026)

The first full version of Pop Rocks.

### Finding sites
- A map of the US grid for the lower 48: transmission lines by voltage, estimated substations, power plants, highways and built up areas
- Five building types (Kitchen, Warehouse, Fleet depot, Factory and Heavy plant), each with the grid it needs
- **Find the best spots in view** tests about 100 points in the current view and pins the top five
- Address search through the US Census Bureau Geocoder, plus city and county search
- Ten preset markets

### Judging a site
- A site report with what the grid can support, the scores, a written description of the land and a chat box under it
- A power readiness score and two XGBoost site models, trained on real data center sites and Amazon fulfillment centers
- Site memos and chat from a local AI model through Ollama, with a built-in writer when no model is installed
- A shortlist that ranks sites side by side, with CSV export

### Setup
- A first run setup that checks for Ollama and downloads Llama 3.2 3B once
- A Mac app for Apple Silicon and Intel with a local (ad-hoc) signature, as a drag-to-Applications .dmg or a .zip
- A plain, simple layout with no numbered steps or instruction bubbles
