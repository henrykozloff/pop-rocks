// The desktop shell. It starts the Python engine on this computer, waits until it answers, and shows
// the app in its own window. Nothing leaves the machine.
const { app, BrowserWindow, dialog, ipcMain, screen, shell } = require("electron");
const { spawn } = require("node:child_process");
const fs = require("node:fs/promises");
const net = require("node:net");
const path = require("node:path");

let engine = null,
  win = null,
  quitting = false,
  lastWords = ""; // what the engine said before it stopped

const WINDOWS = process.platform === "win32";
const FOLDER = WINDOWS ? "AppData, Roaming, Pop Rocks" : "Library, Application Support, Pop Rocks";
const LOG = `What happened is written down in poprocks.log, in ${FOLDER}.`;

// The usual port, so the app finds what it remembered last time. Any free one if something else is using it.
const PORT = 47615;
const freePort = (port = PORT) =>
  new Promise((resolve, reject) => {
    const probe = net.createServer().once("error", (e) => (port ? resolve(freePort(0)) : reject(e)));
    probe.listen(port, "127.0.0.1", () => {
      const { port } = probe.address();
      probe.close(() => resolve(port));
    });
  });

// In the packaged app the engine is one program with its own Python inside. In the repo it is `python -m poprocks`.
// It stops by itself when the pipe to this shell closes, so a crash can't leave one behind.
function startEngine(port) {
  const args = ["--port", String(port), "--follow"];
  if (app.isPackaged) {
    const packed = spawn(path.join(process.resourcesPath, "pop-rocks-engine", "pop-rocks-engine"), args, {
      stdio: ["pipe", "ignore", "pipe"],
      windowsHide: true, // or Windows opens a black console window beside the app
    });
    packed.stderr.on("data", (said) => (lastWords = (lastWords + said).slice(-2000)));
    return packed;
  }
  return spawn(process.env.POP_ROCKS_PYTHON || (WINDOWS ? "python" : "python3"), ["-m", "poprocks", ...args], {
    cwd: path.join(__dirname, ".."),
    stdio: ["pipe", "inherit", "inherit"],
  });
}

async function ready(url) {
  for (let tries = 0; tries < 1200; tries++) {
    if (engine.exitCode !== null || engine.signalCode !== null) {
      const why = lastWords.trim().split("\n").pop();
      throw new Error(`The engine stopped before it was ready.${why ? `\n\n${why}\n\n` : " "}`);
    }
    try {
      if ((await fetch(`${url}/api/start`)).ok) return;
    } catch {}
    await new Promise((r) => setTimeout(r, 250));
  }
  throw new Error("The engine took longer than five minutes to start.");
}

async function open() {
  // A Mac shrinks a window that is bigger than its screen. Windows lets it hang over the edge.
  const { width, height } = screen.getPrimaryDisplay().workAreaSize;
  win = new BrowserWindow({
    width: Math.min(1480, width),
    height: Math.min(920, height),
    minWidth: Math.min(1100, width),
    minHeight: Math.min(680, height),
    autoHideMenuBar: true, // on Windows the menu would sit in the window. The Alt key still shows it
    title: "Pop Rocks",
    backgroundColor: "#F3F8F5",
    webPreferences: { contextIsolation: true, sandbox: true, preload: path.join(__dirname, "preload.cjs") },
  });
  // Links to data sources open in the normal browser
  win.webContents.setWindowOpenHandler(({ url }) => {
    if (/^https?:\/\//.test(url)) shell.openExternal(url);
    return { action: "deny" };
  });
  // Closing it while the page still loads stops the page, which would otherwise count as a failed start
  win.on("close", () => (quitting = true));
  win.loadFile(path.join(__dirname, "starting.html"));
  const url = `http://127.0.0.1:${await freePort()}`;
  engine = startEngine(new URL(url).port);
  engine.on("error", () => {});
  try {
    await ready(url);
    // An update answers at the same address, so don't show the old version's pages from the cache
    await win.webContents.session.clearCache();
    await win.loadURL(url);
    engine.once("exit", () => {
      if (quitting) return;
      dialog.showErrorBox("Pop Rocks stopped", `Open it again to go on. Your saved buildings are still there. ${LOG}`);
      app.quit();
    });
  } catch (e) {
    if (quitting) return;
    dialog.showErrorBox(
      "Pop Rocks couldn't start",
      `${e.message.trim()} Quit and open it again. If it keeps happening, download the newest version from ` +
        `github.com/henrykozloff/pop-rocks/releases. ${LOG}`,
    );
    app.quit();
  }
}

// The page as a PDF, wherever they want it. It says whether it was saved, and opens it once it is
ipcMain.handle("pdf", async (_, name) => {
  const made = await win.webContents.printToPDF({
    preferCSSPageSize: true,
    printBackground: true,
    generateTaggedPDF: true,
    generateDocumentOutline: true,
  });
  for (;;) {
    const { filePath } = await dialog.showSaveDialog(win, {
      defaultPath: path.join(app.getPath("documents"), path.basename(name)),
      filters: [{ name: "PDF", extensions: ["pdf"] }],
    });
    if (!filePath) return false;
    try {
      await fs.writeFile(filePath, made);
      shell.openPath(filePath);
      return true;
    } catch {
      // On Windows a PDF that is open in another program can't be written over
      await dialog.showMessageBox(win, {
        type: "warning",
        message: "The PDF couldn't be saved there",
        detail: "If an older copy is open in another program, close it first, or pick another name or folder.",
      });
    }
  }
});

if (WINDOWS) app.setAppUserModelId("dev.poprocks.app"); // so the taskbar knows the window and its shortcut are one app

// Opening the app twice brings the first window forward
if (app.requestSingleInstanceLock()) {
  app.whenReady().then(open);
  app.on("second-instance", () => {
    if (win?.isMinimized()) win.restore();
    win?.focus();
  });
  app.on("window-all-closed", () => app.quit());
  app.on("before-quit", () => (quitting = true));
  app.on("quit", () => engine?.kill());
} else app.quit();
