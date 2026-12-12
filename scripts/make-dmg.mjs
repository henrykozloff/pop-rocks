// Wraps each packaged Pop Rocks.app in a .dmg with a drag-to-Applications window.
// Runs on a Mac only (it needs hdiutil). Usage, after npm run package:mac:
//   node scripts/make-dmg.mjs
// The GitHub release workflow runs this on a macOS runner.
import fs from "node:fs";
import path from "node:path";
import { execFileSync } from "node:child_process";

if (process.platform !== "darwin") throw new Error("Building a .dmg needs macOS");

const root = path.resolve(import.meta.dirname, "..");
const dist = path.join(root, "dist");
const archs = (process.env.ARCHS || "arm64,x64").split(",");

for (const arch of archs) {
  const app = path.join(dist, `Pop Rocks-darwin-${arch}`, "Pop Rocks.app");
  if (!fs.existsSync(app)) throw new Error(`Missing ${app}. Run npm run package:mac first.`);
  const spec = path.join(dist, `dmg-${arch}.json`);
  fs.writeFileSync(
    spec,
    JSON.stringify(
      {
        title: "Pop Rocks",
        icon: path.join(root, "brand", "icon.icns"),
        background: path.join(root, "brand", "dmg-background.png"),
        "icon-size": 100,
        window: { size: { width: 600, height: 380 } },
        format: "UDZO",
        contents: [
          { x: 170, y: 190, type: "file", path: app },
          { x: 430, y: 190, type: "link", path: "/Applications" },
        ],
      },
      null,
      2,
    ),
  );
  const dmg = path.join(dist, `PopRocks-mac-${arch}.dmg`);
  fs.rmSync(dmg, { force: true });
  execFileSync("npx", ["-y", "appdmg@0.6.6", spec, dmg], { stdio: "inherit" });
  fs.rmSync(spec);
  console.log(`${dmg} (${(fs.statSync(dmg).size / 1e6).toFixed(0)} MB)`);
}
