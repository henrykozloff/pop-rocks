export type Region = {
  id: string;
  name: string;
  state: string;
  bounds: [number, number, number, number];
  note: string;
};

// Starter metros. Each one sits in a state whose full grid data ships with the app.
// Preset views: US cities where Atoms lists an office or has announced work
// (company profile, Oct 2026). The map itself covers the lower 48 states.
export const REGIONS: Region[] = [
  { id: "la", name: "Los Angeles", state: "CA", bounds: [-118.75, 33.6, -117.55, 34.3], note: "Atoms headquarters, ports of LA and Long Beach" },
  { id: "sf", name: "SF Bay Area", state: "CA", bounds: [-122.65, 37.2, -121.55, 38.15], note: "San Francisco and Mountain View offices" },
  { id: "sea", name: "Seattle", state: "WA", bounds: [-122.75, 47.15, -121.85, 47.85], note: "Seattle office, cheap hydro power" },
  { id: "dfw", name: "Dallas Fort Worth", state: "TX", bounds: [-97.65, 32.5, -96.45, 33.25], note: "Dallas office, biggest US industrial market" },
  { id: "aus", name: "Austin", state: "TX", bounds: [-98.2, 29.95, -97.3, 30.65], note: "Austin office, Picnic expansion in 2025" },
  { id: "hou", name: "Houston", state: "TX", bounds: [-95.85, 29.45, -94.85, 30.15], note: "Picnic expansion, port and heavy power belt" },
  { id: "pit", name: "Pittsburgh", state: "PA", bounds: [-80.35, 40.2, -79.6, 40.75], note: "Pittsburgh office, robotics talent from CMU" },
  { id: "ind", name: "Indianapolis", state: "IN", bounds: [-86.55, 39.5, -85.75, 40.05], note: "Indianapolis office, central logistics hub" },
  { id: "mia", name: "Miami", state: "FL", bounds: [-80.6, 25.55, -80.05, 26.15], note: "Miami office, gateway to Latin America" },
  { id: "nyc", name: "New York metro", state: "NY / NJ", bounds: [-74.45, 40.5, -73.7, 41.0], note: "New York office and real estate team" },
];

export const US_BOUNDS: [number, number, number, number] = [-125, 24.5, -66.5, 49.5];

// Line and substation color by voltage (kV), in three plain tiers.
export const VOLTAGE_TIERS = [
  { id: "backbone", min: 345, name: "Backbone", kv: "345 kV and up", color: "#ff5c8a", meaning: "Long distance lines that can feed the biggest sites" },
  { id: "regional", min: 115, name: "Regional", kv: "115 to 300 kV", color: "#ffb43d", meaning: "The usual supply for factories and big warehouses" },
  { id: "local", min: 0, name: "Local", kv: "Under 115 kV", color: "#7c8aa8", meaning: "Neighborhood scale, enough for small sites" },
] as const;
export const UNKNOWN_KV_COLOR = "#46506a";

export function tierOf(kv: number) {
  return VOLTAGE_TIERS.find((t) => kv >= t.min) ?? null;
}

// Power plants: eleven fuels shown as four easy groups.
export const PLANT_GROUPS = [
  { id: "fossil", name: "Gas, coal and oil", color: "#ff7a2f", fuels: ["Gas", "Coal", "Oil"] },
  { id: "steady", name: "Nuclear and hydro", color: "#b18cff", fuels: ["Nuclear", "Hydro", "Geothermal"] },
  { id: "renewable", name: "Solar, wind and batteries", color: "#4ade80", fuels: ["Solar", "Wind", "Storage"] },
  { id: "other", name: "Other", color: "#94a3b8", fuels: ["Biomass", "Other"] },
] as const;

export const FUELS = PLANT_GROUPS.flatMap((g) => g.fuels.map((id) => ({ id, color: g.color as string, group: g.id as string })));

export function plantGroupOf(fuel: string) {
  return PLANT_GROUPS.find((g) => (g.fuels as readonly string[]).includes(fuel)) ?? PLANT_GROUPS[3];
}

export const SOURCES = [
  {
    layer: "Transmission lines",
    name: "HIFLD Electric Power Transmission Lines (US Dept. of Homeland Security)",
    detail: "Each line has its voltage and status. State extracts taken from a public mirror of the HIFLD open dataset.",
    url: "https://hifld-geoplatform.hub.arcgis.com/",
  },
  {
    layer: "Substations",
    name: "OpenStreetMap substations (Overpass API), plus estimates from HIFLD line ends",
    detail: "Mapped substations with their names, owners and voltages. Where OpenStreetMap has none within a mile, a 69 kV+ substation is estimated where two or more line ends meet.",
    url: "https://www.openstreetmap.org/copyright",
  },
  {
    layer: "Power plants",
    name: "EIA-860M, monthly US generator inventory (US Energy Information Administration)",
    detail: "Every generator of 1 MW and up as of October 2026, summed per plant and fuel. Rings are planned plants with their expected online month. Rooftop solar is not included.",
    url: "https://www.eia.gov/electricity/data/eia860m/",
  },
  {
    layer: "Spare capacity, Southern California",
    name: "SCE Integration Capacity Analysis, circuit segments (DRPEP)",
    detail: "June 2026 refresh. The load capacity column: MW of new load each stretch of SCE line can take without upgrades. SCE publishes it for information only.",
    url: "https://drpep.sce.com/drpep/",
  },
  {
    layer: "Spare capacity, New York City",
    name: "Con Edison EV and storage load capacity map",
    detail: "MW of new load each 3 phase feeder section can take. For information only.",
    url: "https://www.coned.com/en/business-partners/hosting-capacity",
  },
  {
    layer: "Spare capacity, upstate New York",
    name: "National Grid NY System Data Portal, EV load serving capacity",
    detail: "Load headroom in MW for each feeder. For information only.",
    url: "https://systemdataportal.nationalgrid.com/NY/",
  },
  {
    layer: "Spare capacity, Massachusetts and Rhode Island",
    name: "National Grid MA and Rhode Island Energy System Data Portals, feeder ratings and peaks",
    detail: "Massachusetts: feeder rating minus this year's peak and queued load. Rhode Island: the utility's potential load per feeder. Both are published in MVA and shown as MW at a 0.9 power factor. For information only.",
    url: "https://systemdataportal.nationalgrid.com/",
  },
  {
    layer: "Utility and power price",
    name: "Electric service territories (PNNL copy of HIFLD) and EIA-861 sales to industrial customers, 2025",
    detail: "Price is industrial revenue over sales for the utility that serves the site. Where the utility only delivers power, the state average is shown.",
    url: "https://www.eia.gov/electricity/data/eia861/",
  },
  {
    layer: "Interconnection queue",
    name: "Berkeley Lab, Queued Up: interconnection queue data through 2025",
    detail: "Active generator and battery projects per county from every US grid operator and many utilities.",
    url: "https://emp.lbl.gov/queues",
  },
  {
    layer: "Zoning",
    name: "City zoning maps for ten Atoms markets",
    detail: "NYC, Los Angeles city and unincorporated county (county map last fully refreshed in 2014), San Francisco, Seattle, Austin, Dallas Fort Worth suburbs (Texas Zoning Atlas), Pittsburgh, Indianapolis, Miami and Miami-Dade. What each district allows is Pop Rocks' reading of the code, not yet checked by the cities.",
    url: "https://github.com/hkozloff4/pop-rocks/blob/main/data/MANIFEST.md",
  },
  {
    layer: "Flood zones",
    name: "FEMA National Flood Hazard Layer, 100 year flood zones",
    detail: "Special flood hazard areas (zones A and V, with floodways) inside the ten Atoms market boxes, from FEMA's own map service.",
    url: "https://msc.fema.gov/portal/search",
  },
  {
    layer: "Freight rail",
    name: "BTS/FRA North American Rail Network, and BTS intermodal terminals",
    detail: "Every US rail line in service with its owner and the railroads that can run trains on it (October 2026), and the terminals where containers move between trains and trucks.",
    url: "https://geodata.bts.gov/",
  },
  {
    layer: "Water systems",
    name: "EPA Community Water System Service Area Boundaries, version 3",
    detail: "Which water system serves each place. About 25,000 boundaries come from the systems or states; about 19,000 are EPA estimates.",
    url: "https://www.epa.gov/ground-water-and-drinking-water/community-water-system-service-area-boundaries",
  },
  {
    layer: "Brownfields",
    name: "EPA brownfield properties (ACRES records in the Facility Registry Service)",
    detail: "Properties assessed or cleaned up with EPA brownfield grants, with their locations.",
    url: "https://www.epa.gov/brownfields",
  },
  {
    layer: "Gas pipelines",
    name: "EIA natural gas interstate and intrastate pipelines (2020 map, hosted by USDOT)",
    detail: "The big transmission pipelines and who runs them. The local gas company's mains are not public.",
    url: "https://www.eia.gov/naturalgas/data.php",
  },
  {
    layer: "Interstates and freeways",
    name: "FHWA National Highway System (BTS), functional classes 1 and 2",
    detail: "Every interstate and other freeway or expressway in the lower 48 states. The site models measure freeway distance from it.",
    url: "https://geodata.bts.gov/datasets/usdot::national-highway-system-nhs/about",
  },
  {
    layer: "Ports",
    name: "U.S. Army Corps of Engineers, Principal Ports of the United States, 2023",
    detail: "The 150 busiest ports by tons of cargo, each with the area the Corps counts it in.",
    url: "https://www.iwr.usace.army.mil/About/Technical-Centers/WCSC-Waterborne-Commerce-Statistics-Center/",
  },
  {
    layer: "Jobs and pay",
    name: "BLS Quarterly Census of Employment and Wages, 2026 Q2",
    detail: "Private jobs, average weekly wage and share of jobs by county for manufacturing, warehousing and trucking. BLS hides counties with only a few employers.",
    url: "https://www.bls.gov/cew/",
  },
  {
    layer: "Industrial parcels",
    name: "New Jersey parcel composite (NJ Office of GIS) and Allegheny County assessments (WPRDC)",
    detail: "Industrial properties on the tax roll, with acreage, address and use. New Jersey and Allegheny County only so far.",
    url: "https://github.com/hkozloff4/pop-rocks/blob/main/data/MANIFEST.md",
  },
  {
    layer: "Urban areas",
    name: "Natural Earth 1:10m urban areas",
    detail: "Built up areas, public domain.",
    url: "https://www.naturalearthdata.com/",
  },
  {
    layer: "State and county lines",
    name: "US Census Bureau cartographic boundaries (via us-atlas)",
    detail: "2017 boundaries at 1:10m.",
    url: "https://www.census.gov/geographies/mapping-files/time-series/geo/carto-boundary-file.html",
  },
  {
    layer: "Data center model training",
    name: "ATLAS data center map (public GitHub dataset)",
    detail: "US data center sites with exact coordinates, used to train the data center model.",
    url: "https://github.com/Ringmast4r/Global-Data-Center-Map",
  },
  {
    layer: "Warehouse and factory model training",
    name: "EPA Facility Registry Service, national file",
    detail: "Warehouses and truck terminals (NAICS 493 and 484) and factories (NAICS 31 to 33) with surveyed coordinates, up to 50 per state.",
    url: "https://www.epa.gov/frs/epa-frs-facilities-state-single-file-csv-download",
  },
  {
    layer: "Address search",
    name: "US Census Bureau Geocoder",
    detail: "Free public address lookup. Only the address you type is sent, and only when you search for one.",
    url: "https://geocoding.geo.census.gov/geocoder/",
  },
];
