// What the Mac and the Windows packaging have in common: the Electron shell, and the engine that goes in beside it.
import fs from "node:fs";
import path from "node:path";

export const root = path.resolve(import.meta.dirname, "..");
export const dist = path.join(root, "dist");
export const { version } = JSON.parse(fs.readFileSync(path.join(root, "package.json"), "utf8"));
const stage = path.join(dist, "stage");
const engine = path.join(root, "build", "pop-rocks-engine");

/** The packager's settings that every kind of computer shares. The app itself is only the Electron shell. */
export function shell() {
  if (!fs.existsSync(engine)) throw new Error("Run node scripts/build-engine.mjs first (build/pop-rocks-engine is missing)");
  fs.rmSync(stage, { recursive: true, force: true });
  fs.mkdirSync(stage, { recursive: true });
  fs.cpSync(path.join(root, "electron"), path.join(stage, "electron"), { recursive: true });
  fs.writeFileSync(
    path.join(stage, "package.json"),
    JSON.stringify({ name: "pop-rocks", productName: "Pop Rocks", version, main: "electron/main.cjs" }, null, 2),
  );
  return {
    dir: stage,
    out: dist,
    name: "Pop Rocks",
    platform: process.platform,
    arch: process.arch,
    electronVersion: JSON.parse(fs.readFileSync(path.join(root, "node_modules", "electron", "package.json"), "utf8")).version,
    appVersion: version,
    appCopyright: "MIT License",
    asar: true,
    // The engine is copied by hand, see `fill`. The list stays, empty, because the step after it is skipped without one.
    extraResource: [],
    overwrite: true,
    prune: false,
  };
}

/** Puts the engine in, with the data and the web app inside it. The packager's own copy turns the links in it into full
 * paths on the computer that built it, and then it runs nowhere else. */
export function fill(resources) {
  fs.cpSync(engine, path.join(resources, "pop-rocks-engine"), { recursive: true, verbatimSymlinks: true });
  fs.cpSync(path.join(root, "build", "licenses"), path.join(resources, "licenses"), { recursive: true });
}

export const clean = () => fs.rmSync(stage, { recursive: true, force: true });
export const size = (file) => `${file} (${(fs.statSync(file).size / 1e6).toFixed(0)} MB)`;
