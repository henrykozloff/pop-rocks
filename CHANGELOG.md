# Changelog

## Unreleased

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
- A look of its own: Overpass type (an open cut of US highway sign lettering), a navy shell with Carolina blue, sections ruled with hairlines instead of boxed cards, layer switches written as On and Off, a meter style power score, the site report docked on the right, and the mascot on the welcome screen, which no longer shows step dots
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
