// Pop Rocks desktop shell. Serves the static Next.js export from a local
// server on 127.0.0.1 and shows it in its own window. No network needed.
const { app, BrowserWindow, shell } = require("electron");
const http = require("node:http");
const https = require("node:https");
const fs = require("node:fs");
const path = require("node:path");

const TYPES = {
  ".html": "text/html; charset=utf-8",
  ".js": "text/javascript; charset=utf-8",
  ".mjs": "text/javascript; charset=utf-8",
  ".css": "text/css; charset=utf-8",
  ".json": "application/json",
  ".txt": "text/plain; charset=utf-8",
  ".woff2": "font/woff2",
  ".woff": "font/woff",
  ".svg": "image/svg+xml",
  ".png": "image/png",
  ".ico": "image/x-icon",
};

// Address search: pass /geocode?address=... to the free US Census Bureau geocoder.
// POPROCKS_GEOCODER can point somewhere else for testing.
const GEOCODER = process.env.POPROCKS_GEOCODER || "https://geocoding.geo.census.gov/geocoder/locations/onelineaddress";
function proxyGeocode(req, res) {
  const query = (req.url || "").split("?")[1] || "";
  const target = new URL(`${GEOCODER}?${query}`);
  const get = target.protocol === "https:" ? https.get : http.get;
  const up = get(target, { timeout: 15000 }, (upRes) => {
    res.writeHead(upRes.statusCode || 502, { "content-type": upRes.headers["content-type"] || "application/json" });
    upRes.pipe(res);
  });
  const fail = () => {
    if (!res.headersSent) res.writeHead(502, { "content-type": "text/plain" });
    res.end("Address lookup failed");
  };
  up.on("timeout", () => up.destroy(new Error("timeout")));
  up.on("error", fail);
}

// Saved sites live in the browser's storage, which belongs to one address and port. Using the same
// port every time is what keeps them between launches. If something else has it, any free one will do.
const PORT = 47615;

function startServer(root) {
  return new Promise((resolve) => {
    const server = http.createServer((req, res) => {
      if ((req.url || "").startsWith("/geocode?")) return proxyGeocode(req, res);
      const url = decodeURIComponent((req.url || "/").split("?")[0]);
      let file = path.normalize(path.join(root, url));
      if (!file.startsWith(root)) {
        res.writeHead(403).end();
        return;
      }
      if (fs.existsSync(file) && fs.statSync(file).isDirectory()) file = path.join(file, "index.html");
      fs.readFile(file, (err, buf) => {
        if (err) {
          res.writeHead(404).end("Not found");
          return;
        }
        res.writeHead(200, { "Content-Type": TYPES[path.extname(file)] || "application/octet-stream" });
        res.end(buf);
      });
    });
    server.on("listening", () => resolve(server.address().port));
    server.once("error", () => server.listen(0, "127.0.0.1"));
    server.listen(PORT, "127.0.0.1");
  });
}

let win = null;

async function createWindow() {
  const root = path.join(__dirname, "..", "out");
  const port = await startServer(root);
  win = new BrowserWindow({
    width: 1480,
    height: 920,
    minWidth: 1100,
    minHeight: 680,
    title: "Pop Rocks",
    backgroundColor: "#050912",
    titleBarStyle: process.platform === "darwin" ? "hiddenInset" : "default",
    // The window buttons sit inside the top corner of the floating side panel
    trafficLightPosition: { x: 28, y: 28 },
    webPreferences: { contextIsolation: true, sandbox: true },
  });
  // Open outside links (data sources) in the normal browser
  win.webContents.setWindowOpenHandler(({ url }) => {
    if (/^https?:\/\//.test(url)) shell.openExternal(url);
    return { action: "deny" };
  });
  const isMac = process.platform === "darwin";
  await win.loadURL(`http://127.0.0.1:${port}/${isMac ? "?mac=1" : ""}`);
}

// Opening the app twice brings the first window forward, so both never write to the same list
if (app.requestSingleInstanceLock()) {
  app.whenReady().then(createWindow);
  app.on("second-instance", () => {
    if (win?.isMinimized()) win.restore();
    win?.focus();
  });
  app.on("window-all-closed", () => app.quit());
} else app.quit();
