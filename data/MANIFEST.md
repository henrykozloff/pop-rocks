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
| `queues` | CAISO, ERCOT, MISO, NYISO and SPP downloaded. **PJM needs a free PJM Data Miner API key** (`PJM_API_KEY`). **ISO-NE timed out** (`irtt.iso-ne.com` did not answer) |
| `hifld` | **Failed.** NASA's HIFLD server only answers over IPv6, and this network has no IPv6 route. Utility territories come from PNNL's copy instead (`territories`) |
| `territories` | Downloaded from PNNL, 2,863 utility service territories |
| `substations` | **Gone.** NOAA took the 2017 HIFLD substation file down (404), and on the second run NOAA's map service fallback answered "Token Required", so it is not public either. OpenStreetMap replaces it |
| `osm_substations` | Downloaded for all 49 states from Overpass, with a few retries on busy servers. 57,665 substations kept |
| `cbp` | Downloaded. The Census API now needs a key, so the script reads the free flat file `cbp23co.zip` instead |
| `frs` | Downloaded, then filtered to factories, warehouses and trucking (54 MB CSV, kept out of git) |
| `utilities` | Con Edison, National Grid NY, National Grid MA (1,045 feeders) and Rhode Island Energy (352 feeders, 24,284 substation bank records) downloaded. **PG&E and SDG&E need free accounts** the owner has to create |
| `ornl_catalog` | Downloaded, 30 capacity datasets listed in `data/clean/ornl_capacity_datasets.csv` |
| `zoning` | All ten markets plus unincorporated LA County (130 MB) downloaded. Seattle's own server was down, so the script uses the city's ArcGIS Online copy of the same layer |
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
| Transmission lines | HIFLD lines (state extracts from a public mirror) | earlier build | `lines.json` | Lower 48. Should move to the NASA copy once it is reachable. HIFLD doesn't say which lines carry direct current, so `poprocks/atlas.py` lists the six long ones by hand (Pacific Intertie, Intermountain, Neptune, Quebec to New England, CU and Square Butte). They are drawn, but never count as supply |
| Substations | OpenStreetMap, plus estimates from HIFLD line ends where OSM has none within a mile | `scripts/build_substations.py` | `substations.json` | Lower 48. Estimated ones are marked and only kept at 69 kV and up. One estimate in Sayreville, NJ had taken its 500 kV from the Neptune line and was set to 230 by hand. A retired 1,100 kV test yard in Lyons, OR has its voltage left out. 18 whose own name says retired, abandoned, former or future are left out |
| Power plants | EIA-860M, October 2026 | `scripts/build_plants.py` | `plants.json` | 14,499 operating plants and 1,573 planned |
| Spare capacity | SCE ICA (June 2026), Con Edison EV load map, National Grid NY load headroom, National Grid MA feeder room, Rhode Island Energy potential load | `scripts/build_capacity.py` | `capacity.json` | SCE area, New York City and Westchester, upstate New York, Massachusetts (National Grid towns), Rhode Island. 245,448 points on 7,375 circuits. 103 raw points that claimed more than 1,200 amps at their line's voltage are left out. Each point keeps its utility's EIA number, and only that utility's own customers are shown it. Everywhere else the app says it is not published |
| Utility and price | PNNL service territories, EIA-861 2025 industrial sales | `scripts/build_utilities.py` | `utilities.json` | Lower 48, 2,821 territories. 1,054 use the utility's own price, the rest their state's average. 42 are left out: sellers to other utilities, ones with 1 to 3 customers, and city utilities drawn in the wrong state. EIA's site refused the script in December 2026, so those 42 were taken out of the file already here with the script's own rules |
| Who serves each spot | OpenStreetMap substation operators and the utilities' own capacity maps, matched to the PNNL territories, with EIA-861 2025 prices per utility and state | `scripts/build_serving.py` | `serving.json` (0.4 MB) | Lower 48, 23,509 points of proof for 833 utilities. In overlapping territories it names the right one 87.3% of the time (`--check`) |
| Interconnection queue | Berkeley Lab, through 2025 | `scripts/build_queue.py` | `queue.json` | 1,771 counties, 1,720 GW active. 7.3 GW could not be placed in a county (Mexico entries and misspelled counties) |
| Zoning | Each city's own zoning map | `scripts/build_zoning.py` | `zoning/<market>.json` | Ten preset markets plus unincorporated LA County and Houston's city limits, below |
| Freight rail | BTS/FRA North American Rail Network, October 2026; BTS intermodal terminals | `scripts/build_rail.py` | `rail.json` (3.8 MB), `data/clean/intermodal_terminals.csv` | Lower 48. 134,876 track pieces: main lines, industrial leads, spurs, sidings and yards in service (abandoned, removed, out of service, trail and ferry lines dropped), with owner and trackage rights. 241 terminals |
| Flood zones | FEMA National Flood Hazard Layer, 100 year zones (A and V, floodways marked) | `scripts/build_flood.py` | `flood/<market>.json` (8.3 MB in all) | The ten preset market boxes only. Outside them the app says there is no flood map loaded. A building is measured by the share of its floor in each zone, open land by its middle point |
| Interstates and freeways | FHWA National Highway System via BTS, functional classes 1 and 2 (August 2025) | `scripts/build_highways.py` | `highways.json` (0.6 MB) | Lower 48, 2,478 routes. Replaces the Natural Earth roads; the site models measure freeway distance from it |
| Gas pipelines | EIA interstate and intrastate pipelines, as hosted by USDOT (2020) | `scripts/build_gas.py` | `gas.json` (0.8 MB) | Lower 48, 252 operators. Local gas mains are not public |
| Jobs and pay | BLS QCEW, 2026 Q2, private employers | `scripts/build_labor.py` | `labor.json` (0.2 MB), `data/clean/qcew_county_2026q2.csv` | 3,099 counties. Values BLS hides stay blank. Connecticut reports by planning region, which doesn't match the county map, so its counties have no row |
| Closest big city | Natural Earth 1:10m populated places (public domain), https://www.naturalearthdata.com/downloads/10m-cultural-vectors/10m-populated-places/ | `scripts/build_data.py` | `places.json` | US cities. The report and the site model measure to the closest one of 100,000 people and up, counted by metro area |
| Towns and ZIP codes | GeoNames (CC BY 4.0) | `scripts/build_towns.mjs` | `towns.json` (0.6 MB), `zips.json` (1.4 MB) | 16,298 towns of 1,000 people or more and 40,532 ZIP codes in the lower 48. Mail-only ZIP codes without a real location are left out |
| Site model | Factories (EPA FRS) | `training/build_training.py`, `training/train.py` | `factory_model.json` | National, tested by holding out one Census division at a time. The data center and warehouse models are kept in `training/models/` |
| Land grid | ESA WorldCover 2021, Terrain Tiles, Overture Maps | `scripts/build_land.py` | `land.npz` (9 MB) | Lower 48, half mile cells: share that is open, slope class, and whether it is protected |
| National sites | The land grid, plus every grid layer above | `scripts/build_sites.py` | `../sites.db` (33 MB) | 9,000 sites in 48 states, each with the land cover and height of the 3.2 mile square around it |
| Sun and air | NASA POWER hourly climatology, and its daily record for the dull days | `scripts/build_climate.py` | `climate.json` (2.5 MB) | Lower 48, one point every degree or so, 12 months by 24 hours |
| Big buildings | Overture Maps buildings, addresses and land use | `scripts/build_buildings.py` | `../buildings.db` (40 MB) | Lower 48, 219,145 buildings of 50,000 square feet and up that could hold automation, 29.5 billion square feet. Schools, stores, offices, homes and the like are left out where the map marks them. Arenas, outlets, offices, hotels, jails, self storage and senior homes go by their names, and so do reservoirs, dams and water works. A name the map puts on two or more shops or hotels, and hardly ever on a warehouse, counts as a chain. Its buildings are left out unless they are marked as a warehouse or far bigger than its usual shop. Anything over 20 m tall and under 200,000 square feet that nothing marks as industrial is left out too. 44% have a known use. Where an address gives a county or township for the town, as all of New Jersey does, the ZIP code's post office town stands in. A building with no address borrows the town of the closest one that has it, up to 3 km off, and past that the post office's town for the closest ZIP code. Tried on 20,000 buildings whose town is known, the first is right 94% of the time and the second 75%. 69% have a street address, 76% a height. One with no address or name is called by the closest street, which leaves 2% with nothing. It is the ground each one covers, so upper floors aren't counted |
| Streets | Overture Maps streets | `scripts/build_streets.py` | `streets.npz` (11 MB) | Lower 48, 574,140 named streets: freeways, main roads and through streets, with the smallest ones only beside a big building. For drawing only, no number comes from them |
| County outlines | Census Bureau county outlines at 1:500,000, 2021, https://www2.census.gov/geo/tiger/GENZ2021/shp/cb_2021_us_county_500k.zip (shapefile, the last one with Connecticut's eight counties) | `scripts/build_counties.py` | `counties.json` (4.1 MB) | Lower 48, 3,108 counties. Against the full outlines, 9 of 222,674 buildings fall in the wrong state and 113 in the wrong county |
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
| `rates` | Average residential, commercial and industrial power price for every utility, with the zip codes it serves. Lets the site report say what power costs at an address | NREL on OpenEI, https://data.openei.org/files/8563/iou_zipcodes_2024.csv and https://data.openei.org/files/8563/non_iou_zipcodes_2024.csv (page: https://catalog.data.gov/dataset/u-s-electric-utility-companies-and-rates-look-up-by-zip-code-2024) | CSV, CC BY 4.0 | 2024 (built from EIA-861) | script. Note: OpenEI's tariff database (URDB) needs an API key, so it is left out |
| `qcew` | Jobs, average weekly wage and location quotient by county for manufacturing (31-33), warehousing (493), trucking (484) and all private work. Tells a site team what labor costs and how deep the pool is | BLS QCEW open data, `https://data.bls.gov/cew/data/api/{year}/{quarter}/industry/{code}.csv` (guide: https://www.bls.gov/cew/additional-resources/open-data/csv-data-slices.htm) | CSV, public domain. Script writes `data/clean/qcew_county_<year>q<q>.csv` | newest quarter (script searches back) | script |
| `parcels` | Industrial parcels with acreage, land and building value, year built. All of New Jersey's MOD-IV property class 4B and all Allegheny County parcels (filter CLASSDESC to INDUSTRIAL). The app no longer uses them | NJ: NJ Office of GIS statewide composite, https://services2.arcgis.com/XVOqAjTOJ5P6ngMu/arcgis/rest/services/Parcels_Composite_NJ_WM/FeatureServer/0 (owner names redacted by state law). Allegheny: county assessments on WPRDC, https://data.wprdc.org/dataset/property-assessments (file `assessments.csv`), placed with WPRDC's parcel centroids, https://data.wprdc.org/dataset/parcel-centroids-in-allegheny-county-with-geographic-identifiers (March 2025) | ArcGIS to GeoJSON; CSV | NJ edited August 2026; Allegheny assessments monthly (December 1, 2026) | script |
| `frs` | Every EPA regulated facility with NAICS and lat/lon. Filtered to factories, warehouses and trucking: the best free national list of real industrial sites | EPA Facility Registry Service, https://ordsext.epa.gov/FLA/www3/state_files/national_single.zip (page: https://www.epa.gov/frs/frs-facilities-state-single-file-csv-download) | zip of CSV, cleaned to `data/clean/frs_industrial_facilities.csv` (54 MB, not in git) | current | script; trains the factory and warehouse models |
| (by hand) | Towns with population, and ZIP codes with their location, for the place search | GeoNames, https://www.geonames.org. Its own download server is blocked from the cloud, so this copy comes through two npm packages that repackage it: `all-the-cities` 3.1.0 (published March 2020) and `zipcodes` 8.0.0 (October 2018). Steps are at the top of `scripts/build_towns.mjs` | npm tarballs, CC BY 4.0 | 2020 and 2018. A fresh copy of `cities1000.zip` and `US.zip` from GeoNames would bring populations up to date | by hand |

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
| 51 real buildings and the service their listings say they have, to test the guess and to show beside it | Each row of `data/truth/services.csv` names its own listing | Listing pages and PDFs, typed by hand, with the exact words kept and anything added up said in `note`. `building` is the spot of the 20 that are surely on the map | 2025 and 2026 | Quoted |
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
| AEP Ohio's 500 MW for two Intel fabs, mentioned beside the chip plant estimate | https://www.aol.com/intel-aep-ohio-deal-reveals-100203213.html | Web page | | Quoted |
| Energy by step in a battery cell line (Yuan and others, 2017), as tabled by Liu and others, 2021 | https://pmc.ncbi.nlm.nih.gov/articles/PMC8050716 | Table, typed into `poprocks/plants.py` | 2017 and 2021 | Open access, quoted |
| Berkeley Lab, Speed to Power: how long utility studies and line extensions take (page 5, note 9) | https://eta-publications.lbl.gov/sites/default/files/2026-06/lbnl_large_loads_speed_to_power_final_1.pdf | PDF | June 2026 | Quoted |

NLCD, the USGS land cover map, was the first choice but its server can't be reached from the cloud.
WorldCover misses small wetlands and says nothing about soil, and the app says so.

## Metered buildings (added December 24, 2026)

What real buildings draw, to hold the app's estimates against. Script: `meters`, then
`scripts/build_meters.py`. `scripts/benchmark_meters.py` prints the comparison.

| Source | URL | Coverage | Date | Terms |
| --- | --- | --- | --- | --- |
| California Energy Commission, building energy benchmarking (AB 802) | https://www.energy.ca.gov/sites/default/files/2026-09/2025_Download_ADA.xlsx | Excel. California, 50,000 square feet and up, 4,711 kept | 2025 | None stated |
| Seattle, building energy benchmarking | https://cos-data.seattle.gov/resource/teqw-tu6e.csv | CSV. 82 kept | The newest year each building filed, 2022 on | Public domain |
| New York City, Local Law 84 | https://data.cityofnewyork.us/resource/5zyy-y8am.csv | CSV. 572 kept | 2022 to 2025 | None stated |
| Denver, building energy benchmarking | `https://www.arcgis.com/sharing/rest/content/items/<id>/data`, the ids are in the script | Excel, one file a year. 349 kept | 2023 to 2025 | As is |
| Philadelphia, building energy benchmarking | https://hub.arcgis.com/api/v3/datasets/236455b7f9e94603a1e2466d4e5b82e3_0/downloads/data | CSV. 126 kept | 2024 | As is |
| Department of Energy, Industrial Training and Assessment Centers database | https://itac.university/storage/ITAC_Database.zip | Excel. Visits by engineers to factories and warehouses, no names. 6,441 kept, 5,493 with the peak they are billed for | 2010 on | None stated |
| EIA, Commercial Buildings Energy Consumption Survey, one row a building | https://www.eia.gov/consumption/commercial/data/2018/xls/cbecs2018_final_public.csv, and the 1986 to 1995 files listed in the script | CSV and text. 1,045 warehouses kept, no places. 452 say what the year's highest peak was | 2018, 1995, 1992, 1989 and 1986 | Public domain |
| 17 warehouses known to run on robots, cranes or shuttles, and what each one's meter says | Each row of `data/truth/robot_warehouses.csv` names the page about its robots and the one with its power | Typed by hand, with the exact words kept. Most of the meters are in California's file, and the rest are from New York City, Massachusetts, Tallahassee's bond report and a newspaper's records request in Washington | 2025, and 2022 for Staten Island | Quoted |

What comes out, all in git:

- `data/clean/metered_buildings.csv`: 5,840 warehouses and factories. 4,344 are matched to a building in the app, by
  address and coordinates together, or by one of them when the size agrees or nothing speaks against it. Checked
  against county address points and city building records, about 1 match in 100 is the wrong roof. In New York City it
  is 1 in 10.
- `data/clean/metered_plants.csv`: 6,441 visits to factories and warehouses, by industry code.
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
| [Seattle](https://cos-data.seattle.gov/d/c4tj-daue) | 21 |
| [Los Angeles, 2020 on](https://data.lacity.org/d/ysqd-apz7) | 65 |
| [Los Angeles, 2010 to 2019](https://data.lacity.org/d/yaaf-cyfa) | 63 |
| [Los Angeles, before 2010](https://data.lacity.org/d/h8me-eag6) | 52 |
| [Chicago](https://data.cityofchicago.org/d/ydr8-5enu) | 75 |
| [New Orleans](https://data.nola.gov/d/72f9-bi28) | 4 |
| [New York City](https://data.cityofnewyork.us/d/dm9a-ab7w) | 47 |
| [Mesa](https://citydata.mesaaz.gov/d/dzpk-hxfb) | 31 |
| [Austin](https://datahub.austintexas.gov/d/3syk-w9eu) | 31 |
| [Dallas](https://www.dallasopendata.com/d/e7gq-4sah) | 39 |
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
| [Baltimore, 2015 to 2018](https://services1.arcgis.com/UWYHeuuJISiGmgXx/arcgis/rest/services/Housing_and_Building_Permits__2015_to_2018/FeatureServer/0) | 10 |
| [Baltimore, 2019 on](https://baltegis.baltimorecity.gov/mapping/rest/services/Housing/DHCD_Open_Baltimore_Datasets/FeatureServer/3) | 20 |
| [Somerville](https://data.somervillema.gov/d/nneb-s3f7) | 1 |
| [Providence](https://data.providenceri.gov/d/ufmm-rbej) | 3 |
| [Tucson, by issue date](https://gis.tucsonaz.gov/public/rest/services/PublicMaps/PermitsCode/MapServer/81) | 7 |
| [Tucson, all](https://gis.tucsonaz.gov/public/rest/services/MapTucsonSearches/PermitCodeSearch/MapServer/1) | 17 |
| [Tempe](https://services.arcgis.com/lQySeXwbBg53XWDi/arcgis/rest/services/building_permits/FeatureServer/0) | 5 |
| [Aurora](https://ags.auroragov.org/aurora/rest/services/OpenData/MapServer/44) | 10 |
| [Phoenix](https://mapportal.phoenix.gov/pds/rest/services/ShapePHX/ShapePHXPermitsPoints_DL/MapServer/0) | 1 |
| [Las Vegas](https://services1.arcgis.com/F1v0ufATbBQScMtY/arcgis/rest/services/BuildingPermits_MapData/FeatureServer/0) | 1 |
| [Pittsburgh](https://data.wprdc.org/dataset/pli-permits) | 2 |
| [Cook County](https://datacatalog.cookcountyil.gov/d/6yjf-dfxs) | 6 |

Kept in `data/clean/service_permits.csv`: 706 permits at 523 buildings, with the city's own words. Every permit found at one of
our buildings was read twice, each time without seeing the other reading, and only stays where both say that it is the
building's main service and give the same amps, count and volts. `covers` is "building" when both say it feeds all of
it. Phone numbers, emails and names were taken out of the words.

`scripts/build_records.py` puts them in `data/app/records.json`, beside the metered buildings above. It leaves out 12
buildings whose permits show they are homes or hotels, and permits whose words don't show the amps.

Read them with these in mind:

- Two in three don't say the volts. The app takes 480, which is what a service this big usually has, and says so.
- A permit says what was approved. The service can have changed since, so the newest one counts and the year is shown.
- Maricopa County's permits were looked at and left out, because its terms don't allow commercial use.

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
| Upstate NY (Buffalo, Albany, Syracuse) | National Grid | `load_capacity_headroom` MW per feeder, plus substation bank rating and peak | `utilities` script: `systemdataportal.nationalgrid.com` NYSDP layers | Done (December 2026). 84,850 line points, `data/clean/load_capacity_nationalgrid_ny.csv` |
| Massachusetts (Boston suburbs, Worcester, North Shore) | National Grid | Feeder rating (`SN__MVA_`), peak MVA by year with a five year forecast, and percent loaded. Rating minus peak is the room | `utilities` script: `MASDP/MASDP_Feeders/MapServer/0` (also `MASDP_Substations`, `MASDP_Proposed_Substation`) | Done (December 2026). 31,806 line points on 3 phase feeders, `data/clean/load_capacity_nationalgrid_ma.csv`. Room is the rating minus the larger of this year's peak and peak plus queued load (`MVA_LOAD_IN_QUEUE2`), times 0.9 to turn MVA into MW |
| Rhode Island | Rhode Island Energy (former National Grid RI) | `Potential_Load`: available load capacity in MVA per feeder, with a ten year peak forecast; substation bank rating and last year's peak | `utilities` script: `RISDP/RISDP_feeders/MapServer/0` and `RISDP/Hosting_Capacity_All/MapServer/1` | Done (December 2026). 21,671 line points, `data/clean/load_capacity_rhode_island.csv`. `Potential_Load` times 0.9 to turn MVA into MW |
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
conditional, not allowed). Every row is still `verified=no`: the readings come from the district
names and general knowledge of each code, not a line by line check of the city's use tables.
The app says so next to every zoning answer. Districts not in the list are treated as not
industrial (needs rezoning). In the DFW atlas, districts whose main nonresidential use is
industrial count as industrial. Planned districts and ones open to any nonresidential use say to
check the code, because the atlas doesn't say what each one allows.

| Market | Districts | Codes | Industrial codes |
| --- | --- | --- | --- |
| New York City | 5,492 | 206 | 89 (M districts and mixed M/R) |
| City of Los Angeles | 58,732 | 108 | 13 |
| San Francisco | 10,617 | 77 | 7 |
| Seattle | 3,627 | 178 | 6 |
| Austin | 22,560 | 31 | 5 |
| Dallas Fort Worth cities (atlas) | 53,660 | 1,652 | 156 |
| Pittsburgh | 1,071 | 57 | 5 |
| Indianapolis | 8,291 | 65 | 4 |
| City of Miami | 1,144 | 11 | 3 |
| Miami-Dade unincorporated | 4,248 | 60 | 4 |
| Houston | 26 (the city limits) | 1 (no zoning) | 0 |
| Unincorporated LA County | 14,613 | 60 | 6 (M-1, M-1.5, M-2, M-2.5, M-3, C-M; M-3 has no reading yet, so the app says to check the code) |

Gaps: the City of Dallas itself is not in the DFW atlas (about 130 nearby cities are). Houston
has no zoning, and the app says so inside its city limits only (Census Bureau Texas places, 2024,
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
| Dallas Fort Worth | National Zoning Atlas, DFW 2024, https://www.mercatus.org/sites/default/files/2024-10/tx_zoning_atlas_dfw_2024.zip | GeoJSON + CSV | Many DFW cities in one standard schema: district type (residential, mixed, nonresidential) and main nonresidential use (industrial, utilities, transportation ...). Dictionary: https://www.mercatus.org/sites/default/files/2024-09/zoning_atlas_data_dictionary_1.pdf |
| Houston | City of Houston has no zoning. Harris County parcels (with state land use codes) are free from the appraisal district, https://hcad.org/pdata/pdata-gis-downloads.html (shapefile, quarterly; field guide https://hcad.org/assets/uploads/pdf/resources/2026/GIS-ReadMeV3.pdf). Other Texas counties: TxGIO StratMap parcels, https://data.geographic.texas.gov/?s=land%20parcels (by county, shapefile). Both are manual downloads. Deed restrictions themselves are not in any public dataset | n/a | Land use is limited by private deed restrictions and city development rules, not districts. The site report should say so. City's no zoning letter: https://houstontx.gov/planning/DevelopRegs/docs_pdfs/2026/No-Zoning-Letter-and-Boundary-Map-061726.pdf |
| Texas outside cities | Texas counties mostly can't zone | n/a | Unincorporated land is usually unzoned. Say so in the report |
| Pittsburgh | City of Pittsburgh on WPRDC, https://data.wprdc.org/dataset/zoning | GeoJSON | Industrial is GI and UI. Allegheny County suburbs each zone on their own (gap) |
| Indianapolis | Indianapolis and Marion County, `gis.indy.gov/server/rest/services/OpenData/OpenData_PlanningZoning/MapServer` | ArcGIS | Script picks the layer named zoning. Industrial is I-1 to I-4 |
| Miami | City of Miami (Miami 21), `gis.miami.gov/.../ZoningMiami21/MapServer/5`; Miami-Dade unincorporated, `gisms.miamidade.gov/.../BusinessSiteSelection/MapServer/22` | ArcGIS | Industrial is D1, D2 (city) and IU districts (county). Other Miami-Dade cities zone on their own |

### National options

| Source | Coverage | Industrial? | Cost |
| --- | --- | --- | --- |
| National Zoning Atlas, https://www.zoningatlas.org (downloads at https://www.mercatus.org/state-and-regional-zoning-atlas-datasets) | Regional atlases only: DFW, Denver area, Massachusetts, New Hampshire, Montana, Hawaii, Middle Tennessee, Long Island, Northern Virginia, Hampton Roads | Yes, coded as nonresidential with main use | Free |
| California Statewide Zoning (OPR) | 535 of 539 California jurisdictions | Local codes only, no standard class | Free |
| Eviction Lab National Zoning and Land Use Database, https://evictionlab.org/national-zoning-and-land-use-database/ | 2,600+ cities | No: housing rules only (lot size, density, parking, height) | Free |
| Regrid Standardized Zoning, https://regrid.com/zoning | Parcel zoning for much of the US in one schema | Yes | Paid; owner's call |
| Zoneomics API, LightBox, Cotality | National zoning data products | Yes | Paid; owner's call |

Realistic free coverage: the city cores of all ten preset markets, all of California, and the DFW
region with a standard schema. Suburbs outside those (New Jersey, Allegheny County, Miami-Dade
cities, Seattle suburbs) and allowed uses in plain terms need either more city files or a paid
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
