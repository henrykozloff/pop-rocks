// Where every number in a site report comes from, and how fresh it is. The site report prints a
// short tag under each figure ("EIA-861, 2025"), the sources fold lists them in full with links,
// and the ranked CSV of your own sites names them in its column headers.
// Dates match data/MANIFEST.md. Where a publisher gives no date, the tag says so.

export type Source = { short: string; asOf: string; name: string; url: string };

export const SRC = {
  substations: { short: "OpenStreetMap", asOf: "Dec 2026", name: "OpenStreetMap substations, with estimates from where HIFLD lines end", url: "https://www.openstreetmap.org/copyright" },
  lines: { short: "HIFLD", asOf: "undated copy", name: "HIFLD electric transmission lines (US Dept. of Homeland Security), public per state copy", url: "https://hifld-geoplatform.hub.arcgis.com/" },
  plants: { short: "EIA-860M", asOf: "Oct 2026", name: "EIA-860M monthly generator inventory", url: "https://www.eia.gov/electricity/data/eia860m/" },
  utility: { short: "HIFLD via PNNL", asOf: "last release", name: "Electric retail service territories (HIFLD, PNNL copy)", url: "https://eedgis.pnnl.gov/arcgis/rest/services/Hosted/Electric_Service_Territories/FeatureServer/0" },
  price: { short: "EIA-861", asOf: "2025", name: "EIA-861 sales to industrial customers", url: "https://www.eia.gov/electricity/data/eia861/" },
  queue: { short: "Berkeley Lab", asOf: "end of 2025", name: "Berkeley Lab, Queued Up interconnection queue data", url: "https://emp.lbl.gov/queues" },
  rail: { short: "BTS/FRA", asOf: "Oct 2026", name: "BTS/FRA North American Rail Network and BTS intermodal terminals", url: "https://geodata.bts.gov/" },
  highways: { short: "FHWA", asOf: "Aug 2025", name: "FHWA National Highway System, interstates and freeways", url: "https://geodata.bts.gov/datasets/usdot::national-highway-system-nhs/about" },
  ports: { short: "Army Corps", asOf: "2023", name: "U.S. Army Corps of Engineers, Principal Ports of the United States", url: "https://www.iwr.usace.army.mil/About/Technical-Centers/WCSC-Waterborne-Commerce-Statistics-Center/" },
  gas: { short: "EIA", asOf: "2020", name: "EIA natural gas pipelines, hosted by USDOT", url: "https://www.eia.gov/naturalgas/data.php" },
  flood: { short: "FEMA", asOf: "Dec 2026", name: "FEMA National Flood Hazard Layer, 100 year zones", url: "https://msc.fema.gov/portal/search" },
  water: { short: "EPA", asOf: "Mar 2026", name: "EPA community water system service areas, version 3", url: "https://www.epa.gov/ground-water-and-drinking-water/community-water-system-service-area-boundaries" },
  brownfields: { short: "EPA ACRES", asOf: "Dec 2026", name: "EPA brownfield properties (ACRES, Facility Registry Service)", url: "https://www.epa.gov/brownfields" },
  labor: { short: "BLS QCEW", asOf: "2026 Q2", name: "BLS Quarterly Census of Employment and Wages", url: "https://www.bls.gov/cew/" },
  parcels: { short: "County tax rolls", asOf: "Dec 2026", name: "NJ Office of GIS parcel composite and Allegheny County assessments", url: "https://github.com/hkozloff4/pop-rocks/blob/main/data/MANIFEST.md" },
  towns: { short: "GeoNames", asOf: "2020 copy", name: "GeoNames towns of 1,000 people or more", url: "https://www.geonames.org/" },
  places: { short: "Natural Earth", asOf: "v5", name: "Natural Earth big cities and urban areas", url: "https://www.naturalearthdata.com/" },
} satisfies Record<string, Source>;

export type SourceId = keyof typeof SRC;

// "EIA-861, 2025"
export function tag(s: Pick<Source, "short" | "asOf">) {
  return `${s.short}, ${s.asOf}`;
}

// Spare capacity, by the utility that published it. SCE says which refresh; the others were
// downloaded from the utility's own portal in December 2026.
const CAPACITY_DATES: Record<string, string> = { SCE: "June 2026" };
export function capacitySource(u: { id: string; source: string; url: string }): Source {
  return { short: u.id === "SCE" ? "SCE ICA" : u.id, asOf: CAPACITY_DATES[u.id] ?? "Dec 2026", name: u.source.replace(/, \w+ \d{4} refresh$/, ""), url: u.url };
}

// Zoning, by market. Most maps were downloaded in December 2026; two are older than that.
const ZONING_DATES: Record<string, string> = { "Unincorporated LA County": "2014 map", "Dallas Fort Worth cities": "2024 atlas" };
export function zoningSource(z: { market: string; source: string; url: string }): Source {
  return { short: z.market, asOf: ZONING_DATES[z.market] ?? "Dec 2026", name: z.source, url: z.url };
}

// The site model: when it was trained, on what.
export function modelSource(m: { trained: string; kind?: string }): Source {
  const d = new Date(`${m.trained}T12:00:00`);
  const asOf = isNaN(d.getTime()) ? m.trained : d.toLocaleString("en-US", { month: "short", year: "numeric" });
  return { short: "Pop Rocks model", asOf: `trained ${asOf}`, name: `Pop Rocks ${m.kind ?? "site"} model, trained on public site lists`, url: "https://github.com/hkozloff4/pop-rocks#how-the-scores-work" };
}
