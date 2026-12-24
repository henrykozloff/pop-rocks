# Changelog

## Unreleased

### For more people
- Pop Rocks now answers one question for anyone: can the grid power it? Pick homes, EV charging, a warehouse, a truck depot, a factory or a data center, and size it in homes, chargers, trucks or square feet. "Why?" shows where each number comes from
- Every use shows its own answer for the spot, so you can see what the land is good for at a glance
- Search finds any town of 1,000 people or more (16,298, up from 679), every ZIP code, and counties and states, all without going online

### A new look
- One map and one panel replace the quick check card and the separate full map. The answer comes first in a solid band of color, then who to call and better spots, with the rest of the report in folds below
- A new logo in navy and Carolina blue, a P folded from a solid block, replaces the cartoon mascot in the app, the Dock and the README
- Bolder colors: a deep blue-black night, hot pink backbone lines, electric yellow regional lines and a candy red edge
- The map names towns, freeways, substations and line voltages, and the pin wears the color of the answer
- The app fits a phone screen, and a report prints cleanly or saves as a PDF

### Better answers
- The right utility. Territories overlap, and Pop Rocks used to name the wrong one in most of those places (Garland for Irving, a village for downtown Chicago). It now goes by who owns the substations nearby: right 87% of the time in a hidden test, up from 25%. Names match the one on the bill, and prices are the utility's own in that state
- The answer looks for the closest substation that is strong enough, so a bigger one farther out no longer hides it
- The voltages California and the Carolinas use (66, 100 and 220 kV) count like the ones they match
- All three site models retrained on the corrected prices

### Under the hood
- Checking a site takes less than half the time (under 6 ms, from 13), and the app is ready in about 1.5 seconds instead of 4
- Saved sites stay saved when the Mac app closes. Before, they were lost each time
- The local AI, Ollama and its 2 GB download are gone. The report is written straight from the numbers, so nothing can be made up
- Electron 45, which closes known security holes in version 39. The Mac app now needs macOS 13 or later
- 103 tests, including 18 real cities checked against the real data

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
- Zoning for the ten Atoms markets: the district under a site and whether it likely allows a warehouse, depot, factory or heavy plant, plus an industrial zoning layer on the map. Houston and Texas outside cities are called out as unzoned. Best spots skip land zoned against the building
- Utility service areas as a map layer
- Freight rail on the map and in the site report: the nearest line, who owns it, which railroads can run on it, and the nearest rail to truck terminal (BTS/FRA)
- FEMA 100 year flood zones for the ten Atoms markets, on the map and in the site report, with floodways called out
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
- Ten preset markets where Atoms has offices or announced work

### Judging a site
- A site report with what the grid can support, the scores, a written description of the land and a chat box under it
- A power readiness score and two XGBoost site models, trained on real data center sites and Amazon fulfillment centers
- Site memos and chat from a local AI model through Ollama, with a built-in writer when no model is installed
- A shortlist that ranks sites side by side, with CSV export

### Setup
- A first run setup that checks for Ollama and downloads Llama 3.2 3B once
- A Mac app for Apple Silicon and Intel with a local (ad-hoc) signature, as a drag-to-Applications .dmg or a .zip
- A plain, simple layout with no numbered steps or instruction bubbles
