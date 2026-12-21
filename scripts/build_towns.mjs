// Builds the place search: every US town of 1,000 people or more (public/data/towns.json) and every
// ZIP code (public/data/zips.json), so a search for "Ashburn, VA" or "20147" works offline.
//
// Source: GeoNames, https://www.geonames.org (CC BY 4.0), by way of two npm packages that repackage
// its downloads. Get them and unpack each one, then point this script at the folder:
//
//   mkdir -p data/raw/towns && cd data/raw/towns
//   npm pack all-the-cities@3.1.0 zipcodes@8.0.0
//   for f in *.tgz; do mkdir -p "${f%.tgz}" && tar xzf "$f" -C "${f%.tgz}"; done
//   cd - && node scripts/build_towns.mjs data/raw/towns
import fs from "node:fs";
import path from "node:path";
import { PbfReader } from "pbf"; // comes with maplibre-gl

const raw = process.argv[2] ?? "data/raw/towns";
const out = "public/data";
const lower48 = JSON.parse(fs.readFileSync(`${out}/states.json`, "utf8"))
  .features.filter((f) => f.properties.covered)
  .map((f) => f.properties.abbr)
  .sort();
const save = (name, data) => {
  fs.writeFileSync(path.join(out, name), JSON.stringify(data));
  console.log(name, `${(fs.statSync(path.join(out, name)).size / 1e6).toFixed(2)} MB`);
};

// Towns. The package is one protobuf file; field numbers are from its own reader (index.js).
// Coordinates are stored as steps from the row before, in 1/100000 of a degree.
const pbf = new PbfReader(fs.readFileSync(path.join(raw, "all-the-cities-3.1.0/package/cities.pbf")));
let x = 0, y = 0;
const towns = [];
while (pbf.pos < pbf.length) {
  const town = pbf.readMessage(
    (field, t, p) => {
      if (field === 2) t.name = p.readString();
      else if (field === 3) t.country = p.readString();
      else if (field === 7) t.kind = p.readString();
      else if (field === 8) t.state = p.readString();
      else if (field === 9) t.pop = p.readVarint();
      else if (field === 10) t.lon = (x += p.readSVarint()) / 1e5;
      else if (field === 11) t.lat = (y += p.readSVarint()) / 1e5;
    },
    { pop: 0 },
  );
  // PPLX is a neighborhood of a bigger city, which would shadow real towns of the same name
  if (town.country === "US" && lower48.includes(town.state) && town.kind !== "PPLX") towns.push(town);
}
towns.sort((a, b) => b.pop - a.pop || a.name.localeCompare(b.name));
save("towns.json", {
  source: "GeoNames, places of 1,000 people or more (CC BY 4.0)",
  states: lower48,
  names: towns.map((t) => t.name),
  st: towns.map((t) => lower48.indexOf(t.state)),
  xy: towns.flatMap((t) => [Math.round(t.lon * 1e4), Math.round(t.lat * 1e4)]),
  pop: towns.map((t) => t.pop),
});

// ZIP codes. The package keeps them as "exports.codes = {...};", read here as plain JSON.
const js = fs.readFileSync(path.join(raw, "zipcodes-8.0.0/package/lib/codes.js"), "utf8");
const codes = JSON.parse(js.slice(js.indexOf("{"), js.indexOf("}};") + 2));
// Rows rounded to 1/100 of a degree are mail-only codes for one company, with names like "Contest Mail"
const exact = (v) => Math.round(v * 100) / 100 !== v;
const zips = Object.values(codes).filter((z) => lower48.includes(z.state) && (exact(z.latitude) || exact(z.longitude)));
zips.sort((a, b) => a.zip.localeCompare(b.zip));
const cities = [...new Set(zips.map((z) => `${z.city}, ${z.state}`))];
const cityAt = new Map(cities.map((c, i) => [c, i]));
save("zips.json", {
  source: "GeoNames postal codes (CC BY 4.0)",
  cities,
  zip: zips.map((z) => z.zip).join(""),
  city: zips.map((z) => cityAt.get(`${z.city}, ${z.state}`)),
  xy: zips.flatMap((z) => [Math.round(z.longitude * 1e3), Math.round(z.latitude * 1e3)]),
});
console.log(`${towns.length} towns, ${zips.length} ZIP codes`);
