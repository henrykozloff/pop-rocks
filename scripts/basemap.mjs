// Converts us-atlas TopoJSON (Census boundaries) into GeoJSON for the data build.
// Usage: node scripts/basemap.mjs <us-atlas dir> <out dir>
import fs from "node:fs";
import path from "node:path";
import { feature } from "topojson-client";

const [src, out] = process.argv.slice(2);
const states = JSON.parse(fs.readFileSync(path.join(src, "states-10m.json")));
const counties = JSON.parse(fs.readFileSync(path.join(src, "counties-10m.json")));
fs.writeFileSync(path.join(out, "states.raw.geojson"), JSON.stringify(feature(states, states.objects.states)));
fs.writeFileSync(path.join(out, "counties.raw.geojson"), JSON.stringify(feature(counties, counties.objects.counties)));
console.log("basemap converted");
