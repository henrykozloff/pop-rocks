"""Gathers the license of everything that ships inside the Mac app into build/licenses, one file per package.

Usage: python scripts/licenses.py      (scripts/build-engine.mjs runs it)
"""

import re
import shutil
import subprocess
import sysconfig
from importlib.metadata import distribution
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "build/licenses"
# The web app's packages and the window it opens in. Electron's own folder also holds Chromium's long list
WEB = ["react", "react-dom", "scheduler", "three", "@fontsource-variable/geist", "electron/dist"]
IS_LICENSE = re.compile(r"licen[sc]e|copying|notice", re.I)


def python_packages():
    """Every package in requirements.txt and everything those need to run."""
    lines = (ROOT / "requirements.txt").read_text().splitlines()
    waiting = [line for line in lines if line and not line.startswith("#")]
    found = {}
    while waiting:
        name = waiting.pop()
        if name.lower() not in found:
            found[name.lower()] = package = distribution(name)
            # Leaves out the optional extras and what only an older Python needs
            waiting += [re.match(r"[\w.-]+", need)[0] for need in package.requires or [] if ";" not in need]
    return found


def copy(files, name):
    """Copies a package's licenses, and stops the build when it has none."""
    files = [f for f in files if f.is_file()]
    if not files:
        raise SystemExit(f"No license found for {name}")
    for f in files:
        shutil.copy(f, OUT / f"{name} {f.name}")


def main():
    shutil.rmtree(OUT, ignore_errors=True)
    OUT.mkdir(parents=True)
    shutil.copy(ROOT / "LICENSE", OUT / "Pop Rocks LICENSE")
    shutil.copy(ROOT / "CREDITS.md", OUT / "Data CREDITS.md")
    for name, package in python_packages().items():
        listed = [f for f in package.files or [] if "dist-info" in str(f) and IS_LICENSE.search(f.name)]
        # numpy carries the licenses of the code inside it under the same few file names, so the folder goes in the name
        for f in listed:
            inside = [p for p in f.parts[2:-1] if p != name]
            copy([Path(package.locate_file(f))], " ".join([name, *inside]))
        if not listed:
            raise SystemExit(f"No license found for {name}")
    copy([Path(sysconfig.get_paths()["stdlib"]) / "LICENSE.txt"], "python")
    # npm leaves Electron itself for later, and its licenses come with it
    subprocess.run(["node", ROOT / "node_modules/electron/install.js"], check=True)
    for name in WEB:
        folder = ROOT / "node_modules" / name
        copy(
            [f for f in folder.iterdir() if IS_LICENSE.search(f.name)], name.split("/")[0 if "electron" in name else -1]
        )
    print(f"{len(list(OUT.iterdir()))} licenses in build/licenses")


if __name__ == "__main__":
    main()
