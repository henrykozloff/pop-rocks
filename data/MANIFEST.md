# Data manifest

Every public source Pop Rocks uses or should use for national coverage. Each one comes from its
publisher's own site. `scripts/data/fetch.py` downloads the ones marked **script**; run
`python3 scripts/data/fetch.py --list` to see them. `scripts/data/fetch_land.py` downloads the land and terrain. Raw files land in `data/raw/` (not in git),
cleaned CSVs in `data/clean/`.

Gathered December 15, 2026, and downloaded with `python3 scripts/data/fetch.py all` on a Mac the
same day. The section below lists what came down, what failed and what needs a free account.

## Download run, December 15, 2026

| Source | Result |
| --- | --- |
| `eia860m`, `eia860`, `eia861` | Downloaded. EIA-861 2025 is the newest year |
| `lbnl` | Downloaded, 38,201 queue entries through 2025 |
| `queues` | CAISO, ERCOT, MISO, NYISO and SPP answered. Their files stay in data/raw on your own computer, since SPP and NYISO don't let anyone pass them on. The app uses Berkeley Lab's list instead. **PJM needs a free PJM Data Miner API key** (`PJM_API_KEY`). **ISO-NE timed out** (`irtt.iso-ne.com` did not answer) |
| `hifld` | **Failed.** NASA's HIFLD server only answers over IPv6, and this network has no IPv6 route. Utility territories come from PNNL's copy instead (`territories`) |
| `territories` | Downloaded from PNNL, 2,863 utility service territories |
| `substations` | **Gone.** NOAA took the 2017 HIFLD substation file down (404), and on the second run NOAA's map service fallback answered "Token Required", so it is not public either. OpenStreetMap replaces it |
| `osm_substations` | Downloaded for all 49 states from Overpass, with a few retries on busy servers. 57,665 substations kept |
| `cbp` | Downloaded. The Census API now needs a key, so the script reads the free flat file `cbp23co.zip` instead |
| `frs` | Downloaded, then filtered to factories, warehouses and trucking (54 MB CSV, kept out of git) |
| `utilities` | Con Edison downloaded. **PG&E and SDG&E need free accounts** the owner has to create |
| `ornl_catalog` | Downloaded, 30 capacity datasets listed in `data/clean/ornl_capacity_datasets.csv` |
| `zoning` | All ten markets plus unincorporated LA County downloaded. Seattle's own server was down, so the script uses the city's ArcGIS Online copy of the same layer. Dallas, Fort Worth, Arlington, Grand Prairie and Garland were added on December 24 (59 MB), in place of a regional atlas that can't be stored without written permission |
| `rail` | Downloaded, about 300,000 segments including Canada and Mexico (405 MB). The build keeps US lines in service |
| `intermodal` | Downloaded, 241 rail to truck terminals |
| `water` | Downloaded, version 3 (570 MB zip) |
| `brownfields` | Downloaded, 44,788 records, 41,505 distinct properties in the lower 48 |
| `flood` | All ten markets downloaded from FEMA's own NFHL service (one dropped connection, retried) |
| `gas` | Pipelines downloaded, 32,961 segments. **HIFLD gas utility territories, compressor stations and hubs failed**: they are only on NASA's IPv6 only server (same as `hifld`) |
| `ports` | NOAA's ports link is gone (404); the script now uses the Army Corps of Engineers' own service, 150 ports. Freeways: 110,578 interstate and freeway segments from the National Highway System |
| `rates` | Downloaded (2024). Not built into the app: the app already uses EIA-861's 2025 industrial price, which is newer |
| `qcew` | Downloaded, 2026 Q2. 556 counties have manufacturing hidden by BLS (too few employers); those stay blank |
| `parcels` | New Jersey: 16,433 class 4B parcels statewide (the box query timed out, so the script takes the whole state). Allegheny: the old assessments link was retired; the new one is on WPRDC, with WPRDC's parcel centroids to place each parcel (3,536 industrial parcels) |

## What Pop Rocks has today

| Layer | Source | Built by | App file | Coverage |
| --- | --- | --- | --- | --- |
| Transmission lines | HIFLD lines (state extracts from a public mirror, whose address wasn't written down at the time) | earlier build | `lines.json` | Lower 48. Should move to the NASA copy once it is reachable. HIFLD doesn't say which lines carry direct current, so `poprocks/atlas.py` lists the six long ones by hand (Pacific Intertie, Intermountain, Neptune, Quebec to New England, CU and Square Butte). They are drawn, but never count as supply |
| Substations | OpenStreetMap, plus estimates from HIFLD line ends where OSM has none within a mile | `scripts/build_substations.py` | `substations.json` | Lower 48. Estimated ones are marked and only kept at 69 kV and up. One estimate in Sayreville, NJ had taken its 500 kV from the Neptune line and was set to 230 by hand. A retired 1,100 kV test yard in Lyons, OR has its voltage left out. 18 whose own name says retired, abandoned, former or future are left out |
| Power plants | EIA-860M, October 2026 | `scripts/build_plants.py` | `plants.json` | 14,499 operating plants and 1,573 planned |
| Spare capacity | SCE ICA (June 2026), Con Edison EV load map | `scripts/build_capacity.py` | `capacity.json` | SCE area, New York City and Westchester. 108,561 points on 4,086 circuits. 103 raw points that claimed more than 1,200 amps at their line's voltage are left out. Each point keeps its utility's EIA number, and only that utility's own customers are shown it. Everywhere else the app says it is not published |
| Utility and price | PNNL service territories, EIA-861 2025 industrial sales | `scripts/build_utilities.py` | `utilities.json` | Lower 48, 2,801 territories. 1,054 use the utility's own price, the rest their state's average. The outlines are from 2022, so the script holds them against EIA-861's 2025 list of the states each utility sells in: it cuts off what is drawn in any other state (PSE&G in Pennsylvania, Con Edison in New Jersey), drops 17 city utilities EIA no longer lists, like Murfreesboro's, and writes merged co-ops under their new name. It also fills in whole counties where EIA lists a big utility and no outline of it comes near: Liberty around Joplin, Indiana Michigan Power around Benton Harbor and Alliant around Sheboygan. Another 42 are left out: sellers to other utilities, ones with 1 to 3 customers, and city utilities drawn in the wrong state. Where a utility's own page contradicts an outline, the script redraws it: Puget Sound Energy sells only gas in [Snohomish and Lewis counties](https://www.pse.com/Customer-Service/pse-locations), Snohomish PUD serves [all of its county](https://www.economicalliancesc.org/site-selectors/infrastructure/utilities), and Salem belongs to [Portland General Electric](https://portlandgeneral.com/about/info/service-area). Vero Beach is out too, since the city [sold its wires to Florida Power & Light](https://newsroom.fpl.com/2018-06-05-FPL-receives-final-approval-to-purchase-the-City-of-Vero-Beach-electric-system-and-welcome-35-000-new-customers-this-fall) in December 2018, with parts left to Salem Electric |
| Who serves where, by the states' own maps | 21 states, listed [below](#who-serves-where-the-states-own-maps) | `scripts/build_service_areas.py`, set up in `scripts/service_areas.json` | `service_areas.npz` (2.2 MB) | 7,382 outlines, a third of the buildings in the app. Shapes are drawn with fewer corners, to within about 40 meters. Every name on a map is matched to its EIA number by its words and its counties, and by hand where that fails. In these states the map decides who serves a spot, and nobody is called a safe answer within 200 meters of a border |
| Who serves each spot | OpenStreetMap substation operators and the utilities' own capacity maps, matched to the PNNL territories, NREL's utilities by ZIP code (`rates` below), with EIA-861 2025 prices per utility and state | `scripts/build_serving.py` | `serving.json` (0.7 MB) | Lower 48, 21,498 points of proof for 853 utilities. With everything within a mile hidden, it names the owner of 13,165 local substations 87.9% of the time, and 94.0% when it says it's sure (`--check`). 615 cities that run their own utility come first inside their limits, where the big substations are often the neighbor's. Seven that only serve a few blocks, or are drawn far past their limits, are listed in the script and never do |
| How to reach each utility | The utilities' own websites, listed [below](#how-to-reach-each-utility-added-december-25-2026) | `scripts/build_contacts.py`, from `data/truth/contacts.csv` | `contacts.json` (0.7 MB) | 2,498 pairs of a utility and a state, 2,214 with a phone number. 98.1% of the 219,145 buildings get a number |
| What the grid makes its power from | EPA eGRID2023, revision 2, sheet SRL23, and its subregion borders | `scripts/build_mix.py` | `mix.json` (0.2 MB) | The 22 eGRID subregions of the lower 48, a year of generation by fuel. Region names are ours. The newest there is as of December 2026 |
| Interconnection queue | Berkeley Lab, through 2025 | `scripts/build_queue.py` | `queue.json` | 1,771 counties, 1,720 GW active. 7.3 GW could not be placed in a county (Mexico entries and misspelled counties) |
| Zoning | Each city's own zoning map | `scripts/build_zoning.py` | `zoning/<market>.json` | Ten preset markets plus unincorporated LA County and Houston's city limits, below. Dallas Fort Worth is five cities, each from its own open data |
| Freight rail | BTS/FRA North American Rail Network, October 2026; BTS intermodal terminals | `scripts/build_rail.py` | `rail.json` (3.8 MB), `data/clean/intermodal_terminals.csv` | Lower 48. 134,876 track pieces: main lines, industrial leads, spurs, sidings and yards in service (abandoned, removed, out of service, trail and ferry lines dropped), with owner and trackage rights. 241 terminals |
| Flood zones | FEMA National Flood Hazard Layer, 100 year zones (A and V, floodways marked) | `scripts/build_flood.py` | `flood/<market>.json` (8.3 MB in all) | The ten preset market boxes only. Outside them the app says there is no flood map loaded. A building is measured by the share of its floor in each zone, open land by its middle point |
| Interstates and freeways | FHWA National Highway System via BTS, functional classes 1 and 2 (August 2025) | `scripts/build_highways.py` | `highways.json` (0.6 MB) | Lower 48, 2,478 routes. Replaces the Natural Earth roads; the site models measure freeway distance from it |
| Gas pipelines | EIA interstate and intrastate pipelines, as hosted by USDOT (2020) | `scripts/build_gas.py` | `gas.json` (0.8 MB) | Lower 48, 252 operators. Local gas mains are not public |
| Jobs and pay | BLS QCEW, 2026 Q2, private employers | `scripts/build_labor.py` | `labor.json` (0.2 MB), `data/clean/qcew_county_2026q2.csv` | 3,099 counties. Values BLS hides stay blank. Connecticut reports by planning region, which doesn't match the county map, so its counties have no row |
| Closest big city | Natural Earth 1:10m populated places (public domain), https://www.naturalearthdata.com/downloads/10m-cultural-vectors/10m-populated-places/ | `scripts/build_data.py` | `places.json` | US cities. The report and the site model measure to the closest one of 100,000 people and up, counted by metro area |
| Towns and ZIP codes | GeoNames (CC BY 4.0), checked against the Census Bureau's 2024 gazetteer | `scripts/build_towns.mjs`, then `scripts/check_towns.py` | `towns.json` (0.6 MB), `zips.json` (1.4 MB) | 16,156 towns of 1,000 people or more and 40,532 ZIP codes in the lower 48. GeoNames had 142 of them twice, once in the wrong place, and ten more only in the wrong place, like Jackson and Voorhees in New Jersey. Mail-only ZIP codes without a real location are left out |
| Townships | The Census Bureau's 2024 outlines of county subdivisions, with the buildings in `buildings.db` | `scripts/build_townships.py` | `townships.json` (0.3 MB) | 5,670 townships in 13 states, and towns in New York, New England and Wisconsin, that have a big building in them and no town of the same name within 10 miles. Each stands at the middle of its buildings. In the Carolinas and Arkansas townships are only lines on a map, so those are left out |
| Site model | Factories (EPA FRS) | `training/build_training.py`, `training/train.py` | `factory_model.json` | National, tested by holding out one Census division at a time. The data center and warehouse models are kept in `training/models/` and aren't in the app. The data centers they learned from are Ringmast4r's [Global Data Center Map](https://github.com/Ringmast4r/Global-Data-Center-Map), 1,492 of them, free to use and pass on with credit wherever they are shown: "Data centers (c) Ringmast4r - Global-Data-Center-Map" |
| Land grid | ESA WorldCover 2021, Terrain Tiles, Overture Maps | `scripts/build_land.py` | `land.npz` (9 MB) | Lower 48, half mile cells: share that is open, slope class, and whether it is protected |
| National sites | The land grid, plus every grid layer above | `scripts/build_sites.py` | `../sites.db` (33 MB) | 9,000 sites in 48 states, each with the land cover and height of the 3.2 mile square around it |
| Sun and air | NASA POWER hourly climatology, and its daily record for the dull days | `scripts/build_climate.py` | `climate.json` (2.5 MB) | Lower 48, one point every degree or so, 12 months by 24 hours |
| Big buildings | Overture Maps buildings, addresses and land use | `scripts/build_buildings.py` | `../buildings.db` (40 MB) | Lower 48, 219,145 buildings of 50,000 square feet and up that could hold automation, 29.5 billion square feet. Schools, stores, offices, homes and the like are left out where the map marks them. Arenas, outlets, offices, hotels, jails, self storage and senior homes go by their names, and so do reservoirs, dams and water works. A name the map puts on two or more shops or hotels, and hardly ever on a warehouse, counts as a chain. Its buildings are left out unless they are marked as a warehouse or far bigger than its usual shop. Anything over 20 m tall and under 200,000 square feet that nothing marks as industrial is left out too. 44% have a known use. Where an address gives a county or township for the town, as all of New Jersey does, the ZIP code's post office town stands in. A building with no address borrows the town of the closest one that has it, up to 3 km off, and past that the post office's town for the closest ZIP code. Tried on 20,000 buildings whose town is known, the first is right 94% of the time and the second 75%. 69% have a street address, 76% a height. One with no address or name is called by the closest street, which leaves 2% with nothing. It is the ground each one covers, so upper floors aren't counted |
| Streets | Overture Maps streets | `scripts/build_streets.py` | `streets.npz` (11 MB) | Lower 48, 574,140 named streets: freeways, main roads and through streets, with the smallest ones only beside a big building. For drawing only, no number comes from them |
| County outlines | Census Bureau county outlines at 1:500,000, 2021, https://www2.census.gov/geo/tiger/GENZ2021/shp/cb_2021_us_county_500k.zip (shapefile, the last one with Connecticut's eight counties) | `scripts/build_counties.py` | `counties.json` (4.1 MB) | Lower 48, 3,108 counties. Against the full outlines, 9 of 219,145 buildings fall in the wrong state and 114 in the wrong county |
| State borders | Census Bureau, through the `us-atlas` package (public domain) | `scripts/build_data.py` | `states.json` | Lower 48 |
| Built up areas | Natural Earth 1:10m urban areas (public domain), https://www.naturalearthdata.com | `scripts/build_data.py` | `urban.json` | Lower 48 |
| Clock hours | OpenStreetMap time zone borders | `scripts/build_zones.py` | `zones.json` (0.1 MB) | 3,108 counties. A county split between two zones gets one of them |
| Map drawing | The layers above, in an equal area projection | `scripts/build_map.py` | `map/` (3.5 MB) | Lower 48 |

## National sources

| Key | What it is | Publisher and URL | Format, size | Date | Access |
| --- | --- | --- | --- | --- | --- |
| `eia860m` | Every US generator 1 MW and up: operating, planned (with planned online date), retired. Plant lat/lon, MW, fuel, status, balancing authority | EIA, https://www.eia.gov/electricity/data/eia860m/xls/october_generator2026.xlsx (older months move to `archive/xls/`; the script finds the newest) | xlsx, 14 MB | October 2026 data, released November 24, 2026. Downloaded December 15, 2026 and used for `data/app/plants.json` | script |
| `eia860` | Annual plant file: lat/lon, utility, balancing authority, grid voltage at the plant | EIA, https://www.eia.gov/electricity/data/eia860/xls/eia8602025.zip | zip of xlsx | 2025 final | script |
| `eia861` | Sales, revenue and customers by utility and class. Industrial revenue ÷ MWh gives each utility's industrial power price | EIA, https://www.eia.gov/electricity/data/eia861/zip/f8612025.zip ; older years now at `.../eia861/archive/zip/f861YYYY.zip` | zip of xlsx | 2025 final | script (tries 2025, then 2024, in both folders) |
| `lbnl` | Every project in every US interconnection queue through 2025: location (county), MW, type, status, dates | Berkeley Lab "Queued Up", https://eta-publications.lbl.gov/sites/default/files/2026-05/lbnl_ix_queue_data_file_thru2025.xlsx | xlsx, CC BY 4.0 | end of 2025 | script |
| `queues` | Live queues from CAISO, ERCOT, PJM, MISO, SPP, NYISO, ISO-NE, pulled from each ISO's own site | ISOs via the open source `gridstatus` Python library | CSV per ISO | live | script |
| `hifld` | Transmission lines, retail service territories (which utility serves a site), power plants, ISO regions, planning and control areas | HIFLD Open energy layers, now served by NASA: https://maps.nccs.nasa.gov/mapping/rest/services/hifld_open/energy/FeatureServer (layers 21, 26, 2, 28, 25, 23) | ArcGIS to GeoJSON | HIFLD's last release | script; failed here (IPv6 only host) |
| `territories` | Electric retail service territories: which utility serves a site | PNNL's hosted copy of the HIFLD layer, https://eedgis.pnnl.gov/arcgis/rest/services/Hosted/Electric_Service_Territories/FeatureServer/0 | ArcGIS to GeoJSON, simplified | HIFLD's last release | script; used for `utilities.json` |
| `service_areas` | Who serves where, from the 21 states that publish their own map of it | One address each, in `scripts/service_areas.json` | ArcGIS to GeoJSON, simplified to about 30 meters | 2009 to December 2026, by state | script; used for `service_areas.npz` |
| `substations` | Real substations with names and voltages | HIFLD Electric Power Substations as published by NOAA Marine Cadastre, https://marinecadastre.gov/downloads/data/mc/ElectricPowerSubstation.zip (fallback: NOAA's own service, https://imagery.coast.noaa.gov/arcgis/rest/services/OceanReports/ElectricPowerSubstations/MapServer) | zip (shapefile or gdb) | 2017 | script; the zip answered 404 here and the map service needs a token, so OpenStreetMap is the substation source |
| `osm_substations` | Substations mapped in OpenStreetMap, with names, operators and voltage tags | OpenStreetMap via Overpass, https://overpass-api.de/api/interpreter. Data © OpenStreetMap contributors, ODbL | JSON per state | live, December 2026 | script; used for `substations.json` (about 50 minutes for 49 states) |
| `osm_industrial` | Industrial land use areas, warehouses and factory buildings | OpenStreetMap via Overpass | JSON per state | live | script (slow, by name only) |
| `cbp` | Manufacturing (NAICS 31-33), warehousing (493, 4931) and trucking (484) establishments, jobs and payroll by county | Census County Business Patterns flat file, https://www2.census.gov/programs-surveys/cbp/datasets/2023/cbp23co.zip (the API now needs a key) | zip of CSV, cleaned to `data/clean/cbp2023_industry_by_county.csv` | 2023 | script |
| `rail` | Every rail line with owner (RROWNER1 to 3) and trackage rights. Tells the site report whether a site can get rail service and from which railroad | BTS/FRA North American Rail Network Lines, https://services.arcgis.com/xOi1kZaI0eWDREZv/ArcGIS/rest/services/NTAD_North_American_Rail_Network_Lines/FeatureServer/0 (data dictionary: https://doi.org/10.21949/1528950) | ArcGIS to GeoJSON, about 300,000 segments with Canada and Mexico, public domain | October 19, 2026 | script; used for `rail.json` |
| `intermodal` | Rail to truck terminals (trailer and container on flatcar). Distance to the nearest one matters for depots and distribution | BTS Intermodal Freight Facilities Rail TOFC/COFC, https://services.arcgis.com/xOi1kZaI0eWDREZv/ArcGIS/rest/services/NTAD_Intermodal_Freight_Facilities_Rail_TOFC_COFC/FeatureServer/0 | ArcGIS to GeoJSON, points, public domain | NTAD current | script; used for `rail.json` |
| `water` | Service area of every community water system (44,000+), with PWSID and population served. Answers "which water utility serves this site" | EPA ORD, https://github.com/USEPA/ORD_SAB_Model/raw/refs/heads/main/Version_History/PWS_Boundaries_Latest.zip (EPA's own GitHub); service: https://services.arcgis.com/cJ9YHowT8TU7DUyn/arcgis/rest/services/Water_System_Boundaries/FeatureServer | zip (shapefile or gpkg), public domain | Version 3, March 2026 | script; the app no longer uses it |
| `brownfields` | Brownfield properties assessed or cleaned up with EPA grants, with address and lat/lon. Former industrial land is often the cheapest place to put a factory or depot | EPA FRS ACRES layer, https://services.arcgis.com/cJ9YHowT8TU7DUyn/ArcGIS/rest/services/FRS_INTERESTS_ACRES/FeatureServer/0 | ArcGIS to GeoJSON, 44,788 records on December 15, 2026, EPA public domain | updated weekly (source revised May 2026) | script; the app no longer uses it |
| `flood` | FEMA 100 year flood zones (SFHA, zones A and V) inside each preset market box. A site in one needs flood insurance and raised floors | FEMA National Flood Hazard Layer from FEMA's own service, https://hazards.fema.gov/arcgis/rest/services/public/NFHL/MapServer/28 (fallback: NASA's HIFLD copy, https://maps.nccs.nasa.gov/mapping/rest/services/hifld_open/national_flood_hazard/FeatureServer/5). Map viewer: https://msc.fema.gov/portal/search | ArcGIS to GeoJSON, one file per market, public domain | NFHL current, downloaded December 15, 2026 | script; used for `flood/` |
| `gas` | Natural gas pipelines with operator and type (interstate, intrastate), gas utility service territories, compressor stations and market hubs. For sites that need gas for backup generation or process heat | Pipelines: EIA's file as hosted by USDOT, https://geo.dot.gov/server/rest/services/hosted/Natural_Gas_Pipelines_US_EIA/FeatureServer/0 (January 2020 vintage). The rest: HIFLD Open energy layers on NASA's server (script picks them by name) | ArcGIS to GeoJSON, public domain | 2020 (pipelines), HIFLD's last release (others) | script |
| `ports` | Top 150 US ports by tonnage (total, domestic, foreign, imports, exports) with the area each port covers, and the interstates and freeways of the National Highway System (functional classes 1 and 2) | Ports: U.S. Army Corps of Engineers' own service, https://services7.arcgis.com/n1YM8pTrFmm7L4hs/ArcGIS/rest/services/Principal_Ports/FeatureServer/0. Highways: FHWA via BTS, https://services.arcgis.com/xOi1kZaI0eWDREZv/ArcGIS/rest/services/NTAD_National_Highway_System/FeatureServer/0 (dictionary: https://doi.org/10.21949/1529838) | ArcGIS to GeoJSON, public domain | Ports 2023 tonnage; NHS August 8, 2025 | script |
| `egrid` | What every US power plant made its electricity from in 2023, added up by region, and the regions' borders | EPA eGRID2023, revision 2, https://www.epa.gov/system/files/documents/2025-06/egrid2023_data_rev2.xlsx and https://www.epa.gov/system/files/other-files/2025-01/egrid2023_subregions.zip | xlsx (21 MB) and shapefile (57 MB), public domain | 2023, released June 2025. No newer year was out in December 2026 | script |
| `rates` | Average residential, commercial and industrial power price for every utility, with the zip codes it serves. Lets the site report say what power costs at an address | NREL on OpenEI, https://data.openei.org/files/8563/iou_zipcodes_2024.csv and https://data.openei.org/files/8563/non_iou_zipcodes_2024.csv (page: https://catalog.data.gov/dataset/u-s-electric-utility-companies-and-rates-look-up-by-zip-code-2024) | CSV, CC BY 4.0 | 2024 (built from EIA-861) | script. Note: OpenEI's tariff database (URDB) needs an API key, so it is left out |
| `qcew` | Jobs, average weekly wage and location quotient by county for manufacturing (31-33), warehousing (493), trucking (484) and all private work. Tells a site team what labor costs and how deep the pool is | BLS QCEW open data, `https://data.bls.gov/cew/data/api/{year}/{quarter}/industry/{code}.csv` (guide: https://www.bls.gov/cew/additional-resources/open-data/csv-data-slices.htm) | CSV, public domain. Script writes `data/clean/qcew_county_<year>q<q>.csv` | newest quarter (script searches back) | script |
| `parcels` | Industrial parcels with acreage, land and building value, year built. All of New Jersey's MOD-IV property class 4B and all Allegheny County parcels (filter CLASSDESC to INDUSTRIAL). The app no longer uses them | NJ: NJ Office of GIS statewide composite, https://services2.arcgis.com/XVOqAjTOJ5P6ngMu/arcgis/rest/services/Parcels_Composite_NJ_WM/FeatureServer/0 (owner names redacted by state law). Allegheny: county assessments on WPRDC, https://data.wprdc.org/dataset/property-assessments (file `assessments.csv`), placed with WPRDC's parcel centroids, https://data.wprdc.org/dataset/parcel-centroids-in-allegheny-county-with-geographic-identifiers (March 2025) | ArcGIS to GeoJSON; CSV | NJ edited August 2026; Allegheny assessments monthly (December 1, 2026) | script |
| `frs` | Every EPA regulated facility with NAICS and lat/lon. Filtered to factories, warehouses and trucking: the best free national list of real industrial sites | EPA Facility Registry Service, https://ordsext.epa.gov/FLA/www3/state_files/national_single.zip (page: https://www.epa.gov/frs/frs-facilities-state-single-file-csv-download) | zip of CSV, cleaned to `data/clean/frs_industrial_facilities.csv` (54 MB, not in git) | current | script; trains the factory and warehouse models |
| `gazetteer` | Where the middle of every city, town and township is, how big it is, and the outlines of the townships, to check the towns below | US Census Bureau, https://www2.census.gov/geo/docs/maps-data/data/gazetteer/2024_Gazetteer/2024_Gaz_place_national.zip and https://www2.census.gov/geo/docs/maps-data/data/gazetteer/2024_Gazetteer/2024_Gaz_cousubs_national.zip ; outlines: https://www2.census.gov/geo/tiger/GENZ2024/shp/cb_2024_us_cousub_500k.zip | zipped text and shapefile, public domain | 2024 | script |
| (by hand) | Towns with population, and ZIP codes with their location, for the place search | GeoNames, https://www.geonames.org. Its own download server is blocked from the cloud, so this copy comes through two npm packages that repackage it: `all-the-cities` 3.1.0 (published March 2020) and `zipcodes` 8.0.0 (October 2018). Steps are at the top of `scripts/build_towns.mjs` | npm tarballs, CC BY 4.0 | 2020 and 2018. A fresh copy of `cities1000.zip` and `US.zip` from GeoNames would bring populations up to date | by hand |

## Who serves where: the states' own maps

The national outlines name the right utility for 85% of the buildings in these states (`scripts/check_serving.py`), so a state's own map decides wherever there is one that may be passed on. Looked up on December 24 and 25, 2026. None of them is a legal description, and every one says so.

| State | From | As of | Terms, in short |
| --- | --- | --- | --- |
| Arizona | [Corporation Commission](https://www.arcgis.com/home/item.html?id=ac81d4945b744e598fa922d8f3a13024) | December 2026 | None stated |
| Arkansas | [GIS Office](https://gis.arkansas.gov/metadata/HTML/asdi.utilities.ELECTRIC_UTILITY_TERRITORY_export.html) | 2009 | A disclaimer. The state means "to facilitate dissemination of public data". Its unfinished patches count as unknown |
| Idaho | [State of Idaho](https://www.arcgis.com/home/item.html?id=88b876b91ca14dc6b94d7794522c7373) | October 2024 | "To be used for reference only, accuracy not guaranteed" |
| Indiana | [Utility Regulatory Commission](https://www.arcgis.com/home/item.html?id=9573d22f7d544b6d82e4c4c483868d52) | December 2026 | A disclaimer. The state's GIS office says its data "are not subject to licensing or royalties" |
| Iowa | [Utilities Commission](https://iuc.iowa.gov/regulated-industries/electric/electric-service-area-boundary-map) | November 2026 | CC BY |
| Kansas | [Corporation Commission](https://www.arcgis.com/home/item.html?id=ae6d07b64df14fd3874d8823afbcfde2) | May 2025 | CC0 |
| Kentucky | [Public Service Commission](https://www.arcgis.com/home/item.html?id=4b3dabc379344a39bd4a4c320a00c506) | December 2026 | CC0, with credit asked for |
| Maine | [Public Utilities Commission](https://www.maine.gov/mpuc/regulated-utilities/electricity/map/index) | 2020 | "Public Access" |
| Massachusetts | [MassGIS](https://www.mass.gov/info-details/massgis-data-public-utility-service-providers) | October 2025 | "May be used by anyone for their purposes" |
| Minnesota | [Geospatial Information Office](https://www.arcgis.com/home/item.html?id=f1b545bcc02f42fcb9b9eada85c32494) | January 2026 | "The right to use it for any purpose" |
| Mississippi | [Public Service Commission](https://mpsc-mississippi.opendata.arcgis.com/datasets/5a08ea9c3f6140479260f1f15e115bd1/explore?layer=4) | November 2026 | A disclaimer. Cancelled areas are left out |
| Nebraska | [State GIS Shared Services](https://gis.ne.gov/portal/home/item.html?id=10bcb44a24714a84acf47bb2a853f96f) | 2020 | A disclaimer |
| Nevada | [Division of Minerals](https://www.arcgis.com/home/item.html?id=2c5aab18f94547609dc35c2a2d63a0be) | July 2025 | None stated. NV Energy's part comes from the national outlines, which know its two companies apart |
| Ohio | [Public Utilities Commission, served by the state's transportation department](https://tims.dot.state.oh.us/ags/rest/services/Boundaries/PUCO_Electric_Service_Areas/MapServer) | 2025 | "Deemed to be public information". It draws no city utilities, so those come from the national outlines |
| Oregon | [Department of Energy](https://www.arcgis.com/home/item.html?id=2102826e218c4d36a24583613df76f0c) | August 2025 | A disclaimer, and commercial use is named as fine |
| South Carolina | [Emergency Management Division](https://www.arcgis.com/home/item.html?id=58ae1e0050784ac38ad160d3f8d74934) | February 2026 | A disclaimer. The co-ops' layer wins over the big companies', and city utilities come from the national outlines |
| South Dakota | [Public Utilities Commission](https://puc.sd.gov/energy/electricmaps/) | November 2026 | A disclaimer |
| Utah | [Geospatial Resource Center](https://www.arcgis.com/home/item.html?id=92916071272248d48dcd546dd2ec72ec) | January 2024 | CC BY 4.0 |
| Vermont | [Department of Public Service](https://www.arcgis.com/home/item.html?id=3c32cb858027401a8505fc4b04848544) | 2020 | A disclaimer |
| Virginia | [Department of Energy](https://www.arcgis.com/home/item.html?id=f00fa3b9523945eea63e5fa17a0826ac) | 2022 | Whoever uses it has to name the source and say what they changed |
| Washington | [Utilities and Transportation Commission](https://www.arcgis.com/home/item.html?id=33b52fe491e349f096df494bcb73c328) | September 2021 | "As is". The state stopped updating it in 2024 |

Looked at and left out:

- Wisconsin's map is for noncommercial use only, by the terms of its Public Service Commission. An email could change that.
- Michigan's asks whoever uses it to cover the state's legal costs, which nobody here can promise on the owner's behalf.
- New Jersey's is from 2003, and has to be passed on in its own coordinate system with all of its metadata.
- Texas and Colorado mark theirs as licensed from Platts, for named people only.
- California's is a copy of the national outlines. New York's is from 2016 and leaves out the four co-ops.
- Delaware's stands on a test server that the state hasn't opened. Maryland's guesses by census tract.
- Georgia, Florida, Oklahoma, Missouri, North Dakota, Wyoming and Louisiana only publish pictures. Montana's and New Mexico's only draw the co-ops, over the cities too.
- The other states had none that turned up.

Six business parks and old bases run an electric grid of their own, which none of the maps show. `poprocks/serving.py` keeps a
box around each. The app names the park's utility as the most likely one, and the utility around it as the other to try.

| Place | Who runs the grid | Said by |
| --- | --- | --- |
| Devens, Massachusetts | Devens Utilities | https://devenscommunity.com/business-services/utilities |
| The Navy Yard, Philadelphia | PIDC, which owns the site | https://navyyard.org/?p=3472 |
| Mare Island, Vallejo, California | Island Energy, a part of Pittsburg Power Company | [Its own safety plan, 2021](https://pitsbuca.prod.govaccess.org/home/showpublisheddocument/16810/638641621175870000) |
| Brunswick Landing, Maine | Midcoast Regional Redevelopment Authority | [Its 2025 report to the legislature](https://lldc.mainelegislature.org/Open/Rpts/hc107_m23m35_2025.pdf) |
| MidAmerica Industrial Park, Oklahoma | Grand River Dam Authority | [The park's own sheet](https://maip.com/images/docs/MAIP-One-page-Updated-Sept-26-002.pdf) |
| GlobalFoundries, Essex Junction, Vermont | GF Power | Its January 2025 talk to the Vermont legislature |

## How to reach each utility (added December 25, 2026)

`data/truth/contacts.csv` has a row for every utility the app can name, once per state it serves: a phone number, what the
utility says the number is for, the words around it, the page that prints it, the page about new or bigger service, and the month
it was read. Everything in it was read on the utility's own website, or its city's or parent company's. Those pages are the
source, and each row names its own.

| Of the 219,145 buildings | Share |
| --- | --- |
| Get a phone number for their utility | 98.1% (215,087) |
| Get a line the utility gives for new service or for businesses | 74.3% (162,811) |
| Get a page about new service or business service | 96.5% (211,524) |
| Get at least a page or the utility's website | 99.9% (218,926) |

- **How it was checked.** A second reader went over the 260 biggest rows and corrected them. For all of them, a script opened
  the page again and looked for the number: 2,108 of the 2,214 were there. The other 106 are on pages a script
  can't open or that need a browser to show their text, so those were only seen by a reader. A number that was only
  found in a search result or an undated copy of a page was left out.
- **How it held up.** Six readers who hadn't seen the list went over 240 numbers picked at random and found none on another utility's
  page. They did find labels that claimed too much, so nine more went over 534 of the 583 numbers marked for new service or
  businesses. One was the water desk (Kansas City, Kansas) and eight were only the office's general line. All are fixed.
- **What is left.** 168 utilities have no number, 4,058 buildings in all. The biggest are Duquesne Light in Pittsburgh (791
  buildings), RG&E in Rochester (549) and Central Hudson (287), then small cities and co-ops. Most of their sites turn away
  automated readers, so someone has to open them by hand. The app says it has no number and links the site.
- **What only helped to look.** The websites in PNNL's copy of the national territories (`territories` below) and OpenEI's utility
  pages, https://openei.org/wiki/Utility_Companies, gave a first address to try. Their phone numbers are years old and are not used.
  Area codes were held against the list of the North American Numbering Plan, https://reports.nanpa.com/public/npa_report.csv.
- **Staying right.** Numbers change. `python scripts/build_contacts.py --check` opens every page again and lists the ones that lost
  their number.

## Land, sun and factory energy (added December 24, 2026)

All of these can be reached from the cloud without an account.

| Source | URL | Format | Date | License |
| --- | --- | --- | --- | --- |
| ESA WorldCover 10 m land cover, version 200. Read at 40 m from the overviews inside each file | `https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/map/` | Cloud optimized GeoTIFF, 3 degree tiles | 2021 | CC BY 4.0 |
| Terrain Tiles, zoom 10, about 110 m a pixel | `https://s3.amazonaws.com/elevation-tiles-prod/terrarium/` (page: https://registry.opendata.aws/terrain-tiles/) | PNG tiles | USGS 3DEP and others | Public domain in the US |
| Overture Maps land use and airports, areas of about 15 hectares and up | `s3://overturemaps-us-west-2/release/2026-12-16.0/theme=base/` | GeoParquet | December 16, 2026 release | ODbL |
| Overture Maps buildings of about 5,000 square meters and up, to drop land that has been built on since 2021 | `s3://overturemaps-us-west-2/release/2026-12-16.0/theme=buildings/` | GeoParquet | December 16, 2026 release | ODbL |
| Overture Maps building outlines, heights and names, buildings of about 50,000 square feet and up | `s3://overturemaps-us-west-2/release/2026-12-16.0/theme=buildings/` | GeoParquet | December 16, 2026 release | ODbL |
| Overture Maps streets, the named ones, freeways down to small streets beside big buildings | `s3://overturemaps-us-west-2/release/2026-12-16.0/theme=transportation/` | GeoParquet | December 16, 2026 release | ODbL |
| Overture Maps street addresses beside those buildings | `s3://overturemaps-us-west-2/release/2026-12-16.0/theme=addresses/` (from the National Address Database and OpenAddresses) | GeoParquet | December 16, 2026 release | Mostly public domain, each source listed by Overture |
| EIA Commercial Buildings Energy Consumption Survey: electricity a square foot in warehouses, distribution centers and cold storage (table C22) and by end use (table E6) | https://www.eia.gov/consumption/commercial/data/2018/ce/pdf/c22.pdf and https://www.eia.gov/consumption/commercial/data/2018/ce/pdf/e6.pdf | Tables, typed into `poprocks/plants.py` | 2018 | Public domain |
| Hines on the electrical service warehouses were built with, by size | https://www.hines.com/the-point/product-types/do-industrial-tenants-need-more-power | Web page, typed into `poprocks/service.py` | 2026 | Quoted |
| 210 real buildings and the service their listings say they have, to test the guess, to set the one for factories and to show beside it | Each row of `data/truth/services.csv` names its own listing | 168 listing pages and PDF flyers from brokers, cities and development agencies, and 19 buildings from lists that a state or a town publishes (`list` says whose), with the exact words kept and anything added up said in `note`. `building` is the spot of the 113 that are surely on the map. 140 came from flyers that were each read twice, separately, and only went in where both readings agree. A flyer that gives no volts is read as 480, and says so | 2019 to 2026 | Quoted |
| National Grid's average time to connect a customer in Massachusetts, by size | https://www.nationalgridus.com/media/pdfs/your-account/cm10810-ma-electric-connections-project-durations-chart.pdf | PDF, typed into `poprocks/waits.py` | September 2025 | Quoted |
| EPRI on how long utilities quote for a megawatt or more, and for lines and substations | https://restservice.epri.com/publicdownload/000000003002030647/0/Product | PDF, typed into `poprocks/waits.py` | July 2024 | Quoted |
| PG&E's average days from application to power on, by kind of job, and to finish a new or upgraded circuit or a substation upgrade (433 days when the grid behind a customer had to grow), as filed with California's utility commission (pages 5 to 7) | https://docs.cpuc.ca.gov/PublishedDocs/Efile/G000/M621/K646/621646142.PDF | PDF, typed into `poprocks/waits.py` | September 30, 2026, for January 2023 to June 2026 | Quoted |
| Southern California Edison's average working days from application to power on and how far they spread, by kind of job (table 4: 338 days, give or take 192, with street line work) | https://docs.cpuc.ca.gov/PublishedDocs/Efile/G000/M604/K030/604030059.PDF | PDF, typed into `poprocks/waits.py` | April 1, 2026, for January 2023 to December 2025 | Quoted |
| San Diego Gas & Electric's average working days from a finished application to power on, by kind of job (page 20) | https://docs.cpuc.ca.gov/PublishedDocs/Efile/G000/M621/K013/621013150.PDF | PDF, typed into `poprocks/waits.py` | September 30, 2026, for January 2023 to June 2026 | Quoted |
| The state's own rule for turning those working days into calendar days, 4.8 to a week (decision 24-09-020, note 39) | https://docs.cpuc.ca.gov/PublishedDocs/Published/G000/M540/K806/540806654.PDF | PDF | September 2024 | Quoted |
| National Laboratory of the Rockies on how long utilities take to strengthen the grid | https://docs.nlr.gov/docs/fy26osti/96783.pdf | PDF, typed into `poprocks/waits.py` | May 2026 | Quoted |
| Berkeley Lab's median months from asking for a solar or battery hookup to switching it on, by state and size | https://eta-publications.lbl.gov/sites/default/files/2026-09/der_interconnection_timelines_and_costs_2026_final_main_report.pdf | PDF, typed into `poprocks/waits.py` | Projects from 2020 to 2024 | Quoted |
| Time zone borders from OpenStreetMap, inside the `timezonefinder` package | https://github.com/jannikmi/timezonefinder | Python package | 2026 | ODbL |
| NASA POWER daily sunlight on flat ground, for the dull days | `s3://nasa-power` (page: https://power.larc.nasa.gov/) | Zarr | January 2001 to September 2026 | Public domain |
| NASA POWER hourly climatology: sunlight on flat ground and air temperature | `s3://nasa-power` (page: https://power.larc.nasa.gov/) | Zarr | 2001 to 2020 averages | Public domain |
| EIA Manufacturing Energy Consumption Survey: electricity by industry and end use (table 5.3) floor space (table 9.1) and total use (table 11.1) | https://www.eia.gov/consumption/manufacturing/data/2022/ | Tables, typed into `poprocks/plants.py` | 2022 | Public domain |
| BlueOval SK in Glendale, Kentucky: 260 MW from the state utility commission's order, and two buildings of 4.1 and 4.4 million square feet from the Department of Energy's environmental assessment | https://psc.ky.gov/PSCSCF/2023%20cases/2023-00123/20231218_PSC_ORDER.pdf and https://www.energy.gov/sites/default/files/2023-03/2023_03_02_LPO-BlueOvalSK_EAv6.0_signed.pdf | PDFs, typed into `poprocks/plants.py` | 2023 | Public record |
| Panasonic Energy in De Soto, Kansas: 200 to 250 MW from Evergy's testimony, as the Kansas City Star reported it, 4.7 million square feet from Panasonic | https://www.yahoo.com/news/panasonic-plant-require-much-power-103000534.html and https://energy.na.panasonic.com/news/powering-progress-panasonics-new-ev-battery-facility | Web pages, typed into `poprocks/plants.py` | 2023 and 2025 | Quoted |
| AEP Ohio's 500 MW for two Intel fabs, mentioned beside the chip plant estimate | https://www.wosu.org/politics-government/2024-08-02/electric-build-up-for-intel-will-cost-95-million-all-of-aep-ohios-customers-could-be-on-the-hook | Web page | | Quoted |
| Energy by step in a battery cell line (Yuan and others, 2017), as tabled by Liu and others, 2021 | https://pmc.ncbi.nlm.nih.gov/articles/PMC8050716 | Table, typed into `poprocks/plants.py` | 2017 and 2021 | Open access, quoted |
| Berkeley Lab, Speed to Power: how long utility studies and line extensions take (page 5, note 9) | https://eta-publications.lbl.gov/sites/default/files/2026-06/lbnl_large_loads_speed_to_power_final_1.pdf | PDF | June 2026 | Quoted |

NLCD, the USGS land cover map, was the first choice but its server can't be reached from the cloud.
WorldCover misses small wetlands and says nothing about soil, and the app says so.

## Metered buildings (added December 24, 2026)

What real buildings draw, to hold the app's estimates against. Script: `meters`, then
`scripts/build_meters.py`. `scripts/benchmark_meters.py` prints the comparison.

| Source | URL | Coverage | Date | Terms |
| --- | --- | --- | --- | --- |
| California Energy Commission, building energy benchmarking (AB 802) | https://www.energy.ca.gov/sites/default/files/2026-09/2025_Download_ADA.xlsx, and the 2022 to 2024 files listed in the script | Excel, one file a year. California, 50,000 square feet and up, 6,033 kept: 4,711 from the 2025 file, and 1,322 whose newest report is in an older one | 2022 to 2025 | Free for public use with credit to the Energy Commission, not for sale |
| Seattle, building energy benchmarking | https://cos-data.seattle.gov/resource/teqw-tu6e.csv | CSV. 82 kept | The newest year each building filed, 2022 on | Public domain |
| New York City, Local Law 84 | https://data.cityofnewyork.us/resource/5zyy-y8am.csv | CSV. 572 kept | 2022 to 2025 | None stated |
| Denver, building energy benchmarking | `https://www.arcgis.com/sharing/rest/content/items/<id>/data`, the ids are in the script | Excel, one file a year. 349 kept | 2023 to 2025 | As is |
| Philadelphia, building energy benchmarking | https://hub.arcgis.com/api/v3/datasets/236455b7f9e94603a1e2466d4e5b82e3_0/downloads/data | CSV. 126 kept | 2024 | As is. The city "reserves all rights in the database" and asks users to hold it harmless |
| Department of Energy, Industrial Training and Assessment Centers database | https://itac.university/storage/ITAC_Database.zip | Excel. Visits by engineers to factories and warehouses, no names. 6,444 kept, 5,496 with the peak they are billed for | 2010 on | None stated |
| EIA, Commercial Buildings Energy Consumption Survey, one row a building | https://www.eia.gov/consumption/commercial/data/2018/xls/cbecs2018_final_public.csv, and the 1986 to 1995 files listed in the script | CSV and text. 1,045 warehouses kept, no places. 452 say what the year's highest peak was | 2018, 1995, 1992, 1989 and 1986 | Public domain |
| 17 warehouses known to run on robots, cranes or shuttles, and what each one's meter says | Each row of `data/truth/robot_warehouses.csv` names the page about its robots and the one with its power | Typed by hand, with the exact words kept. Most of the meters are in California's file, and the rest are from New York City, Massachusetts, Tallahassee's bond report and a newspaper's records request in Washington | 2025, and 2022 for Staten Island | Quoted |

What comes out, all in git:

- `data/clean/metered_buildings.csv`: 7,162 warehouses and factories. 5,385 are matched to a building in the app, by
  address and coordinates together, or by one of them when the size agrees or nothing speaks against it. Checked
  against county address points and city building records, about 1 match in 100 is the wrong roof. In New York City it
  is 1 in 10.
- `data/clean/metered_plants.csv`: 6,444 visits to factories and warehouses, by industry code.
- `data/clean/metered_survey.csv`: 1,045 warehouses from the national survey.
- `data/truth/robot_warehouses.csv`: 9 robot warehouses, 7 with robots in one part, and 1 cold store. `sqft` is the roof,
  the size the app knows. `floors_sqft` is every level together, where somebody published it.

Read them with these in mind:

- A meter says what a building draws, not how big its electrical service is.
- The size is the one on the owner's report. Some owners leave out the upper floors of a robot warehouse.
- California doesn't check that a report has every meter in the building, so its lowest figures may be part of one.
- California and Seattle let factories off reporting, so a "Factory" there is one that reported anyway.
- The Department of Energy only visits small and middle sized plants. Nearly all pay between $100,000 and $3.5 million
  a year for energy.
- Its peak is a typical month's. EIA's is the highest of the year.
- EIA stopped asking for the peak after 1995, so those buildings had older lights and no robots.
- Left out: anything the owner estimated, buildings with less than a year on the meter where the file says so, and
  figures that can't be right (under 0.25 kWh a square foot, over 100 in a warehouse, over 1,000 in a factory). Also
  buildings a newer report calls something else, and New York City's "maximum demand", which the city says is the
  highest of any one meter and not the building's peak.

What it said about the app's estimates on December 24, 2026, before the plan was changed to follow it:

| Kind | Real, all electricity over all floor | The middle one | The app |
| --- | --- | --- | --- |
| Ordinary warehouse, kWh a square foot a year | 3.5 to 5.3 by place, 5.7 in the survey | 2.0 to 4.2, 3.4 in the survey | 5.3 |
| Cold storage | 14.5 to 24.7 | 14.7 to 24.2 | 29.6 |
| Robots and machinery | 24.3 | 17.4 | 22.0 |
| Vehicles and parts | 36.5 | 28.4 | 33.7 |
| Metal parts | 28.6 | 20.4 | 23.8 |
| Electronics assembly | 28.9 | 25.9 | 40.7 |
| Food | 49.0 | 52.8 | 77.9 |
| Robot warehouse, for each square foot of roof | 29.1 | 28.3 | 7.8 |
| Robot warehouse, for each square foot on every floor | 9.8 | 8.6 | 7.8 |

The robot warehouses are nine, and eight of them are Amazon's with robots on several floors. The app only knows the roof.

What changed in `poprocks/plants.py`: factories now take the middle peak of the plants that never stop, less for each
square foot as they get bigger. Robot warehouses use 8.6 kWh on one level and 28.3 on several. Cold stores peak at 1.6
times their average instead of twice. `benchmark_meters.py` prints the plan of today beside the same meters.

Looked at and not used:

- Massachusetts (Large Building Energy Reporting): 1,172 rows, but many show one meter of several, and some sizes are
  a tenth of the real building.
- Minnesota, Columbus and Miami only show electricity on maps run by a company whose terms bar automated copying. Ask
  the state and the cities for the files instead. Minnesota's law calls the data public.
- Four more warehouses that looked like robots but have no page saying so about that building: Amazon in Beaumont,
  Nordstrom in Riverside, Albertsons in Brea and Amazon's sorting center in Tracy, where the robots carry parcels.
- San Jose, Washington DC, Boston and Montgomery County have 20 to 72 such buildings each. Good for a later round.
- EnerNOC's open data is for non-commercial use, and the same curve is filed under a mall and under factories.

## Permits that name a building's electrical service (added December 24, 2026)

Script: `scripts/build_permits.py fetch`, then `match`. The cities, the address each one answers at and what its columns
are called are in `scripts/permit_cities.json`. Only permits whose words name 600 amps or more were asked for.

| Source | Permits used |
| --- | --- |
| [Seattle](https://cos-data.seattle.gov/d/c4tj-daue) | 25 |
| [Los Angeles, 2020 on](https://data.lacity.org/d/ysqd-apz7) | 66 |
| [Los Angeles, 2010 to 2019](https://data.lacity.org/d/yaaf-cyfa) | 63 |
| [Los Angeles, before 2010](https://data.lacity.org/d/h8me-eag6) | 53 |
| [Chicago](https://data.cityofchicago.org/d/ydr8-5enu) | 74 |
| [New Orleans](https://data.nola.gov/d/72f9-bi28) | 4 |
| [New York City](https://data.cityofnewyork.us/d/dm9a-ab7w) | 47 |
| [New York City, service switches of each job](https://data.cityofnewyork.us/d/xmmq-y7za) | 49 |
| [Mesa](https://citydata.mesaaz.gov/d/dzpk-hxfb) | 31 |
| [Austin](https://datahub.austintexas.gov/d/3syk-w9eu) | 32 |
| [Dallas](https://www.dallasopendata.com/d/e7gq-4sah) | 41 |
| [Montgomery County](https://data.montgomerycountymd.gov/d/qxie-8qnp) | 3 |
| [Baton Rouge](https://data.brla.gov/d/7fq7-8j7r) | 7 |
| [Cleveland](https://services3.arcgis.com/dty2kHktVXHrqO8i/arcgis/rest/services/Building_Permits/FeatureServer/0) | 9 |
| [Detroit](https://services2.arcgis.com/qvkbeam7Wirps6zC/arcgis/rest/services/bseed_trades_permits/FeatureServer/0) | 9 |
| [Fort Worth](https://services5.arcgis.com/3ddLCBXe1bRt7mzj/arcgis/rest/services/CFW_Open_Data_Development_Permits_View/FeatureServer/0) | 6 |
| [Irving](https://services3.arcgis.com/OfsJXUlu8pSkbl7B/arcgis/rest/services/Commercial_Permits_Issued_2_15_22_Present/FeatureServer/0) | 6 |
| [Philadelphia](https://opendataphilly.org/datasets/licenses-and-inspections-building-and-zoning-permits/) | 106 |
| [Boston](https://data.boston.gov/dataset/approved-building-permits) | 21 |
| [Buffalo](https://data.buffalony.gov/d/9p2d-f3yt) | 27 |
| [Cambridge](https://data.cambridgema.gov/d/hvtc-3ab9) | 1 |
| [Baltimore, 2015 to 2018](https://services1.arcgis.com/UWYHeuuJISiGmgXx/arcgis/rest/services/Housing_and_Building_Permits__2015_to_2018/FeatureServer/0) | 11 |
| [Baltimore, 2019 on](https://baltegis.baltimorecity.gov/mapping/rest/services/Housing/DHCD_Open_Baltimore_Datasets/FeatureServer/3) | 26 |
| [Somerville](https://data.somervillema.gov/d/nneb-s3f7) | 1 |
| [Providence](https://data.providenceri.gov/d/ufmm-rbej) | 3 |
| [Tucson, by issue date](https://gis.tucsonaz.gov/public/rest/services/PublicMaps/PermitsCode/MapServer/81) | 7 |
| [Tucson, all](https://gis.tucsonaz.gov/public/rest/services/MapTucsonSearches/PermitCodeSearch/MapServer/1) | 17 |
| [Tempe](https://services.arcgis.com/lQySeXwbBg53XWDi/arcgis/rest/services/building_permits/FeatureServer/0) | 5 |
| [Aurora](https://ags.auroragov.org/aurora/rest/services/OpenData/MapServer/44) | 10 |
| [Phoenix](https://mapportal.phoenix.gov/pds/rest/services/ShapePHX/ShapePHXPermitsPoints_DL/MapServer/0) | 1 |
| [Las Vegas](https://services1.arcgis.com/F1v0ufATbBQScMtY/arcgis/rest/services/BuildingPermits_MapData/FeatureServer/0) | 1 |
| [Pittsburgh](https://data.wprdc.org/dataset/pli-permits) | 2 |
| [Cook County](https://datacatalog.cookcountyil.gov/d/6yjf-dfxs) | 7 |

Philadelphia "reserves all rights in the database" on the page of its permits and asks users to hold it harmless, without saying
whether they may pass the records on. Ask the city before selling anything made with them. Los Angeles files its permits
under CC BY 4.0, though the link beside the credit goes to the noncommercial version.

Kept in `data/clean/service_permits.csv`: 771 permits at 585 buildings, with the city's own words. Every permit found at one of
our buildings was read twice, each time without seeing the other reading, and only stays where both say that it is the
building's main service and give the same amps, count and volts. `covers` is "building" when both say it feeds all of
it. Phone numbers, emails and names were taken out of the words.

`scripts/build_records.py` puts them in `data/app/records.json`, beside the metered buildings above. It leaves out 11
buildings whose permits show they are homes or hotels, and permits whose words don't show the amps. It also adds four robot
warehouses from `data/truth/robot_warehouses.csv` whose meters were made public somewhere else, which brings the metered
buildings in the app to 5,389.

Read them with these in mind:

- Two in three don't say the volts. The app takes 480, which is what a service this big usually has, and says so.
- New York's switches say how many there are of 601 to 1,200 amps and of more than that, and the filer's note beside them
  often gives the amps. Each building has the one filing that names the most, as the least the building has. Where
  the note is silent, the smaller end of the range counts.
- A permit for a part that leaves out the volts counts at 208, the lowest they could be, since it only says what is there at
  least.
- A permit says what was approved. The service can have changed since, so the newest one counts and the year is shown.
- Maricopa County's permits were looked at and left out, because its terms don't allow commercial use.

## Solar already on a roof (added December 25, 2026)

The big arrays that lie on one of the app's buildings. Script: `solar`, then `scripts/build_solar.py`, which writes
`data/clean/roof_solar.csv`: 388 roofs with 917 MW of panels. `scripts/build_records.py` takes them into the app.

| Source | URL | Coverage | Date | Terms |
| --- | --- | --- | --- | --- |
| New Jersey Department of Environmental Protection, large solar behind a customer's own meter | https://mapsdep.nj.gov/arcgis/rest/services/Features/Utilities/MapServer/22 | GeoJSON, the outline of every array of about a megawatt and up. 164 roofs | December 2026 | May be copied and passed on with the state's sentence, which is in CREDITS.md |
| US Geological Survey and Lawrence Berkeley National Laboratory, US Large-Scale Solar Photovoltaic Database | https://energy.usgs.gov/uspvdb/assets/data/uspvdbGeoJSON.zip | GeoJSON, arrays of a megawatt and up drawn from aerial photos, those marked rooftop. 224 roofs that New Jersey's file doesn't have | April 2026 | Public domain |

Read them with these in mind:

- An array counts when at least half of it lies on the roof, and when the roof could hold that many panels.
- New Jersey's arrays feed the building under them. Eight in the survey are community solar, which feeds the neighbors.
  For the other 216 nobody says, and the app says that too.
- It is only a fact on the page. A plant that shares its roof with a solar farm doesn't have a bigger service for it, so
  the guess at its amps stays as it is.
- Left out: the lists of Illinois, Connecticut and Pennsylvania, whose pages say nothing about reuse, and New York's, which
  doesn't say what is on a roof and what is in a field.

## Power contracts (added December 25, 2026)

`data/truth/contracts.csv`: 184 buildings and the power that a utility or New York State promised someone there, each with
the exact words, the year and a link. Typed and matched by hand from public papers. `is` says what the number covers.

| Source | URL | Coverage | Date | Terms |
| --- | --- | --- | --- | --- |
| Kentucky Public Service Commission, special contracts filed by the utilities | https://psc.ky.gov/tariffs/Electric/ | 19 plants. For 10 the contract covers all of the plant's power (`all`), for 9 a part of it or a lowest amount (`least`) | 2003 to 2025 | None stated. Public filings, quoted in a few words with a link to each |
| New York Power Authority, ReCharge NY and the other programs that sell state power to businesses | https://data.ny.gov/d/mkqe-r4dx and https://data.ny.gov/d/fu56-qujc | 165 buildings (`share`) | 2026 | OPEN-NY Terms of Use, may be reused |

Read them with these in mind:

- A contract is about power, not about amps. The app turns it into amps at 480 volts, leaving the same room a service needs.
- A contract for all of a plant's power sets the amps. The ones for a part only raise the guess.
- New York's share is a piece of what a business draws, and the state notes that power set aside is not always under contract or
  used. It is a fact on the page and changes nothing else.
- New York's files name a business and a town, not a building. The street comes from the EPA's Facility Registry or from the
  Power Authority's own papers. A business with several buildings in reach was left out, and so were requests still pending.
- Left out in Kentucky: contracts from before 2003, ones for backup power or an expansion, and ones whose numbers are blacked out.

## Who owns each building (added December 25, 2026)

`data/owners.db` (17 MB): for 89,144 buildings, what a parcel map says of the lot under the middle of the building. 80,930 name
a company or a public body, 6,931 belong to a private person and 1,238 are split between several owners. For the last 45 the
county gives only a stand-in, such as "property owner". Built by `scripts/build_owners.py` from the 91 maps below, whose columns
are in `scripts/owner_sources.json`. All of them answer over the web through Esri's map service, as JSON.

Read them with these in mind:

- Only companies and public bodies are named. A private person's name is left out, also where they share a building with a
  company, and the app gives the parcel number and the county instead. No prices and no values are asked for.
- The owner is who the tax roll names, and the address is where the tax bill goes. Both can lag a sale by months. A long
  lease or a tax break can put someone else's name there, such as a development authority's.
- Which names are one landlord is worked out here, not published. It goes by the same mailing address, the same name in one
  state, and a hand-checked list of 108 big landlords with their addresses (`scripts/landlords.json`). At the addresses of tax
  advisers and registered agents the name has to match too.
- About 3,100 addresses came with the town or the state cut off, run together or wrong. Those are completed from their ZIP code
  with the GeoNames list above, and a line that still isn't a whole address is shown the way the county has it.
- "None stated" means that no terms were found with the map or with its publisher. That is not a permission. Each one was
  read twice, and a map came out when its publisher forbids copying, wants to be covered against claims, sells the same
  file, or has terms that nobody could open.
- Conditions some of them set (credit, a sentence, the same license) are met in CREDITS.md.

| State | Source | URL | Buildings | Date | Terms |
| --- | --- | --- | --- | --- | --- |
| AL | [City of Montgomery GIS, Parcels](https://gis.montgomeryal.gov/server/rest/services/Parcels/MapServer) | https://gis.montgomeryal.gov/server/rest/services/Parcels/MapServer/0 | 263 | 2026 | None stated |
| AL | [Jefferson County GIS, Parcels](https://jccgis.jccal.org/server/rest/services/Basemap/Parcels/MapServer) | https://jccgis.jccal.org/server/rest/services/Basemap/Parcels/MapServer/0 | 634 | 2026 | None stated |
| AR | [Arkansas GIS Office, the parcels of the state's county assessors](https://gis.arkansas.gov/metadata/HTML/asdi.planning_cadastre.PARCEL_POLYGON_CAMP_export.html) | https://gis.arkansas.gov/arcgis/rest/services/FEATURESERVICES/Planning_Cadastre/FeatureServer/6 | 2,335 | 2026 | May be used in any manner |
| CO | [State of Colorado, the public parcels of its counties](https://www.arcgis.com/home/item.html?id=55234e04218f47c9868900e439fcbd5a) | https://gis.colorado.gov/public/rest/services/Address_and_Parcel/Colorado_Public_Parcels/FeatureServer/0 | 2,402 | 2026 | Free to use with the State's sentence, which is in CREDITS.md. The data itself may not be sold |
| CT | [Connecticut GIS Office, the parcels and assessors' files of the state's towns](https://www.arcgis.com/home/item.html?id=82a733423a244c43a9d4bf552954cea9) | https://services3.arcgis.com/3FL1kr7L4LvwA2Kb/arcgis/rest/services/Connecticut_CAMA_and_Parcel_Layer/FeatureServer/0 | 2,205 | 2026 | CC0 |
| DE | [New Castle County, Delaware, parcels](https://gis.nccde.org/agsserver/rest/services/CustomMaps/Ownership/MapServer) | https://gis.nccde.org/agsserver/rest/services/CustomMaps/Ownership/MapServer/0 | 374 | 2026 | None stated |
| FL | [Florida Department of Revenue, the parcels of all 67 counties](https://floridarevenue.com/property/Pages/DataPortal.aspx) | https://services9.arcgis.com/Gh9awoU677aKree0/arcgis/rest/services/Florida_Statewide_Cadastral/FeatureServer/0 | 11,250 | 2026 | No restrictions on use, public records law |
| GA | [Clayton County, Georgia, tax parcels](https://www.claytoncountyga.gov/government/tax-assessor/mapping-department/) | https://gis.claytoncountyga.gov/server/rest/services/TaxAssessor/Parcels/MapServer/0 | 368 | 2026 | None stated |
| GA | [DeKalb County GIS, Parcels](https://www.arcgis.com/home/item.html?id=1181deaadec047478dd7e91f3d94c69d) | https://services2.arcgis.com/IxVN2oUE9EYLSnPE/arcgis/rest/services/Parcels/FeatureServer/0 | 554 | 2026 | CC BY 4.0 |
| GA | [Fulton County GIS, Tax Parcels](https://gisdata.fultoncountyga.gov/) | https://services1.arcgis.com/AQDHTHDrZzfsFsB5/arcgis/rest/services/Tax_Parcels/FeatureServer/0 | 1,097 | 2026 | CC BY-SA. Its rows in owners.db stay under the same license |
| GA | [Savannah Area GIS, Chatham County Parcel Digest 2025](https://data-sagis.opendata.arcgis.com/) | https://pub.sagis.org/arcgis/rest/services/OpenData/Parcels/MapServer/27 | 461 | 2025 | None stated |
| IA | [Black Hawk County, Iowa, parcels](https://www.arcgis.com/home/item.html?id=581e6313d07a4c5bb8a2dac8f446696d) | https://services5.arcgis.com/ya62ECiavqTkK0wv/arcgis/rest/services/ParcelFabricPublished_gdb/FeatureServer/15 | 122 | 2026 | None stated |
| IA | [Dubuque County, Iowa, parcels](https://www.arcgis.com/home/item.html?id=50b8c3b596fc4ed7997c0a42ecfd468d) | https://services5.arcgis.com/lCfrR7MoHN9FsfMi/arcgis/rest/services/AGOL_Land_Records/FeatureServer/3 | 108 | 2026 | None stated |
| IA | [Woodbury County, Iowa, parcels](https://www.arcgis.com/home/item.html?id=e0c2830cf2a74fd39d3875434d756fb4) | https://services.arcgis.com/kd1jFI4TM5bZHeP8/arcgis/rest/services/Woodbury_County_IA_Parcel_Data_Feature/FeatureServer/0 | 100 | 2026 | Public use allowed |
| IL | [Cook County Assessor, parcel addresses](https://datacatalog.cookcountyil.gov/Property-Taxation/Assessor-Parcel-Addresses/3723-97qp) | https://gis.cookcountyil.gov/traditional/rest/services/cookVwrDynmc/MapServer/44 | 2,709 | 2026 | None stated |
| IL | [Kane County GIS, parcels with assessment records](https://www.arcgis.com/home/item.html?id=20eece40e17e4fb5b613602baa74b6fe) | https://services1.arcgis.com/oRKmdBXD6EbdmVgJ/arcgis/rest/services/KaneCo_IL_Parcels/FeatureServer/0 | 543 | 2026 | None stated |
| IL | [Lake County, Illinois open data, tax parcels](https://www.arcgis.com/home/item.html?id=318e616ff0d14efe83927d8dd3bc1e12) | https://services3.arcgis.com/HESxeTbDliKKvec2/arcgis/rest/services/OpenData_ParcelPolygons/FeatureServer/0 | 600 | 2026 | Any personal or business use. It lists taxpayers |
| IL | [Madison County GIS Department, county parcels](https://www.arcgis.com/home/item.html?id=1bd63878b0194f85862cf55d69759db6) | https://services.arcgis.com/Z0kKj2K728ngqqrp/arcgis/rest/services/County_Parcels/FeatureServer/12 | 189 | 2026 | CC BY 4.0 |
| IN | [City of Indianapolis and Marion County, parcels with owner information](https://www.arcgis.com/home/item.html?id=0d28e222479743baa97f8f4456da7bb4) | https://gis.indy.gov/server/rest/services/MapIndy/MapIndyProperty/MapServer/10 | 991 | 2026 | No restrictions, with an acknowledgement |
| IN | [Evansville and Vanderburgh County, tax parcels](https://www.arcgis.com/home/item.html?id=eb92dc98ed854334a2ff7e8d2a708311) | https://maps.evansvillegis.com/arcgis_server/rest/services/PROPERTY/PARCELS/MapServer/0 | 177 | 2026 | None stated |
| IN | [Porter County, ownership parcels](https://www.arcgis.com/home/item.html?id=4d085e8514da48f9aebddf1c78c16c3d) | https://services6.arcgis.com/TQ2Al5QIvv4tMBL7/arcgis/rest/services/PropertyParcel/FeatureServer/0 | 116 | 2026 | None stated |
| LA | [Calcasieu Parish Police Jury, parcels](https://www.arcgis.com/home/item.html?id=569fd92b26b54edaab1b4e6f573906db) | https://lak-dc-arcgis2.cppj.net/arcgis/rest/services/HubLayers/Parcels/FeatureServer/0 | 115 | 2026 | None stated |
| LA | [East Baton Rouge Parish and its Assessor, tax parcels](https://www.arcgis.com/home/item.html?id=0f69c6a9d0e944178799ccd834f4aec5) | https://services.arcgis.com/KYvXadMcgf0K1EzK/arcgis/rest/services/Tax_Parcels_2026/FeatureServer/0 | 261 | 2026 | For public use |
| MA | [MassGIS, the property tax parcels of Massachusetts's cities and towns](https://www.mass.gov/info-details/massgis-data-property-tax-parcels) | https://services1.arcgis.com/hGdibHYSPO59RG1h/arcgis/rest/services/Massachusetts_Property_Tax_Parcels/FeatureServer/0 | 3,567 | 2026 | May be passed on and built into other products, with credit |
| MD | [City of Baltimore, Real Property Information](https://www.arcgis.com/home/item.html?id=64110b108565433d8da40dd0e422064e) | https://baltegis.baltimorecity.gov/mapping/rest/services/CityView/RealProperty_OB/FeatureServer/0 | 294 | 2026 | CC BY 3.0 |
| MD | [Montgomery County Planning Department, Maryland, parcels](https://www.arcgis.com/home/item.html?id=e93b0bad12254aed8cacceb1e8801907) | https://montgomeryplans.org/arcgis4/rest/services/Cached_overlays/property_poly_with_data/MapServer/0 | 197 | 2026 | Free to copy, change and share, with credit |
| MD | [Prince George's County Planning Department, Maryland, property](https://www.arcgis.com/home/item.html?id=9e4f38c1e35f47249c738872b7a6a107) | https://services1.arcgis.com/qS7AYixGtf3sv8B6/arcgis/rest/services/Property_Flattened_Py/FeatureServer/0 | 536 | 2026 | Free to copy, change and share, with credit |
| MI | [City of Detroit Office of the Assessor, parcels updated daily](https://www.arcgis.com/home/item.html?id=3c784c118e5c4083b37038e9b38573df) | https://services2.arcgis.com/qvkbeam7Wirps6zC/arcgis/rest/services/parcel_file_current/FeatureServer/0 | 351 | 2026 | Open data, free to analyze, redistribute and reuse |
| MI | [Ingham County, parcels 2025 (from Ingham County Equalization)](https://www.arcgis.com/home/item.html?id=efbd4a3842dd4afb85de1443a7177ef4) | https://services3.arcgis.com/ySzhFSJfYeginRjx/arcgis/rest/services/Ingham_County_Parcels_2025_view/FeatureServer/1 | 155 | 2025 | None stated |
| MI | [Ottawa County Geospatial Insights & Solutions, parcels and property information](https://www.arcgis.com/home/item.html?id=507876aecff547d9ad902f3ae611eeed) | https://gis.miottawa.org/arcgis/rest/services/HostedServices/ParcelsPublic/MapServer/0 | 341 | 2026 | Free to copy, change and publish, with credit |
| MN | [Hennepin County, Minnesota, from the parcels MnGeo compiles](https://www.arcgis.com/home/item.html?id=69148d3959194a05a23964cc60f6517b) | https://enterprise.gisdata.mn.gov/aghost/rest/services/us_mn_state_mngeo/plan_parcels_open/FeatureServer/0 | 1,062 | 2026 | May be used for any purpose |
| MN | [Minnesota parcels, compiled by MnGeo from the counties that opted in](https://www.arcgis.com/home/item.html?id=69148d3959194a05a23964cc60f6517b) | https://enterprise.gisdata.mn.gov/aghost/rest/services/us_mn_state_mngeo/plan_parcels_open/FeatureServer/0 | 2,279 | 2026 | May be used for any purpose |
| MS | [MARIS, the parcels of eastern Mississippi's counties, collected for the state's Department of Environmental Quality](https://maris.mississippi.edu/HTML/Maps/RestMapServices.html) | https://gis.mississippi.edu/server/rest/services/Cadastral/MS_MDEQPARCELS_East_2024/MapServer/0 | 1,413 | 2026 | None stated on this half. The western half says there are no limits on use |
| MS | [MARIS, the parcels of western Mississippi's counties, collected for the state's Department of Environmental Quality](https://maris.mississippi.edu/HTML/Maps/RestMapServices.html) | https://gis.mississippi.edu/server/rest/services/Cadastral/MS_MDEQPARCELS_West_2024/MapServer/0 | 1,276 | 2026 | No access or use limitations |
| NC | [NC OneMap, the parcels of North Carolina's counties](https://www.nconemap.gov/pages/parcels) | https://services.nconemap.gov/secure/rest/services/NC1Map_Parcels/FeatureServer/1 | 8,437 | 2026 | Free and unrestricted access. The data itself may not be sold. Asks to be cited |
| ND | [Cass County, North Dakota, tax parcels](https://www.arcgis.com/home/item.html?id=ef3abbb09d9a41c8a0650639f211aa8d) | https://gisweb.casscountynd.gov/arcgis/rest/services/OpenData/OpenData/FeatureServer/7 | 198 | 2026 | Public domain |
| NE | [Douglas County, Nebraska, public parcels](https://www.arcgis.com/home/item.html?id=0937da9304a0443a84da5106527d8707) | https://dcgis.org/server/rest/services/vector/Parcels_public/FeatureServer/0 | 359 | 2026 | None stated |
| NE | [Lancaster County, Nebraska, tax parcels](https://www.arcgis.com/home/item.html?id=e311ff702f1b491997a770607633ab07) | https://gis.lincoln.ne.gov/public/rest/services/Assessor/TaxParcels/MapServer/0 | 173 | 2026 | None stated |
| NE | [Sarpy County, Nebraska, tax parcels](https://www.arcgis.com/home/item.html?id=870d5e73fd3e43e3b8e5f9a2029b9573) | https://geodata.sarpy.gov/arcgis/rest/services/Cadastral/LandRecordsSearch/MapServer/5 | 145 | 2026 | Public domain dedication |
| NM | [Bernalillo County Assessor, public parcels](https://www.arcgis.com/home/item.html?id=03416c809573415aa6ee14c939a1ac04) | https://assessormap.bernco.gov/server/rest/services/GIS/Public_Assessor_Parcels/MapServer/0 | 287 | 2026 | None stated |
| NY | [Clinton County, New York, the county's tax parcels](https://clintoncountyny.gov/node/463) | https://services3.arcgis.com/33FPYaVQYNa7sFJ5/arcgis/rest/services/Parcels_ClintonWeb1_view/FeatureServer/0 | 100 | 2026 | None stated |
| NY | [New York City Department of City Planning, the tax lots of the five boroughs (MapPLUTO)](https://www.nyc.gov/content/planning/pages/resources/datasets/mappluto-pluto-change) | https://services5.arcgis.com/GfwWNkhOj9bNBqoJ/arcgis/rest/services/MAPPLUTO/FeatureServer/0 | 635 | 2026 | No restrictions. Source and version have to be named (MapPLUTO 26v3) |
| NY | [New York State, the tax parcels of the counties that share them](https://gis.ny.gov/parcels) | https://services6.arcgis.com/EbVsqZ18sv1kVJ3k/arcgis/rest/services/NYS_Tax_Parcels_Public/FeatureServer/1 | 4,139 | 2026 | None stated |
| OH | [Butler County Engineer's Office, parcel search layer](https://gismaps.bceo.org/server/rest/services/Public/ParcelQuery/MapServer) | https://gismaps.bceo.org/server/rest/services/Public/ParcelQuery/MapServer/0 | 20 | 2026 | None stated |
| OH | [CAGIS open data, Hamilton County parcels with the Auditor's ownership data](https://www.arcgis.com/home/item.html?id=b9c115e7b74a44fd95b951905101cdb2) | https://services.arcgis.com/JyZag7oO4NteHGiq/arcgis/rest/services/Parcel_Polygons/FeatureServer/0 | 679 | 2026 | Free to download and use without restriction |
| OH | [Franklin County Auditor, tax parcels](https://www.arcgis.com/home/item.html?id=3b1c75018fca40c8b24083fd48197e74) | https://gis.franklincountyohio.gov/hosting/rest/services/ParcelFeatures/Parcel_Features/MapServer/0 | 1,132 | 2026 | None stated |
| OH | [Lake County GIS Department, parcels updated nightly](https://www.arcgis.com/home/item.html?id=845b331d124c403bb769dfc09b8ccfe3) | https://gis.lakecountyohio.gov/arcgis/rest/services/Sharing/LCGIS_SHARE_2023/FeatureServer/0 | 233 | 2026 | None stated |
| OH | [Licking County Auditor, parcels updated nightly](https://gis.lickingcounty.gov/server/rest/services/Auditor/Parcels/FeatureServer/0) | https://gis.lickingcounty.gov/server/rest/services/Auditor/Parcels/FeatureServer/0 | 206 | 2026 | May be used publicly in apps |
| OH | [Ohio Department of Natural Resources, statewide parcels from Ohio's counties](https://gis.ohiodnr.gov/arcgis/rest/services/OIT_Services/odnr_landbase_v2/MapServer/4) | https://gis.ohiodnr.gov/arcgis/rest/services/OIT_Services/odnr_landbase_v2/MapServer/4 | 6,392 | 2023 | None stated |
| OH | [Stark County Auditor, parcels](https://www.arcgis.com/home/item.html?id=eb71081b5c4d4260a4f0906b541e24ab) | https://scgisa.starkcountyohio.gov/arcgis/rest/services/Auditor/StarkCountyParcels/MapServer/0 | 335 | 2026 | None stated |
| OH | [Summit County, tax parcels updated daily](https://www.arcgis.com/home/item.html?id=ba22859d9634480ca0c63b4fae11e9fe) | https://services3.arcgis.com/3Ukh5HzAdI6WZ3KP/arcgis/rest/services/Parcels_07162026/FeatureServer/0 | 548 | 2026 | None stated |
| OK | [Canadian County Assessor, parcels](https://www.arcgis.com/home/item.html?id=7bbc6322290241a891f237dc43ed16bd) | https://services2.arcgis.com/0NjdXxmJp53hZWPd/arcgis/rest/services/ParcelDataService_2_view/FeatureServer/3 | 87 | 2026 | None stated |
| OK | [Indian Nations Council of Governments and the Tulsa County Assessor, parcels](https://www.arcgis.com/home/item.html?id=6bba0af6689642dfaa884abcf3b3efe4) | https://map11.incog.org/arcgis11wa/rest/services/Parcels_TulsaCo/FeatureServer/0 | 469 | 2026 | None stated |
| OK | [Oklahoma County Assessor, tax parcels](https://www.arcgis.com/home/item.html?id=244ff1c03cf34c459092e10142b13b01) | https://services8.arcgis.com/euhkr1dAJeQBIjV0/arcgis/rest/services/TaxParcelsPublics_view/FeatureServer/0 | 711 | 2026 | None stated |
| OR | [Jackson County, Oregon, tax lots (City of Medford)](https://www.arcgis.com/home/item.html?id=4c79196af6bd4ef391e4bedde35d112a) | https://maps.medfordmaps.org/arcgis/rest/services/Public/Cadastral_Service/MapServer/8 | 97 | 2026 | CC BY 4.0 |
| OR | [Marion County, Oregon, parcels](https://gis.co.marion.or.us/arcgis/rest/services/Public/Parcels/MapServer) | https://gis.co.marion.or.us/arcgis/rest/services/Public/Parcels/MapServer/0 | 202 | 2026 | None stated |
| PA | [Dauphin County, Pennsylvania, parcel boundaries](https://www.arcgis.com/home/item.html?id=972c40628478453abd29addfc38888e9) | https://services2.arcgis.com/EEtiX55QzkHKYQKY/arcgis/rest/services/DC_Parcels/FeatureServer/0 | 228 | 2026 | None stated |
| PA | [Lackawanna County, Pennsylvania, land records](https://gis.lackawannacounty.org/arcgis/rest/services/GISViewer/LandRecords/MapServer) | https://gis.lackawannacounty.org/arcgis/rest/services/GISViewer/LandRecords/MapServer/85 | 194 | 2026 | None stated |
| PA | [Lycoming County, Pennsylvania, parcels](https://gis.lyco.org/arcgis/rest/services/Parcels/FeatureServer) | https://gis.lyco.org/arcgis/rest/services/Parcels/FeatureServer/4 | 108 | 2026 | None stated |
| PA | [Montgomery County, Pennsylvania, parcel data](https://www.arcgis.com/home/item.html?id=228cad7975554088a350bee4caf3ca45) | https://gis.montcopa.org/arcgis/rest/services/Parcels/Montgomery_County_Parcel_Data/FeatureServer/0 | 543 | 2026 | A free and open resource. The data itself may not be sold |
| RI | [City of Cranston, Rhode Island, the city's tax parcels](https://www.arcgis.com/home/item.html?id=6644bd27394f4ae5a7dd59294d409293) | https://arcgisserver.cranstonri.org/arcgis/rest/services/Parcels/FeatureServer/54 | 52 | 2026 | None stated |
| SD | [City of Sioux Falls, South Dakota, parcels](https://www.arcgis.com/home/item.html?id=d57efdf717064169a21c70b8b380e387) | https://gis.siouxfalls.gov/arcgis/rest/services/Data/Property/MapServer/1 | 196 | 2026 | CC BY 4.0 |
| SD | [Minnehaha County, South Dakota, parcels](https://www.arcgis.com/home/item.html?id=00831c64a1b54096832bcfd941a1901e) | https://gis.minnehahacounty.gov/minnemap/rest/services/Parcels/MapServer/0 | 29 | 2026 | None stated |
| TN | [City of Murfreesboro GIS, Rutherford County Parcel Data](https://www.arcgis.com/home/item.html?id=f3ec2bfab6d745eaa81498c5c0406d1b) | https://services5.arcgis.com/A5C0MR9xfkxVRwat/arcgis/rest/services/Parcel_Data/FeatureServer/1 | 275 | 2026 | None stated |
| TN | [Hamilton County GIS, Parcels](https://gis.hamiltontn.gov/server/rest/services/Parcels/MapServer) | https://gis.hamiltontn.gov/server/rest/services/Parcels/MapServer/0 | 339 | 2026 | None stated |
| TN | [Metro Nashville Planning Department, Parcels](https://data.nashville.gov/) | https://services2.arcgis.com/HdTo6HJqh92wn4D8/arcgis/rest/services/Parcels_view/FeatureServer/0 | 758 | 2026 | Free to use, with source and date |
| TX | [Bell County Appraisal District (Texas), parcels](https://www.arcgis.com/home/item.html?id=6edf878a32924eb098c8dc1c0f53ce6c) | https://services7.arcgis.com/EHW2HuuyZNO7DZct/arcgis/rest/services/BellCADWebService/FeatureServer/0 | 152 | 2026 | None stated |
| TX | [Bexar County and the Bexar Appraisal District, parcels](https://gis-bexar.opendata.arcgis.com) | https://maps.bexar.org/arcgis/rest/services/Parcels/MapServer/0 | 977 | 2021 | None stated |
| TX | [Brazoria Central Appraisal District, parcels](https://brazoriacad.org/public-gis-and-property-data-downloads/) | https://services6.arcgis.com/j94FvPaik4etwHFk/arcgis/rest/services/BrazoriaCADWebService/FeatureServer/0 | 206 | 2026 | Public domain |
| TX | [City of Brownsville and the Cameron Appraisal District, parcels](https://www.arcgis.com/home/item.html?id=f211edd6b24042ff8386759dec074c4d) | https://services2.arcgis.com/6oaLMZEZlktbQpyi/arcgis/rest/services/CCAD_Parcels_View/FeatureServer/0 | 236 | 2026 | Public domain |
| TX | [City of Red Oak and the Ellis Appraisal District, parcels](https://www.arcgis.com/home/item.html?id=c1e5dcd1f0824013b19d0a3c8366669f) | https://services7.arcgis.com/URKkSE6MsjA926qB/arcgis/rest/services/Ellis_County_Parcel_Ownership/FeatureServer/0 | 181 | 2026 | None stated |
| TX | [City of Waco and the McLennan Central Appraisal District, parcels](https://www.arcgis.com/home/item.html?id=3e41ae77cae5427f8c00729dfeaf1b61) | https://gis.wacotx.gov/server/rest/services/PublicMap/PublicMap_Property/FeatureServer/2 | 241 | 2026 | None stated |
| TX | [Collin Central Appraisal District, parcels](https://www.arcgis.com/home/item.html?id=72f346e67729468380fabdf0b0289848) | https://services2.arcgis.com/uXyoacYrZTPTKD3R/arcgis/rest/services/CCAD_Parcel_Feature_Set/FeatureServer/4 | 571 | 2026 | Public domain |
| TX | [Dallas Central Appraisal District, parcels](https://www.dallascad.org/gisdataproducts.aspx) | https://maps.dcad.org/prdwa/rest/services/Property/ParcelQuery/MapServer/4 | 2,746 | 2026 | None stated |
| TX | [Denton County, parcels](https://www.arcgis.com/home/item.html?id=4cc6f4b95e174ff69246ed2e032a71ec) | https://gis.dentoncounty.gov/arcgis/rest/services/Parcels_FC/MapServer/0 | 528 | 2026 | None stated |
| TX | [Fort Bend Central Appraisal District, parcels](https://www.arcgis.com/home/item.html?id=1c1da7411ae64b1e99a0669e692afb3c) | https://services2.arcgis.com/D4saGHECICkCeoJm/arcgis/rest/services/FBCAD_Public_Data/FeatureServer/0 | 369 | 2026 | None stated |
| TX | [Harris County and the Harris Central Appraisal District, parcels](https://www.arcgis.com/home/item.html?id=c00366c724dc47e3a550fa494d214463) | https://www.gis.hctx.net/arcgishcpid/rest/services/HCAD/Parcels/MapServer/0 | 4,181 | 2026 | None stated |
| TX | [Jefferson Central Appraisal District parcels, as published by the City of Port Arthur](https://www.arcgis.com/home/item.html?id=233b548e8f3941e1bcb8348d6bf4d8fb) | https://services1.arcgis.com/kFBW8xGuknyS8WK0/arcgis/rest/services/JCAD_GIS_Apr2025/FeatureServer/1 | 237 | 2026 | None stated |
| TX | [Lubbock Central Appraisal District, parcels](https://lubbockcad.org/) | https://gis.lubbockcad.org/arcgis/rest/services/LubbockCADWebService/MapServer/129 | 222 | 2026 | None stated |
| TX | [Nueces County Appraisal District, parcels](https://nuecescad.net/) | https://services6.arcgis.com/j94FvPaik4etwHFk/arcgis/rest/services/NuecesCADWebService/FeatureServer/0 | 178 | 2026 | None stated |
| TX | [Tarrant Appraisal District, parcels](https://gis-tad.opendata.arcgis.com) | https://services2.arcgis.com/5S5T6XdxjqI5BK2Y/arcgis/rest/services/OD_ParcelView/FeatureServer/0 | 1,829 | 2026 | CC BY |
| TX | [Waller County Appraisal District (Texas), parcels](https://www.arcgis.com/home/item.html?id=a5986a1afdb24caab9a22a18be4d0cc5) | https://services3.arcgis.com/KKhSlBnH1Rm0YK62/arcgis/rest/services/WallerCADWebService/FeatureServer/0 | 117 | 2026 | None stated |
| TX | [Williamson Central Appraisal District, parcels](https://www.arcgis.com/home/item.html?id=1c5426672fb042faa956ba593485af4e) | https://services1.arcgis.com/Xff0bbfp6vwIWmlU/arcgis/rest/services/WCAD_Tax_Parcels/FeatureServer/0 | 289 | 2026 | None stated |
| UT | [Utah County, parcels published by the Utah Geospatial Resource Center](https://gis.utah.gov/data/cadastre/parcels) | https://services1.arcgis.com/99lidPhWCzftIe9K/arcgis/rest/services/Parcels_Utah/FeatureServer/0 | 331 | 2026 | CC BY 4.0 |
| VA | [Chesterfield County, Virginia, parcels](https://www.arcgis.com/home/item.html?id=cadb8e716a3348eda94352f863338c8f) | https://services3.arcgis.com/TsynfzBSE6sXfoLq/arcgis/rest/services/Cadastral_ProdA/FeatureServer/3 | 230 | 2026 | CC0 |
| VA | [City of Newport News, Virginia, parcels](https://www.arcgis.com/home/item.html?id=3c6fea310b1d4abe908ade9c4bf02d2b) | https://maps.nnva.gov/gis/rest/services/Operational/Parcel/MapServer/0 | 125 | 2026 | None stated |
| VA | [City of Richmond, Virginia, parcels](https://www.arcgis.com/home/item.html?id=fbfce2aab2a44c05bc0abc2d6ea7e54a) | https://services1.arcgis.com/k3vhq11XkBNeeOfM/arcgis/rest/services/Parcels/FeatureServer/0 | 131 | 2026 | None stated |
| WA | [Yakima County, Washington, parcels from the City of Yakima's map server](https://gis.yakimawa.gov/arcgis/rest/services/Assessor/AssessorParcels/MapServer) | https://gis.yakimawa.gov/arcgis/rest/services/Assessor/AssessorParcels/MapServer/0 | 296 | 2027 | CC BY 4.0 |
| WI | [Wisconsin Statewide Parcel Map Database, version 12](https://www.sco.wisc.edu/parcels/data/) | https://services3.arcgis.com/n6uYoouQZW75n5WI/arcgis/rest/services/Wisconsin_Statewide_Parcels_DB/FeatureServer/0 | 5,979 | 2025 | Free for public consumption |
| WV | [West Virginia GIS Technical Center and the State Tax Division, the parcels of all 55 counties](https://mapwv.gov/parcel/) | https://services.wvgis.wvu.edu/arcgis/rest/services/Planning_Cadastre/WV_Parcels/MapServer/0 | 849 | 2023 | None stated |
| WY | [Wyoming Department of Revenue, the parcels of all counties, served by the Office of State Lands](https://www.arcgis.com/home/item.html?id=60f17ca7c8bc42f9933c7344b0c81c0b) | https://gis2.statelands.wyo.gov/arcgis/rest/services/oslisde/Parcels2025/MapServer/0 | 192 | 2025 | None stated |

Left out:

- Laws against lists of people for selling to them: Arizona (Pima, Pinal and Maricopa counties), Idaho, Montana, Kansas, South
  Carolina, Kentucky (Warren County) and Washington (Grant, Skagit and Whatcom counties).
- Terms that forbid copying or business use: Philadelphia, York, Lancaster, Bucks, Chester, Luzerne, Berks, Lehigh and
  Westmoreland counties in Pennsylvania. Howard and Washington counties in Maryland. St. Joseph, Lake and Hamilton
  counties in Indiana. DuPage, Will, Winnebago and Peoria counties in Illinois. Genesee and Washtenaw counties in Michigan.
  Gwinnett, Cobb, Augusta and Bartow in Georgia. Tuscaloosa, Shelby and Mobile counties in Alabama. Taylor and Montgomery
  counties in Texas. Linn County in Iowa, Doña Ana County in New Mexico, Weber County in Utah, El Paso County in Colorado,
  the statewide maps of Tennessee, Nevada and Vermont, Greater Portland in Oregon, St. Louis and Greene County in Missouri,
  Snohomish, Spokane and Thurston counties in Washington, and Chesapeake and Hampton Roads in Virginia.
- Whoever uses it has to cover the publisher against claims: Anne Arundel County in Maryland, Prince William County in Virginia,
  and Butler, Franklin and Washington counties in Pennsylvania.
- The county sells the same file: Clark County in Nevada, Douglas County in Georgia, Jasper County in Missouri, and Cumberland,
  Lebanon and Northampton counties in Pennsylvania.
- Terms that exist but refused to open: Baltimore County in Maryland, St. Louis County and Kansas City in Missouri, McHenry County in Illinois and Scott County
  in Iowa. Harford County in Maryland keeps all rights. Saratoga County in New York isn't among the ones that agreed to
  share, and Portland in Maine marks its map for internal use.
- No map with owner names turned up: California, New Jersey, New Hampshire, and most of Michigan, Virginia, Oregon and Utah.

## Official lists of available buildings (added December 25, 2026)

These name the amps of whole buildings and are quoted in `data/truth/services.csv` like any listing.

| Source | URL | Buildings used | Terms |
| --- | --- | --- | --- |
| Kentucky Cabinet for Economic Development | https://services9.arcgis.com/r4aajfZmrISDq9aM/arcgis/rest/services/EconDev_SitesBuildings/FeatureServer/0 | 12 | None stated. The state publishes the same list without the amps as public domain |
| City of Denton, Texas | https://services.arcgis.com/9dTWrhPzuDPnUVXr/arcgis/rest/services/survey123_304f0144f09649a4999d823990b304b3/FeatureServer/0 | 5 | None stated |
| South Suburban Mayors and Managers Association, Illinois | https://services1.arcgis.com/kZsOWCED80XbRyJ0/arcgis/rest/services/SSMMA_Property_Lister_Master/FeatureServer/0 | 2 | None stated |

Left out: spaces that are only a part of a building, buildings whose size doesn't match the map, West Virginia's list from 2008,
and every list that runs on ZoomProspector, LocationOne or AIR CRE, whose terms forbid copying.

## Utility load capacity (the part that matters most)

Load capacity means MW of new load a stretch of line can take without upgrades. That is the
number a site team needs. Most utilities only publish capacity for solar (hosting capacity),
which is a different number. DOE keeps the national list:
https://www.energy.gov/eere/us-atlas-electric-distribution-system-hosting-capacity-maps

| Market | Utility | What's public | Download | Status in Pop Rocks |
| --- | --- | --- | --- | --- |
| LA County, Inland Empire | SCE | Load capacity per line segment (ICA) | CSV from https://drpep.sce.com/drpep/ | Done (v1.1.0). 94,550 line points, `data/clean/load_capacity_sce.csv` |
| City of Los Angeles | LADWP | Load map listed by DOE | Map only, no export found | Gap |
| Bay Area, Central Valley | PG&E | Load capacity, now on the GRIP portal https://grip.pge.com (rules: https://www.pge.com/en/about/doing-business-with-pge/interconnections/distributed-resource-planning-data-and-maps.html) | Needs a free account; contact GRIPdata@pge.com. Checked again December 15: still no public export | Owner signs up, then download |
| San Diego | SDG&E | ICA load and DG | Needs an account | Owner signs up |
| New York City, Westchester | Con Edison | MW of new load per 3 phase feeder section (`SC_SECTION`) | `utilities` script: ArcGIS layer `CECONY_EV_Storage_Prod/FeatureServer/0` | Done (December 2026). 97,198 line points, `data/clean/load_capacity_coned.csv` |
| Upstate NY (Buffalo, Albany, Syracuse) | National Grid | Load headroom in MW per feeder | `systemdataportal.nationalgrid.com` | Left out (December 2026). It used to be here, but the portal's terms forbid "reproduction, modification, distribution" without prior written consent. Asking for it could bring it back |
| Massachusetts (Boston suburbs, Worcester, North Shore) | National Grid | Feeder rating and peak | The same portal | Left out for the same reason |
| Rhode Island | Rhode Island Energy | Load capacity in MVA per feeder | Its own system data portal | Left out for the same reason, its terms read the same |
| Massachusetts, Connecticut, New Hampshire | Eversource | Hosting capacity maps (solar side) | Map only at eversource.com; no public ArcGIS layer with a load field found | Gap |
| Rest of New York | Central Hudson, NYSEG, RG&E, O&R | EV load maps (listed by DOE and NY's IEDR, https://iedr.nyserda.ny.gov) | Find the ArcGIS layer behind each map | To do |
| Illinois downstate | Ameren Illinois | Load capacity map | Listed on ORNL Open Energy Hub, https://openenergyhub.ornl.gov/explore/dataset/ameren-load-capacity/ ; find the ArcGIS layer | To do |
| Chicago | ComEd | Hosting capacity, updated monthly (solar side) | Map only; searched December 15 and found no public ArcGIS layer with a load field | Gap |
| New Jersey | PSE&G, JCP&L, ACE | EV load capacity maps | PSE&G https://nj.myaccount.pseg.com/myservicepublic/ev_hosting_capacity_map ; JCP&L https://www.firstenergycorp.com/help/electric-vehicles/nj-ev/new-jersey-ev/load-capacity-map.html. No open ArcGIS layer found December 15; the layer behind each map has to be found in the browser's network tab on a normal connection | To do (needs a browser) |
| DC, Maryland, Delaware | Pepco, Delmarva, BGE | Exelon EV hosting capacity (mainline and 3 phase laterals), indexed on ORNL Open Energy Hub | To do |
| Virginia, North Carolina | Dominion | EV capacity map (>5 MW down to 1 MW bands) | Dominion says no download; map only | Gap |
| Minneapolis, Denver | Xcel MN and CO | Hosting capacity (solar side), listed on ORNL hub, https://openenergyhub.ornl.gov/explore/dataset/xcel-energy-hosting-capacity/ (modified October 2025). Colorado regulators have called Xcel's grid data weak | Try the hub's export, `https://openenergyhub.ornl.gov/api/explore/v2.1/catalog/datasets/xcel-energy-hosting-capacity/exports/csv` (standard hub pattern, not yet tested) | To do |
| Maine | CMP | Load map | To do |
| Las Vegas | NV Energy | Load map | Needs an account |
| Seattle area | PSE | Load data by email request | Owner asks |
| Texas (Dallas, Houston, Austin, San Antonio) | Oncor, CenterPoint, AEP Texas, Austin Energy, CPS | No public load or hosting capacity maps | None | Gap. Use ERCOT queue (`queues`) and substation voltage instead |
| Phoenix, Atlanta, Miami, Pittsburgh, Indianapolis | APS/SRP, Georgia Power, FPL, Duquesne, AES Indiana | Not in DOE's atlas | None found | Gap |
| Carolinas, Indiana, Florida | Duke Energy | Only transmission easements in North Carolina are public (`services3.arcgis.com/oX5r75R7mapdoI2F/.../DukeTransmission/FeatureServer/0`). No load or hosting capacity layer | Not useful for capacity | Gap |
| Texas large loads | ERCOT | Large load requests are reported only as totals in ERCOT board and TAC slides (PDF), not by site | Generator queue is in `queues` | Gap |

What the two we show say about reuse, read again on December 24, 2026:

- SCE's DRPEP files are open to anyone without an account. Its notice says the numbers are for information only and may
  not be complete. It names no license and no limit on passing them on.
- Con Edison's hosting capacity page offers its map data through a REST API and as CSV exports. It names no license either.
- Both are credited in `CREDITS.md`. If either one asks for its numbers to come out, delete its
  `data/clean/load_capacity_*.csv` and its raw file, then run `scripts/build_capacity.py` to build the map without them.

`ornl_catalog` in the script lists every capacity dataset ORNL's Open Energy Hub indexes, with
links to each utility's own map. Most maps are ArcGIS apps: open the map, find its
`.../FeatureServer/N` layer (the map's item details or the browser's network tab), add it to
`UTILITY_LAYERS` in `scripts/data/fetch.py`, and note which field is MW of new load.

## Zoning (can a factory or depot be built here)

Goal: site to zoning district to the uses that district allows, handed to the site report. Zoning is set by each city or county, so there is no free
national zoning map. The `zoning` source in the script pulls the official files for the markets
Pop Rocks opens on, and `scripts/build_zoning.py` turns them into one file per market.

`data/zoning_districts.csv` lists each city's industrial district codes with what Pop Rocks
reads each one as allowing for a warehouse, fleet depot, factory and heavy plant (allowed,
conditional, not allowed, or check the code). Every row is still `verified=no`. Most readings come
from the district names and general knowledge of each code, not a line by line check of the city's
use tables. The five Dallas Fort Worth cities were read from their own codes (cited below), but
nobody has checked those readings a second time. The app says so next to every zoning answer.
Districts not in the list are treated as not industrial (needs rezoning). In Dallas Fort Worth,
planned districts say to check the code, because each one goes by an ordinance of its own. So do
Fort Worth's form based districts and industrial land in Arlington's Entertainment District Overlay.

| Market | Districts | Codes | Industrial codes |
| --- | --- | --- | --- |
| New York City | 5,492 | 206 | 89 (M districts and mixed M/R) |
| City of Los Angeles | 58,732 | 108 | 13 |
| San Francisco | 10,617 | 77 | 7 |
| Seattle | 3,627 | 178 | 6 |
| Austin | 22,560 | 31 | 5 |
| Dallas | 3,874 | 1,080 (1,022 planned or conservation districts) | 3 |
| Fort Worth | 10,151 | 1,314 (1,219 planned districts) | 4 (I, J, K, and IP, which has no reading, so the app says to check the code) |
| Arlington | 6,437 | 81 (52 planned districts) | 4 (LI and IM, inside and outside the overlay) |
| Grand Prairie | 1,067 | 530 (498 planned districts) | 3 (LI and HI, plus LI-LS, which has no reading, so the app says to check the code) |
| Garland | 1,817 | 805 (786 planned districts) | 1 (HC and LC are commercial, but both have a reading for a factory) |
| Pittsburgh | 1,071 | 57 | 5 |
| Indianapolis | 8,291 | 65 | 4 |
| City of Miami | 1,144 | 11 | 3 |
| Miami-Dade unincorporated | 4,248 | 60 | 4 |
| Houston | 26 (the city limits) | 1 (no zoning) | 0 |
| Unincorporated LA County | 14,613 | 60 | 6 (M-1, M-1.5, M-2, M-2.5, M-3, C-M; M-3 has no reading yet, so the app says to check the code) |

Gaps: the other cities around Dallas and Fort Worth. Irving, Carrollton, Plano and Mesquite were
looked at and left out (see below).

Houston has no zoning, and the app says so inside its city limits only (Census Bureau Texas places, 2024,
https://www2.census.gov/geo/tiger/GENZ2024/shp/cb_2024_48_place_500k.zip, shapefile). Suburbs outside these files have no zoning in Pop Rocks yet.

### Preset markets (script: `zoning`)

| Market | Source and URL | Format | Notes |
| --- | --- | --- | --- |
| New York City | NYC Dept of City Planning, `services5.arcgis.com/GfwWNkhOj9bNBqoJ/.../nyzd/FeatureServer/0` | ArcGIS | Field ZONEDIST. Industrial is M1, M2, M3 |
| New Jersey side of NY metro | Each town zones on its own; no statewide zoning file | Not gathered | Gap. Stand-in: `parcels` pulls NJ parcels taxed as industrial (class 4B), which shows where industrial use exists today |
| City of Los Angeles | LA City open data, https://data.lacity.org/d/jjxn-vhan | GeoJSON | Field ZONE_CMPLT; base zone sits inside qualifiers, like [Q]M2-1 |
| Rest of LA County, Inland Empire | California Statewide Zoning (Governor's Office of Planning and Research), https://gis.data.ca.gov/datasets/Gov-OPR::california-statewide-zoning-south | Shapefile, GeoJSON (about 750 MB) | 535 of 539 California cities and counties, collected 2021 to 2022. Local codes as written. Download from the page by hand; the hub warns large exports often fail on first request |
| Unincorporated LA County | LA County Dept of Regional Planning, `arcgis.gis.lacounty.gov/arcgis/rest/services/DRP/Open_Data/MapServer/3` | ArcGIS (script: `la_county`) | Fields ZONE, Z_DESC, Z_CATEGORY. Last full refresh December 2014, so check newer cases on GIS-NET (https://planning.lacounty.gov/maps-and-gis/gis-net-public/). Covers the county's own land only, not its 88 cities. Built into the app in December 2026 |
| San Francisco | SF open data, https://data.sf.gov (dataset 3i4a-hu95) | GeoJSON | Industrial is PDR and M districts |
| Rest of Bay Area | California Statewide Zoning North, https://gis.data.ca.gov/datasets/Gov-OPR::california-statewide-zoning-north | as above | Same caveats |
| Seattle | City of Seattle, ArcGIS Online layer `services.arcgis.com/ZOyb2t4B0UYuYNYH/.../Current_Land_Use_Zoning_Detail_2/FeatureServer/0` (the city's own `gisdata.seattle.gov` server was down) | ArcGIS | Industrial is IG1, IG2, IB, IC, and the newer MML, II and UI |
| Austin | City of Austin, `services.arcgis.com/0L95CJ0VTaxqcmED/.../PLANNINGCADASTRE_zoning_small_map_scale/FeatureServer/0` | ArcGIS | Field ZONING_BASE. Covers the city and nearby county areas |
| Dallas | City of Dallas on Dallas OpenData, https://www.dallasopendata.com/d/f3t3-a5rd | GeoJSON | 3,827 areas, the whole city, updated December 8, 2026. Field ZONE_DIST. Industrial is IR, IM, LI. Terms are in the next section |
| Fort Worth | City of Fort Worth open data, https://data.fortworthtexas.gov/datasets/CFW::cfw-zoning/about, layer `mapit.fortworthtexas.gov/ags/rest/services/CIVIC/OpenData_Boundaries/MapServer/54` | ArcGIS | 10,043 areas, the whole city, newest record December 23, 2026. Field ZONING, with BASE_ZONING for planned districts. Industrial is I, J, K |
| Arlington | City of Arlington open data, https://opendata.arlingtontx.gov/datasets/arlingtontx::zoning-districts/about, layer `gis2.arlingtontx.gov/agsext2/rest/services/OpenData/OD_Property/MapServer/3` | ArcGIS | 6,287 areas, the whole city, newest zoning change October 25, 2026. Fields DISTRICT and ZONINGDETAIL. Industrial is LI, IM |
| Grand Prairie | City of Grand Prairie open data, https://gptx.maps.arcgis.com/home/item.html?id=48204316c0ab4017b7073767d477c5de, layers `gis.gptx.org/srv105/rest/services/Maps/Information/MapServer/55` (zoning) and `/29` (planned districts) | ArcGIS | 495 areas and 554 planned districts, the whole city, newest planned district September 15, 2026. Field ZONE_CLASS. Industrial is LI, HI. A planned district wins where the two layers overlap |
| Garland | City of Garland on the Garland GIS Hub, https://data-garland.hub.arcgis.com/datasets/garland::city-of-garland-gdc-zoning-layer/about, layer `maps2.garlandtx.gov/server1/rest/services/PLANNING/ZONING/MapServer/0` | ArcGIS | 1,773 areas, the whole city, last edited December 22, 2026. Field BASE_ZONE. Industrial is IN |
| Houston | City of Houston has no zoning. Harris County parcels (with state land use codes) are free from the appraisal district, https://hcad.org/pdata/pdata-gis-downloads.html (shapefile, quarterly; field guide https://hcad.org/assets/uploads/pdf/resources/2026/GIS-ReadMeV3.pdf). Other Texas counties: TxGIO StratMap parcels, https://data.geographic.texas.gov/?s=land%20parcels (by county, shapefile). Both are manual downloads. Deed restrictions themselves are not in any public dataset | n/a | Land use is limited by private deed restrictions and city development rules, not districts. The site report should say so. City's no zoning letter: https://houstontx.gov/planning/DevelopRegs/docs_pdfs/2026/No-Zoning-Letter-and-Boundary-Map-061726.pdf |
| Texas outside cities | Texas counties mostly can't zone | n/a | Unincorporated land is usually unzoned. Say so in the report |
| Pittsburgh | City of Pittsburgh on WPRDC, https://data.wprdc.org/dataset/zoning | GeoJSON | Industrial is GI and UI. Allegheny County suburbs each zone on their own (gap) |
| Indianapolis | Indianapolis and Marion County, `gis.indy.gov/server/rest/services/OpenData/OpenData_PlanningZoning/MapServer` | ArcGIS | Script picks the layer named zoning. Industrial is I-1 to I-4 |
| Miami | City of Miami (Miami 21), `gis.miami.gov/.../ZoningMiami21/MapServer/5`; Miami-Dade unincorporated, `gisms.miamidade.gov/.../BusinessSiteSelection/MapServer/22` | ArcGIS | Industrial is D1, D2 (city) and IU districts (county). Other Miami-Dade cities zone on their own |

### Dallas Fort Worth: terms and code pages

What each city says about reuse, as read on December 24, 2026:

| City | Terms as the city states them |
| --- | --- |
| Dallas | No license is stated on the dataset. The city's Standard GIS Data Disclaimer of Liability says the data is "for informational purposes" and "as-is", and that users "agree to indemnify, defend, and hold harmless The City of Dallas". It sets no limit on reuse. The disclaimer of the main city website, https://dallascityhall.com, does: "commercial use of the materials is prohibited without the written permission of the City of Dallas", "to the extent allowed by the Open Records Act". It speaks of items on that website's own server, and Pop Rocks reads it as not covering Dallas OpenData. Worth asking the city before a paid release |
| Fort Worth | "Creative Commons Attribution 4.0 International Public License and the City of Fort Worth Data Disclaimer and Terms of Use", https://mapit.fortworthtexas.gov/disclaimer.pdf. The data is "AS IS", people who see it must be told the city "does not warrant the Data in any way", the city's logo and seal can't be used, and the city "may require the termination of any and all display, distribution, or other use" |
| Arlington | "This work is licensed under a Creative Commons Attribution 4.0 International License." |
| Grand Prairie | None stated on either layer. The city shares both in its public "Open Data Downloads" group. The city's open data site and main site did not open from here, so any terms posted there are unread |
| Garland | None stated. The Garland GIS Hub calls itself "The official open data portal for the City of Garland" |

Fort Worth's and Arlington's license asks for credit and for changes to be named, so the source line
in the app gives the city and the license, and says the map was simplified.

Where the readings in `data/zoning_districts.csv` come from:

| City | Code |
| --- | --- |
| Dallas | Dallas Development Code: the industrial districts, Sec. 51A-4.123, https://codelibrary.amlegal.com/codes/dallas/latest/dallas_tx/0-0-0-77556; industrial uses, Sec. 51A-4.203, https://codelibrary.amlegal.com/codes/dallas/latest/dallas_tx/0-0-0-79932; warehouses and freight terminals, Sec. 51A-4.213, https://codelibrary.amlegal.com/codes/dallas/latest/dallas_tx/0-0-0-81509. Under 51A-4.203, light manufacturing in CS "may not exceed 10,000 square feet" |
| Fort Worth | Zoning ordinance: use table, Sec. 4.803, https://codelibrary.amlegal.com/codes/ftworth/latest/ftworth_tx/0-0-0-35392; the 50 HP limit in I, Sec. 5.120, https://codelibrary.amlegal.com/codes/ftworth/latest/ftworth_tx/0-0-0-37124; Sec. 5.139, https://codelibrary.amlegal.com/codes/ftworth/latest/ftworth_tx/0-0-0-37385; Sec. 5.143, https://codelibrary.amlegal.com/codes/ftworth/latest/ftworth_tx/0-0-0-37436. The city's district summary (April 2019), https://gisapps.fortworthtexas.gov/Html5Viewer/Files/ZoningDistSummary.pdf |
| Arlington | Unified Development Code (August 2025), Table 3.1-2 and sections 2.3.10 and 2.3.11, https://arlingtontx.gov/files/assets/city/v/3/city-secretary/documents/city-code-of-ordinances/unified-development-code-chapter.pdf |
| Grand Prairie | Unified Development Code, Article 4 (November 2025), https://www.gptx.org/files/sharedassets/public/v/2/departments/planning/documents/article-04-11.04.25.pdf |
| Garland | Garland Development Code, land use matrix (March 2024), https://ecode360.com/GA6318/laws/LF2440024.pdf |

Cities looked at and left out:

| City | Why |
| --- | --- |
| Irving | Its zoning map is a service behind the city's web apps. It is not on the city's open data site and states no terms |
| Carrollton | The city has a public map service, but doesn't publish it as open data and states no terms |
| Plano | plano.gov does not allow copies or commercial use without written consent, and the map server did not answer |
| Mesquite | No zoning layer from the city turned up |

### National options

| Source | Coverage | Industrial? | Cost |
| --- | --- | --- | --- |
| National Zoning Atlas, https://www.zoningatlas.org (downloads at https://www.mercatus.org/state-and-regional-zoning-atlas-datasets) | Regional atlases only: DFW, Denver area, Massachusetts, New Hampshire, Montana, Hawaii, Middle Tennessee, Long Island, Northern Virginia, Hampton Roads | Yes, coded as nonresidential with main use | Not used. Free to look at, but its terms (https://zoningatlas.org/terms) say "Unless you have our express written permission, you may not use, host, store, reproduce" what is on it |
| California Statewide Zoning (OPR) | 535 of 539 California jurisdictions | Local codes only, no standard class | Free |
| Eviction Lab National Zoning and Land Use Database, https://evictionlab.org/national-zoning-and-land-use-database/ | 2,600+ cities | No: housing rules only (lot size, density, parking, height) | Free |
| Regrid Standardized Zoning, https://regrid.com/zoning | Parcel zoning for much of the US in one schema | Yes | Paid; owner's call |
| Zoneomics API, LightBox, Cotality | National zoning data products | Yes | Paid; owner's call |

Realistic free coverage: all of California, and the city cores of the other preset markets, with
four more cities around Dallas. Suburbs outside those (New Jersey, Allegheny County, Miami-Dade cities,
Seattle suburbs, the rest of Dallas Fort Worth) and allowed uses in plain terms need either more city files or a paid
national product.

## URLs that moved (checked December 15, 2026)

- EIA-861: 2025 is at `eia861/zip/f8612025.zip`; 2024 and 2023 moved to `eia861/archive/zip/`. Script handles both.
- EIA-860M: each month moves from `xls/` to `archive/xls/` once a newer one is out. Script tries both for the last six months.
- NOAA substations zip: same URL as before (NOAA InPort item 66139). Added NOAA's map service as a fallback.
- HIFLD Open: DHS retired the site in 2025; NASA's `maps.nccs.nasa.gov/.../hifld_open/` copy is the one to use (already in the script).
- PG&E: the old DRPEP portal is now GRIP and needs an account.
- NOAA's substation map service now answers "Token Required" (December 2026), so neither NOAA link works without a sign-in.
- FEMA flood zones: FEMA's own NFHL service (`hazards.fema.gov`) answers over IPv4, so the script uses it first and NASA's copy only as a fallback.
- Principal ports: NOAA's `coast.noaa.gov/.../PrincipalPorts` layer is gone (404). The Army Corps of Engineers publishes the same layer itself (`services7.arcgis.com/n1YM8pTrFmm7L4hs/.../Principal_Ports`), which the script now uses.
- Allegheny County assessments: the `datastore/dump/518b583f-...` link was retired in 2023. The current file is `assessments.csv` in WPRDC's Property Assessments dataset; it has no coordinates, so the script also takes WPRDC's parcel centroids.
- New Jersey parcels: a box filter plus paging times out on the state's layer, so the script takes all class 4B parcels statewide (about 16,000, under three minutes).
- BLS QCEW county names: `https://data.bls.gov/cew/doc/titles/area/area_titles.csv`, now fetched with the wage files.

## Still missing after the December 15 searches

- Load capacity for Texas, Georgia, Florida, Arizona, Pittsburgh, Indianapolis, Chicago, the Carolinas and Virginia. The utilities there do not publish it.
- Industrial vacancy and asking rents. Only brokers (CBRE, Cushman, JLL, Colliers) publish these, as PDF market reports, not data files.
- Town by town zoning in New Jersey and the Pittsburgh suburbs. Allegheny County lists municipal land use ordinances on WPRDC but with no district map.
- Houston deed restrictions. Not published as data anywhere.
- Newer substation data than 2017 outside OpenStreetMap.

## Not public or not free

- Nationwide parcels are paid (Regrid and similar). Zoning is covered above.
- Utility tariffs for large loads and substation spare capacity in Texas: only by asking the utility.
- Do not use third party mirrors of utility data (for example Databasin copies of SCE): use the utility's own download.

## Rules for adding a source

1. Download only from the publisher's own site, and write the URL here.
2. Put a fetch function in `scripts/data/fetch.py` so anyone can rebuild the data.
3. Keep raw files out of git. Commit a cleaned CSV only when it is under about 20 MB.
4. Add it to `poprocks/sources.py`, so the app can name it and say how old it is.
