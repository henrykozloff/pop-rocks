// Copies MapLibre's worker into public/ as a classic script (no ES export),
// so the app can start it from a blob URL anywhere: web host, desktop app, sandboxed preview.
import fs from "node:fs";
const src = fs.readFileSync("node_modules/maplibre-gl/dist/maplibre-gl-worker.mjs", "utf8");
const out = src.replace(/\/\/# sourceMappingURL=.*$/m, "").replace(/;?\s*export\s*\{[^}]*\}\s*;?\s*$/, ";");
if (/\bexport\s*\{/.test(out.slice(-200))) throw new Error("worker export not stripped");
fs.mkdirSync("public/vendor", { recursive: true });
fs.writeFileSync("public/vendor/maplibre-worker.js", out);
console.log("worker copied", out.length);
