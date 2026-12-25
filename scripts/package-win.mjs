// Packages Pop Rocks for Windows and wraps it in an installer for a GitHub release.
// Usage, on Windows: npm run package:win      (builds the web app and the engine first)
// It needs Inno Setup 6 (https://jrsoftware.org/isinfo.php), which writes the installer from scripts/windows.iss.
// Nobody signed it, so Windows warns about it the first time. See the README for how to open it.
import fs from "node:fs";
import path from "node:path";
import { execFileSync } from "node:child_process";
import { packager } from "@electron/packager";
import { clean, dist, fill, root, shell, size, version } from "./shell.mjs";

if (process.platform !== "win32") throw new Error("Building the Windows app needs Windows");

const [app] = await packager({
  ...shell(),
  icon: path.join(root, "brand", "icon.ico"),
  win32metadata: { CompanyName: "Pop Rocks", ProductName: "Pop Rocks", FileDescription: "Pop Rocks" },
  afterCopyExtraResources: [({ buildPath }) => fill(path.join(buildPath, "resources"))],
});
if (!fs.existsSync(path.join(app, "resources", "pop-rocks-engine", "pop-rocks-engine.exe"))) throw new Error("The engine is missing from the app");

const inno = path.join(process.env["ProgramFiles(x86)"], "Inno Setup 6", "ISCC.exe");
const name = `PopRocks-windows-${process.arch}`;
execFileSync(inno, ["/Qp", `/DVersion=${version}`, `/DApp=${app}`, `/O${dist}`, `/F${name}`, path.join(root, "scripts", "windows.iss")], { stdio: "inherit" });
console.log(size(path.join(dist, `${name}.exe`)));
clean();
