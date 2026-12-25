"""Gathers the license of everything that ships inside the desktop app into build/licenses, one file per package.

It stops the build when the engine holds a package that no license was found for.

Usage: python scripts/licenses.py      (scripts/build-engine.mjs runs it)
"""

import ast
import re
import shutil
import subprocess
import sys
import sysconfig
from importlib.metadata import distribution, packages_distributions
from pathlib import Path

from packaging.requirements import Requirement  # comes with PyInstaller

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "build/licenses"
# The web app's packages and the window it opens in. Electron's own folder also holds Chromium's long list
WEB = ["react", "react-dom", "scheduler", "three", "@fontsource-variable/geist", "electron/dist"]
IS_LICENSE = re.compile(r"licen[sc]e|copying|notice", re.I)


def python_packages():
    """Every package in requirements.txt and everything those need to run."""
    lines = (ROOT / "requirements.txt").read_text(encoding="utf-8").splitlines()
    waiting = [line for line in lines if line and not line.startswith("#")]
    found = {}
    while waiting:
        need = Requirement(waiting.pop())
        # Leaves out the optional extras, and what only an older Python or another kind of computer needs
        if need.name.lower() not in found and (not need.marker or need.marker.evaluate({"extra": ""})):
            found[need.name.lower()] = package = distribution(need.name)
            waiting += package.requires or []
    return found


def packed():
    """Every package PyInstaller put in the engine, by its name on PyPI. Python's own modules aren't one."""
    work = ROOT / "build/work/pop-rocks-engine"
    modules = ast.literal_eval((work / "PYZ-00.toc").read_text(encoding="utf-8"))[1]
    others = ast.literal_eval((work / "COLLECT-00.toc").read_text(encoding="utf-8"))[
        0
    ]  # the compiled ones, and files like click's
    files = [
        Path(file).as_posix().split("site-packages/")[1] for _, file, _ in modules + others if "site-packages/" in file
    ]
    tops = {re.split(r"[./]", f)[0] for f in files if ".dist-info/" not in f}
    known = packages_distributions()
    return {name.lower().replace("_", "-") for top in tops for name in known.get(top, [top])}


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
    packages = {**python_packages(), "pyinstaller": distribution("pyinstaller")}  # what starts the engine is its own
    if missing := packed() - {name.replace("_", "-") for name in packages}:
        raise SystemExit(f"The engine holds packages without a license: {', '.join(sorted(missing))}")
    for name, package in packages.items():
        listed = [f for f in package.files or [] if "dist-info" in str(f) and IS_LICENSE.search(f.name)]
        # numpy carries the licenses of the code inside it under the same few file names, so the folder goes in the name
        for f in listed:
            inside = [p for p in f.parts[2:-1] if p != name]
            copy([Path(package.locate_file(f))], " ".join([name, *inside]))
        if not listed:
            raise SystemExit(f"No license found for {name}")
    # Next to Python's own modules, or on Windows one folder up
    copy([Path(sysconfig.get_paths()["stdlib"]) / "LICENSE.txt", Path(sys.base_prefix) / "LICENSE.txt"], "python")
    copy([ROOT / "scripts/python-notices.txt"], "python")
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
