import { fmtKv, fmtMi, type SiteReport } from "./score";
import { fmtCap } from "./capacity";

// Which kinds of industrial real estate the grid at a spot can likely support.
// Rules of thumb from typical loads and the voltage a utility serves them at.
// A screen only: real capacity needs a utility study.

export type AssetId = "kitchen" | "warehouse" | "fleet" | "factory" | "heavy";
export type FitLevel = "good" | "maybe" | "poor";

export const ASSETS: { id: AssetId; name: string; load: string; needs: string; atoms: string; hotspotKv: number }[] = [
  { id: "kitchen", name: "Kitchen", load: "Under 1 MW", needs: "Local power and a short drive to customers", atoms: "Robot run kitchens close to the people they deliver to", hotspotKv: 0 },
  { id: "warehouse", name: "Warehouse", load: "1 to 5 MW", needs: "A substation within a few miles and a highway", atoms: "Parts, spares and finished robots staged near customers", hotspotKv: 69 },
  { id: "fleet", name: "Fleet depot", load: "2 to 10 MW", needs: "A 69 kV+ substation close by, a highway and a city nearby", atoms: "Charging and service hubs for delivery robots and self driving trucks", hotspotKv: 69 },
  { id: "factory", name: "Factory", load: "10 to 50 MW", needs: "A 115 kV or stronger substation close by", atoms: "Robot and component assembly lines", hotspotKv: 115 },
  { id: "heavy", name: "Heavy plant", load: "50 MW and up", needs: "A 230 kV+ substation or 345 kV line next door", atoms: "Large scale manufacturing, or compute to train Atoms' AI", hotspotKv: 230 },
];

// The building types the app offers to pick. Atoms doesn't site kitchens, so they stay out of
// the pickers and the site report, though the fit rules below still cover them.
export const BUILDINGS = ASSETS.filter((a) => a.id !== "kitchen");

export type AssetFit = { id: AssetId; level: FitLevel; reason: string };

export function assetFits(r: SiteReport): AssetFit[] {
  const subMi = r.nearestSub?.mi ?? Infinity;
  const subKv = r.nearestSub?.props.kv ?? 0;
  const strongKv = r.strongestSub?.props.kv ?? 0;
  const strongMi = r.strongestSub?.mi ?? Infinity;
  const hvMi = r.nearestHv?.mi ?? Infinity;
  const ehvMi = r.nearestEhv?.mi ?? Infinity;
  const hwyMi = r.highway?.mi ?? Infinity;
  const cityMi = r.place?.mi ?? Infinity;

  const kitchen: AssetFit =
    (r.urban || cityMi <= 12) && subMi <= 6
      ? { id: "kitchen", level: "good", reason: r.urban ? "Inside a built up area, close to customers" : `${fmtMi(cityMi)} from ${r.place?.name}, close to customers` }
      : r.urban || cityMi <= 25
        ? { id: "kitchen", level: "maybe", reason: `${fmtMi(cityMi)} from the nearest city, a long drive for deliveries` }
        : { id: "kitchen", level: "poor", reason: "Too far from customers for delivery work" };

  const warehouse: AssetFit =
    subMi <= 4 && hwyMi <= 6
      ? { id: "warehouse", level: "good", reason: `Substation ${fmtMi(subMi)} away and a highway ${fmtMi(hwyMi)} away` }
      : subMi <= 8
        ? { id: "warehouse", level: "maybe", reason: hwyMi > 6 ? `Highway is ${fmtMi(hwyMi)} away` : `Nearest substation is ${fmtMi(subMi)} away` }
        : { id: "warehouse", level: "poor", reason: `No substation within 8 miles` };

  // Charging a fleet draws several MW at once, so it wants a 69 kV+ substation,
  // plus a highway and customers within a short drive.
  const nearCity = r.urban || cityMi <= 20;
  const fleet: AssetFit =
    strongKv >= 69 && strongMi <= 3 && hwyMi <= 5 && nearCity
      ? { id: "fleet", level: "good", reason: `${fmtKv(strongKv)} substation ${fmtMi(strongMi)} away, highway ${fmtMi(hwyMi)} away` }
      : strongKv >= 69 && strongMi <= 5 && hwyMi <= 10 && (r.urban || cityMi <= 35)
        ? { id: "fleet", level: "maybe", reason: hwyMi > 5 ? `Highway is ${fmtMi(hwyMi)} away` : !nearCity ? `${fmtMi(cityMi)} from the nearest city` : `${fmtKv(strongKv)} substation ${fmtMi(strongMi)} away` }
        : { id: "fleet", level: "poor", reason: strongKv < 69 || strongMi > 5 ? "No 69 kV+ substation within 5 miles" : "Too far from highways or customers" };

  const factory: AssetFit =
    strongKv >= 115 && strongMi <= 3
      ? { id: "factory", level: "good", reason: `${fmtKv(strongKv)} substation ${fmtMi(strongMi)} away` }
      : (strongKv >= 115 && strongMi <= 5) || hvMi <= 5
        ? { id: "factory", level: "maybe", reason: hvMi <= 5 ? `${fmtKv(r.nearestHv!.kv)} line ${fmtMi(hvMi)} away, would need a new tap` : `${fmtKv(strongKv)} substation ${fmtMi(strongMi)} away` }
        : { id: "factory", level: "poor", reason: subKv > 0 && subKv < 115 ? `Nearby grid is only ${fmtKv(subKv)}` : "No strong substation within 5 miles" };

  const bigGen = r.gen.totalMw >= 1000;
  const heavy: AssetFit =
    (strongKv >= 230 && strongMi <= 2) || ehvMi <= 2
      ? {
          id: "heavy",
          level: bigGen ? "good" : "maybe",
          reason: ehvMi <= 2 ? `${fmtKv(r.nearestEhv!.kv)} line ${fmtMi(ehvMi)} away${bigGen ? "" : ", but little power is made nearby"}` : `${fmtKv(strongKv)} substation ${fmtMi(strongMi)} away${bigGen ? "" : ", but little power is made nearby"}`,
        }
      : (strongKv >= 230 && strongMi <= 5) || ehvMi <= 6
        ? { id: "heavy", level: "maybe", reason: ehvMi <= 6 ? `345 kV+ line ${fmtMi(ehvMi)} away` : `${fmtKv(strongKv)} substation ${fmtMi(strongMi)} away` }
        : { id: "heavy", level: "poor", reason: "No 230 kV+ grid close enough" };

  return [withCapacity(kitchen, r, 0.5), withCapacity(warehouse, r, 1), withCapacity(fleet, r, 2), factory, heavy];
}

// Where the utility publishes it (SCE, Con Edison, National Grid, Rhode Island Energy) we know how much new
// load the local lines can take. Smaller uses run off those lines, so a line that is already
// full drops them a level. Factories and heavy plants need a new substation tap either way.
function withCapacity(f: AssetFit, r: SiteReport, minMw: number): AssetFit {
  const cap = r.capacity;
  if (!cap || f.level === "poor") return f;
  const mw = cap.best.mw;
  const who = cap.best.utility.id;
  if (mw < minMw) return { ...f, level: "maybe", reason: `${who} lines here can take only ${fmtCap(mw)} of new load` };
  return { ...f, reason: `${f.reason}. ${who} lines can take ${fmtCap(mw)} more` };
}

// The biggest use the grid here likely supports, for the headline.
export function bestFit(fits: AssetFit[]) {
  const order: AssetId[] = ["heavy", "factory", "fleet", "warehouse", "kitchen"];
  for (const level of ["good", "maybe"] as FitLevel[]) {
    const hit = order.find((id) => fits.find((f) => f.id === id)?.level === level);
    if (hit) return { asset: ASSETS.find((a) => a.id === hit)!, level };
  }
  return null;
}
