// The desktop shell. It starts the Python engine on this computer, waits until it answers, and shows
// the app in its own window. Nothing leaves the machine.
const { app, BrowserWindow, dialog, shell } = require("electron");
const { spawn } = require("node:child_process");
const net = require("node:net");
const path = require("node:path");

let engine = null,
  win = null;

const freePort = () =>
  new Promise((resolve, reject) => {
    const probe = net.createServer().once("error", reject);
    probe.listen(0, "127.0.0.1", () => {
      const { port } = probe.address();
      probe.close(() => resolve(port));
    });
  });

// In the packaged app the engine is one program with its own Python inside. In the repo it is `python -m poprocks`.
function startEngine(port) {
  const args = ["--port", String(port)];
  if (app.isPackaged)
    return spawn(path.join(process.resourcesPath, "pop-rocks-engine", "pop-rocks-engine"), args, { stdio: "ignore" });
  return spawn(process.env.POP_ROCKS_PYTHON || "python3", ["-m", "poprocks", ...args], {
    cwd: path.join(__dirname, ".."),
    stdio: "inherit",
  });
}

async function ready(url) {
  for (let tries = 0; tries < 240; tries++) {
    if (engine.exitCode !== null) throw new Error("The engine stopped before it was ready.");
    try {
      if ((await fetch(`${url}/api/start`)).ok) return;
    } catch {}
    await new Promise((r) => setTimeout(r, 250));
  }
  throw new Error("The engine took longer than a minute to start.");
}

async function open() {
  win = new BrowserWindow({
    width: 1480,
    height: 920,
    minWidth: 1100,
    minHeight: 680,
    title: "Pop Rocks",
    backgroundColor: "#F3F8F5",
    webPreferences: { contextIsolation: true, sandbox: true },
  });
  // Links to data sources open in the normal browser
  win.webContents.setWindowOpenHandler(({ url }) => {
    if (/^https?:\/\//.test(url)) shell.openExternal(url);
    return { action: "deny" };
  });
  const url = `http://127.0.0.1:${await freePort()}`;
  engine = startEngine(new URL(url).port);
  engine.on("error", () => {});
  try {
    await ready(url);
    await win.loadURL(url);
  } catch (e) {
    dialog.showErrorBox(
      "Pop Rocks couldn't start",
      `${e.message} Quit and open it again. If it keeps happening, download the newest version.`,
    );
    app.quit();
  }
}

// Opening the app twice brings the first window forward
if (app.requestSingleInstanceLock()) {
  app.whenReady().then(open);
  app.on("second-instance", () => {
    if (win?.isMinimized()) win.restore();
    win?.focus();
  });
  app.on("window-all-closed", () => app.quit());
  app.on("quit", () => engine?.kill());
} else app.quit();
