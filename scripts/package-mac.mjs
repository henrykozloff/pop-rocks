// Packages Pop Rocks as a Mac app (Apple Silicon and Intel) and zips it for a GitHub release.
// Usage: npm run package:mac      (runs next build first)
// The app gets an ad-hoc signature, not an Apple Developer ID; see README for how to open it the first time.
import fs from "node:fs";
import path from "node:path";
import { execFileSync } from "node:child_process";
import os from "node:os";
import { packager } from "@electron/packager";

const root = path.resolve(import.meta.dirname, "..");
const pkg = JSON.parse(fs.readFileSync(path.join(root, "package.json"), "utf8"));
const stage = path.join(root, "dist", "stage");
const outDir = path.join(root, "dist");
const archs = (process.env.ARCHS || "arm64,x64").split(",");

if (!fs.existsSync(path.join(root, "out", "index.html"))) throw new Error("Run next build first (out/ is missing)");

// Stage only what the app needs: the static site and the Electron shell.
fs.rmSync(stage, { recursive: true, force: true });
fs.mkdirSync(stage, { recursive: true });
fs.cpSync(path.join(root, "out"), path.join(stage, "out"), { recursive: true });
fs.cpSync(path.join(root, "electron"), path.join(stage, "electron"), { recursive: true });
fs.writeFileSync(
  path.join(stage, "package.json"),
  JSON.stringify({ name: "pop-rocks", productName: "Pop Rocks", version: pkg.version, main: "electron/main.cjs" }, null, 2),
);

const electronVersion = JSON.parse(fs.readFileSync(path.join(root, "node_modules", "electron", "package.json"), "utf8")).version;

for (const arch of archs) {
  const [appDir] = await packager({
    dir: stage,
    out: outDir,
    name: "Pop Rocks",
    platform: "darwin",
    arch,
    electronVersion,
    icon: path.join(root, "brand", "icon.icns"),
    appBundleId: "dev.poprocks.app",
    appCategoryType: "public.app-category.business",
    appVersion: pkg.version,
    appCopyright: "MIT License",
    asar: true,
    overwrite: true,
    prune: false,
    darwinDarkModeSupport: true,
  });
  // On a Mac, add an ad-hoc signature (no Apple account) so Apple Silicon runs the renamed app cleanly.
  // Ad-hoc sign so macOS doesn't call the app "damaged". On a Mac that's codesign; elsewhere rcodesign (cargo install apple-codesign).
  const app = path.join(appDir, "Pop Rocks.app");
  if (process.platform === "darwin") execFileSync("codesign", ["--force", "--deep", "--sign", "-", app]);
  else {
    const rcodesign = [process.env.RCODESIGN, path.join(os.homedir(), ".cargo/bin/rcodesign"), "rcodesign"].find((c) => c && (c === "rcodesign" || fs.existsSync(c)));
    try {
      execFileSync(rcodesign, ["sign", app], { stdio: ["ignore", "ignore", "inherit"] });
    } catch {
      console.warn("rcodesign not found, so this build is unsigned. Install it with: cargo install --locked apple-codesign --bin rcodesign");
    }
  }
  const zip = path.join(outDir, `PopRocks-mac-${arch}.zip`);
  fs.rmSync(zip, { force: true });
  // -y keeps the framework symlinks intact, which macOS needs to launch the app
  execFileSync("zip", ["-qry", zip, "Pop Rocks.app"], { cwd: appDir });
  console.log(`${zip} (${(fs.statSync(zip).size / 1e6).toFixed(0)} MB)`);
}
fs.rmSync(stage, { recursive: true, force: true });
