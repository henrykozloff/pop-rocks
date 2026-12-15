# Data manifest

Every public source Pop Rocks uses or should use for national coverage. Each one comes from its
publisher's own site. `scripts/data/fetch.py` downloads the ones marked **script**; run
`python3 scripts/data/fetch.py --list` to see them. Raw files land in `data/raw/` (not in git),
cleaned CSVs in `data/clean/`.

Gathered December 15, 2026. URLs were checked against each publisher's page that day. The
cloud workspace this list was built in could not reach most government hosts, so none of these
files have been downloaded yet. The first run of `fetch.py` on a normal internet connection
(a Mac, or a Claude Code session with open network access) does that.

## What Pop Rocks has today

| Layer | Source | Coverage | Problem |
| --- | --- | --- | --- |
| Transmission lines | HIFLD lines (state extracts from a public mirror) | Lower 48 | Fine, but should come from the NASA copy below |
| Substations | Guessed from where line ends meet | Lower 48 | Not real substations. Replace with NOAA 2017 + OpenStreetMap |
| Power plants | EIA-860M, October 2026 (`scripts/build_plants.py`) | Lower 48 | Done. 14,499 operating plants and 1,573 planned, as of October 2026 |
| Spare capacity | SCE ICA, June 2026 | SCE area only (LA County outside the City of LA, Inland Empire) | The only market with real load capacity |
| Site model | 1,492 data centers | National | OK |
| Warehouse model | 80 Amazon fulfillment centers from about 2014 | National | Far too small and old. Retrain on EPA FRS + OpenStreetMap warehouses |

## National sources

| Key | What it is | Publisher and URL | Format, size | Date | Access |
| --- | --- | --- | --- | --- | --- |
| `eia860m` | Every US generator 1 MW and up: operating, planned (with planned online date), retired. Plant lat/lon, MW, fuel, status, balancing authority | EIA, https://www.eia.gov/electricity/data/eia860m/xls/october_generator2026.xlsx (older months move to `archive/xls/`; the script finds the newest) | xlsx, 14 MB | October 2026 data, released November 24, 2026. Downloaded December 15, 2026 and used for `public/data/plants.json` | script |
| `eia860` | Annual plant file: lat/lon, utility, balancing authority, grid voltage at the plant | EIA, https://www.eia.gov/electricity/data/eia860/xls/eia8602025.zip | zip of xlsx | 2025 final | script |
| `eia861` | Sales, revenue and customers by utility and class. Industrial revenue ÷ MWh gives each utility's industrial power price | EIA, https://www.eia.gov/electricity/data/eia861/zip/f8612025.zip ; older years now at `.../eia861/archive/zip/f861YYYY.zip` | zip of xlsx | 2025 final | script (tries 2025, then 2024, in both folders) |
| `lbnl` | Every project in every US interconnection queue through 2025: location (county), MW, type, status, dates | Berkeley Lab "Queued Up", https://eta-publications.lbl.gov/sites/default/files/2026-05/lbnl_ix_queue_data_file_thru2025.xlsx | xlsx, CC BY 4.0 | end of 2025 | script |
| `queues` | Live queues from CAISO, ERCOT, PJM, MISO, SPP, NYISO, ISO-NE, pulled from each ISO's own site | ISOs via the open source `gridstatus` Python library | CSV per ISO | live | script |
| `hifld` | Transmission lines, retail service territories (which utility serves a site), power plants, ISO regions, planning and control areas | HIFLD Open energy layers, now served by NASA: https://maps.nccs.nasa.gov/mapping/rest/services/hifld_open/energy/FeatureServer (layers 21, 26, 2, 28, 25, 23) | ArcGIS to GeoJSON | HIFLD's last release | script |
| `substations` | Real substations with names and voltages | HIFLD Electric Power Substations as published by NOAA Marine Cadastre, https://marinecadastre.gov/downloads/data/mc/ElectricPowerSubstation.zip (fallback: NOAA's own service, https://imagery.coast.noaa.gov/arcgis/rest/services/OceanReports/ElectricPowerSubstations/MapServer) | zip (shapefile or gdb) | 2017 | script |
| `osm_substations` | Substations mapped in OpenStreetMap, with voltage tags, newer than HIFLD | OpenStreetMap via Overpass, https://overpass-api.de/api/interpreter | JSON per state | live | script (slow, by name only) |
| `osm_industrial` | Industrial land use areas, warehouses and factory buildings | OpenStreetMap via Overpass | JSON per state | live | script (slow, by name only) |
| `cbp` | Manufacturing (NAICS 31-33), warehousing (493, 4931) and trucking (484) establishments, jobs and payroll by county | Census County Business Patterns API, https://api.census.gov/data/2023/cbp | CSV | 2023 | script |
| `rail` | Every rail line with owner (RROWNER1 to 3) and trackage rights. Tells the site report whether a site can get rail service and from which railroad | BTS/FRA North American Rail Network Lines, https://services.arcgis.com/xOi1kZaI0eWDREZv/ArcGIS/rest/services/NTAD_North_American_Rail_Network_Lines/FeatureServer/0 (data dictionary: https://doi.org/10.21949/1528950) | ArcGIS to GeoJSON, about 250,000 segments, public domain | October 19, 2026 | script |
| `intermodal` | Rail to truck terminals (trailer and container on flatcar). Distance to the nearest one matters for depots and distribution | BTS Intermodal Freight Facilities Rail TOFC/COFC, https://services.arcgis.com/xOi1kZaI0eWDREZv/ArcGIS/rest/services/NTAD_Intermodal_Freight_Facilities_Rail_TOFC_COFC/FeatureServer/0 | ArcGIS to GeoJSON, points, public domain | NTAD current | script |
| `water` | Service area of every community water system (44,000+), with PWSID and population served. Answers "which water utility serves this site" | EPA ORD, https://github.com/USEPA/ORD_SAB_Model/raw/refs/heads/main/Version_History/PWS_Boundaries_Latest.zip (EPA's own GitHub); service: https://services.arcgis.com/cJ9YHowT8TU7DUyn/arcgis/rest/services/Water_System_Boundaries/FeatureServer | zip (shapefile or gpkg), public domain | Version 3, March 2026 | script |
| `brownfields` | Brownfield properties assessed or cleaned up with EPA grants, with address and lat/lon. Former industrial land is often the cheapest place to put a factory or depot | EPA FRS ACRES layer, https://services.arcgis.com/cJ9YHowT8TU7DUyn/ArcGIS/rest/services/FRS_INTERESTS_ACRES/FeatureServer/0 | ArcGIS to GeoJSON, about 34,000 points, EPA public domain | updated weekly (source revised May 2026) | script |
| `flood` | FEMA 100 year flood zones (SFHA, zones A and V) inside each Atoms market box. A site in one needs flood insurance and raised floors | FEMA National Flood Hazard Layer, served by NASA's HIFLD copy, https://maps.nccs.nasa.gov/mapping/rest/services/hifld_open/national_flood_hazard/FeatureServer/5 | ArcGIS to GeoJSON, one file per market, public domain | HIFLD's copy of NFHL | script |
| `gas` | Natural gas pipelines with operator and type (interstate, intrastate), gas utility service territories, compressor stations and market hubs. For sites that need gas for backup generation or process heat | Pipelines: EIA's file as hosted by USDOT, https://geo.dot.gov/server/rest/services/hosted/Natural_Gas_Pipelines_US_EIA/FeatureServer/0 (January 2020 vintage). The rest: HIFLD Open energy layers on NASA's server (script picks them by name) | ArcGIS to GeoJSON, public domain | 2020 (pipelines), HIFLD's last release (others) | script |
| `ports` | Top 150 US ports by tonnage (total, imports, exports) and the National Highway System, including STRAHNET and intermodal connectors | Ports: USACE data on NOAA, https://coast.noaa.gov/arcgis/rest/services/Hosted/PrincipalPorts/FeatureServer/0. Highways: FHWA via BTS, https://services.arcgis.com/xOi1kZaI0eWDREZv/ArcGIS/rest/services/NTAD_National_Highway_System/FeatureServer/0 (dictionary: https://doi.org/10.21949/1529838) | ArcGIS to GeoJSON, public domain | NHS August 8, 2025 | script |
| `rates` | Average residential, commercial and industrial power price for every utility, with the zip codes it serves. Lets the site report say what power costs at an address | NREL on OpenEI, https://data.openei.org/files/8563/iou_zipcodes_2024.csv and https://data.openei.org/files/8563/non_iou_zipcodes_2024.csv (page: https://catalog.data.gov/dataset/u-s-electric-utility-companies-and-rates-look-up-by-zip-code-2024) | CSV, CC BY 4.0 | 2024 (built from EIA-861) | script. Note: OpenEI's tariff database (URDB) needs an API key, so it is left out |
| `qcew` | Jobs, average weekly wage and location quotient by county for manufacturing (31-33), warehousing (493), trucking (484) and all private work. Tells Atoms what labor costs and how deep the pool is | BLS QCEW open data, `https://data.bls.gov/cew/data/api/{year}/{quarter}/industry/{code}.csv` (guide: https://www.bls.gov/cew/additional-resources/open-data/csv-data-slices.htm) | CSV, public domain. Script writes `data/clean/qcew_county_<year>q<q>.csv` | newest quarter (script searches back) | script |
| `parcels` | Industrial parcels with acreage, land and building value, year built. NJ side of the NY metro (MOD-IV property class 4B) and all Allegheny County parcels (filter CLASSDESC to INDUSTRIAL) | NJ: NJ Office of GIS statewide composite, https://services2.arcgis.com/XVOqAjTOJ5P6ngMu/arcgis/rest/services/Parcels_Composite_NJ_WM/FeatureServer/0 (owner names redacted by state law). Allegheny: county assessments on WPRDC, https://data.wprdc.org/datastore/dump/518b583f-7cc8-4f60-94d0-174cc98310dc | ArcGIS to GeoJSON; CSV | NJ edited August 2026; Allegheny monthly | script |
| `frs` | Every EPA regulated facility with NAICS and lat/lon. Filtered to factories, warehouses and trucking: the best free national list of real industrial sites | EPA Facility Registry Service, https://ordsext.epa.gov/FLA/www3/state_files/national_single.zip (page: https://www.epa.gov/frs/frs-facilities-state-single-file-csv-download) | zip of CSV | current | script |

## Utility load capacity (the part that matters most)

Load capacity means MW of new load a stretch of line can take without upgrades. That is the
number an Atoms site team needs. Most utilities only publish capacity for solar (hosting capacity),
which is a different number. DOE keeps the national list:
https://www.energy.gov/eere/us-atlas-electric-distribution-system-hosting-capacity-maps

| Market | Utility | What's public | Download | Status in Pop Rocks |
| --- | --- | --- | --- | --- |
| LA County, Inland Empire | SCE | Load capacity per line segment (ICA) | CSV from https://drpep.sce.com/drpep/ | Done (v1.1.0) |
| City of Los Angeles | LADWP | Load map listed by DOE | Map only, no export found | Gap |
| Bay Area, Central Valley | PG&E | Load capacity, now on the GRIP portal https://grip.pge.com (rules: https://www.pge.com/en/about/doing-business-with-pge/interconnections/distributed-resource-planning-data-and-maps.html) | Needs a free account; contact GRIPdata@pge.com. Checked again December 15: still no public export | Owner signs up, then download |
| San Diego | SDG&E | ICA load and DG | Needs an account | Owner signs up |
| New York City, Westchester | Con Edison | MW of new load per 3 phase feeder section (`SC_SECTION`) | `utilities` script: ArcGIS layer `CECONY_EV_Storage_Prod/FeatureServer/0` | Script ready |
| Upstate NY (Buffalo, Albany, Syracuse) | National Grid | `load_capacity_headroom` MW per feeder, plus substation bank rating and peak | `utilities` script: `systemdataportal.nationalgrid.com` NYSDP layers | Script ready |
| Massachusetts (Boston suburbs, Worcester, North Shore) | National Grid | Feeder rating (`SN__MVA_`), peak MVA by year with a five year forecast, and percent loaded. Rating minus peak is the room | `utilities` script: `MASDP/MASDP_Feeders/MapServer/0` (also `MASDP_Substations`, `MASDP_Proposed_Substation`) | Script ready |
| Rhode Island | Rhode Island Energy (former National Grid RI) | `Potential_Load`: available load capacity in MVA per feeder, with a ten year peak forecast; substation bank rating and last year's peak | `utilities` script: `RISDP/RISDP_feeders/MapServer/0` and `RISDP/Hosting_Capacity_All/MapServer/1` | Script ready |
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

Goal: site to zoning district to the uses that district allows, handed to the site report and
the local AI so it stops guessing. Zoning is set by each city or county, so there is no free
national zoning map. The `zoning` source in the script pulls the official files for the markets
Pop Rocks opens on. `data/zoning_districts.csv` is a starter list of each city's industrial
district codes; every row still needs checking against that city's zoning code (column
`verified`), and the allowed uses per building type still need adding from each code.

### Atoms markets (script: `zoning`)

| Market | Source and URL | Format | Notes |
| --- | --- | --- | --- |
| New York City | NYC Dept of City Planning, `services5.arcgis.com/GfwWNkhOj9bNBqoJ/.../nyzd/FeatureServer/0` | ArcGIS | Field ZONEDIST. Industrial is M1, M2, M3 |
| New Jersey side of NY metro | Each town zones on its own; no statewide zoning file | Not gathered | Gap. Stand-in: `parcels` pulls NJ parcels taxed as industrial (class 4B), which shows where industrial use exists today |
| City of Los Angeles | LA City open data, https://data.lacity.org/d/jjxn-vhan | GeoJSON | Field ZONE_CMPLT; base zone sits inside qualifiers, like [Q]M2-1 |
| Rest of LA County, Inland Empire | California Statewide Zoning (Governor's Office of Planning and Research), https://gis.data.ca.gov/datasets/Gov-OPR::california-statewide-zoning-south | Shapefile, GeoJSON (about 750 MB) | 535 of 539 California cities and counties, collected 2021 to 2022. Local codes as written. Download from the page by hand; the hub warns large exports often fail on first request |
| Unincorporated LA County | LA County Dept of Regional Planning, `arcgis.gis.lacounty.gov/arcgis/rest/services/DRP/Open_Data/MapServer/3` | ArcGIS (script: `la_county`) | Fields ZONE, Z_DESC, Z_CATEGORY. Last full refresh December 2014, so check newer cases on GIS-NET. Covers the county's own land only, not its 88 cities |
| San Francisco | SF open data, https://data.sf.gov (dataset 3i4a-hu95) | GeoJSON | Industrial is PDR and M districts |
| Rest of Bay Area | California Statewide Zoning North, https://gis.data.ca.gov/datasets/Gov-OPR::california-statewide-zoning-north | as above | Same caveats |
| Seattle | City of Seattle, `gisdata.seattle.gov/.../COS_PlanningAndLandUse/MapServer/5` | ArcGIS | Industrial is IG1, IG2, IB, IC |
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

Realistic free coverage: the city cores of all ten Atoms markets, all of California, and the DFW
region with a standard schema. Suburbs outside those (New Jersey, Allegheny County, Miami-Dade
cities, Seattle suburbs) and allowed uses in plain terms need either more city files or a paid
national product.

## URLs that moved (checked December 15, 2026)

- EIA-861: 2025 is at `eia861/zip/f8612025.zip`; 2024 and 2023 moved to `eia861/archive/zip/`. Script handles both.
- EIA-860M: each month moves from `xls/` to `archive/xls/` once a newer one is out. Script tries both for the last six months.
- NOAA substations zip: same URL as before (NOAA InPort item 66139). Added NOAA's map service as a fallback.
- HIFLD Open: DHS retired the site in 2025; NASA's `maps.nccs.nasa.gov/.../hifld_open/` copy is the one to use (already in the script).
- PG&E: the old DRPEP portal is now GRIP and needs an account.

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
4. Say in the app's Sources list (lib/constants.ts) what each layer comes from and how old it is.
