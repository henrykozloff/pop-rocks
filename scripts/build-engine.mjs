// Packs the Python engine, its data and the built web app into one folder that runs without Python installed.
// Usage: npm run build && node scripts/build-engine.mjs      (needs: pip install -r requirements-dev.txt)
// It builds for the kind of chip it runs on, so the Intel and Apple Silicon apps are built on their own machines.
import fs from "node:fs";
import path from "node:path";
import { execFileSync } from "node:child_process";

const root = path.resolve(import.meta.dirname, "..");
const python = process.env.POP_ROCKS_PYTHON || "python3";
if (!fs.existsSync(path.join(root, "web", "dist", "index.html"))) throw new Error("Run npm run build first (web/dist is missing)");

const data = ["data/app", "data/markets.json", "data/sites.db", "data/buildings.db", "data/truth/services.csv", "web/dist"].flatMap((p) => {
  const inside = fs.statSync(path.join(root, p)).isDirectory() ? p : path.dirname(p);
  return ["--add-data", `${path.join(root, p)}${path.delimiter}${inside}`];
});
// Tools for building and testing that packages mention without needing them
const unused = ["pandas", "scipy", "matplotlib", "PIL", "pyarrow", "tkinter", "IPython", "setuptools", "pkg_resources", "_distutils_hack",
  "packaging", "pytest", "_pytest", "readline", "curses"];
execFileSync(python, ["-m", "PyInstaller", "--noconfirm", "--clean", "--onedir", "--log-level", "WARN", "--name", "pop-rocks-engine",
  "--paths", root, "--distpath", path.join(root, "build"), "--workpath", path.join(root, "build", "work"), "--specpath", path.join(root, "build"),
  ...unused.flatMap((m) => ["--exclude-module", m]),
  ...data, path.join(root, "poprocks", "__main__.py")], { cwd: root, stdio: "inherit" });
console.log("built build/pop-rocks-engine");
// The licenses of what's inside have to travel with it
execFileSync(python, [path.join(root, "scripts", "licenses.py")], { cwd: root, stdio: "inherit" });
