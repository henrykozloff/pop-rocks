// Packages Pop Rocks as a Mac app and zips it for a GitHub release.
// Usage: npm run package:mac      (builds the web app and the engine first)
// The Python engine inside only runs on the kind of chip it was built on, so each Mac packages its own kind.
// With the Apple settings in scripts/apple.mjs set, the app is signed with a Developer ID and notarized,
// so it opens with a double click. Without them it gets an ad-hoc signature; see README for how to open it.
import fs from "node:fs";
import path from "node:path";
import { execFileSync } from "node:child_process";
import os from "node:os";
import { packager } from "@electron/packager";
import { apple } from "./apple.mjs";

const root = path.resolve(import.meta.dirname, "..");
const pkg = JSON.parse(fs.readFileSync(path.join(root, "package.json"), "utf8"));
const stage = path.join(root, "dist", "stage");
const outDir = path.join(root, "dist");
const arch = process.arch;
const engine = path.join(root, "build", "pop-rocks-engine");

const licenses = path.join(root, "build", "licenses");

if (!fs.existsSync(engine)) throw new Error("Run node scripts/build-engine.mjs first (build/pop-rocks-engine is missing)");

// The app itself is only the Electron shell. The engine goes in beside it, with the data and the web app inside.
fs.rmSync(stage, { recursive: true, force: true });
fs.mkdirSync(stage, { recursive: true });
fs.cpSync(path.join(root, "electron"), path.join(stage, "electron"), { recursive: true });
fs.writeFileSync(
  path.join(stage, "package.json"),
  JSON.stringify({ name: "pop-rocks", productName: "Pop Rocks", version: pkg.version, main: "electron/main.cjs" }, null, 2),
);

const electronVersion = JSON.parse(fs.readFileSync(path.join(root, "node_modules", "electron", "package.json"), "utf8")).version;

// Developer ID signing. The main app only needs JIT for Electron's JavaScript engine, and the Python engine needs to
// load its own math libraries. The helper apps keep Electron's defaults.
const osxSign = apple
  ? {
      identity: apple.identity,
      continueOnError: false,
      optionsForFile: (file) =>
        file.endsWith("Pop Rocks.app") ? { entitlements: ["com.apple.security.cs.allow-jit"] }
        : file.endsWith("/pop-rocks-engine") ? { entitlements: ["com.apple.security.cs.allow-unsigned-executable-memory", "com.apple.security.cs.disable-library-validation"] }
        : null,
    }
  : undefined;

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
  // The engine is copied by hand. The packager's own copy turns the links inside it into full paths on the Mac that
  // built it, and then it runs nowhere else. The list stays, empty, because the step below is skipped without one.
  extraResource: [],
  afterCopyExtraResources: [
    ({ buildPath }) => {
      const resources = path.join(buildPath, "Pop Rocks.app", "Contents", "Resources");
      fs.cpSync(engine, path.join(resources, "pop-rocks-engine"), { recursive: true, verbatimSymlinks: true });
      fs.cpSync(licenses, path.join(resources, "licenses"), { recursive: true });
    },
  ],
  overwrite: true,
  prune: false,
  darwinDarkModeSupport: true,
  extendInfo: { LSMinimumSystemVersion: "14.0" }, // the oldest macOS the engine's math library runs on
  // Signs with the Developer ID, then has Apple notarize the app. Both are skipped without the Apple settings.
  osxSign,
  osxNotarize: apple?.notarize,
});
const app = path.join(appDir, "Pop Rocks.app");
// A link that leaves the app only works on the Mac that built it, so stop here if there is one
for (const file of fs.readdirSync(app, { recursive: true, withFileTypes: true })) {
  if (!file.isSymbolicLink()) continue;
  const link = path.join(file.parentPath, file.name);
  if (path.isAbsolute(fs.readlinkSync(link)) || !fs.existsSync(link)) throw new Error(`${link} points outside the app`);
}
if (!fs.existsSync(path.join(app, "Contents", "Resources", "pop-rocks-engine", "pop-rocks-engine"))) throw new Error("The engine is missing from the app");
if (apple) {
  // Fail the build here if macOS wouldn't open the app with a double click
  execFileSync("spctl", ["--assess", "--type", "execute", "--verbose=2", app], { stdio: "inherit" });
} else if (process.platform === "darwin") {
  // No Apple account: add an ad-hoc signature so macOS doesn't call the renamed app "damaged"
  execFileSync("codesign", ["--force", "--deep", "--sign", "-", app]);
} else {
  // Same ad-hoc signature off a Mac, with rcodesign (cargo install apple-codesign)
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
fs.rmSync(stage, { recursive: true, force: true });
