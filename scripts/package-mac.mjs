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
import { clean, dist, fill, root, shell, size } from "./shell.mjs";

const arch = process.arch;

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
  ...shell(),
  platform: "darwin",
  icon: path.join(root, "brand", "icon.icns"),
  appBundleId: "dev.poprocks.app",
  appCategoryType: "public.app-category.business",
  darwinDarkModeSupport: true,
  extendInfo: { LSMinimumSystemVersion: "14.0" }, // the oldest macOS the engine's math library runs on
  afterCopyExtraResources: [({ buildPath }) => fill(path.join(buildPath, "Pop Rocks.app", "Contents", "Resources"))],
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
const zip = path.join(dist, `PopRocks-mac-${arch}.zip`);
fs.rmSync(zip, { force: true });
// -y keeps the framework symlinks intact, which macOS needs to launch the app
execFileSync("zip", ["-qry", zip, "Pop Rocks.app"], { cwd: appDir });
console.log(size(zip));
clean();
