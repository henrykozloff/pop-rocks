// Dev helper: render the static export headless and save screenshots.
// Usage: electron --no-sandbox --ozone-platform=headless scripts/shot.cjs <outDir> <pngDir>
const { app, BrowserWindow } = require("electron");
const http = require("node:http");
const fs = require("node:fs");
const path = require("node:path");
const [root, pngDir] = process.argv.slice(-2).map((p) => path.resolve(p));
const TYPES = { ".html": "text/html", ".js": "text/javascript", ".mjs": "text/javascript", ".css": "text/css", ".json": "application/json", ".woff2": "font/woff2", ".svg": "image/svg+xml", ".png": "image/png" };
const log = (...a) => fs.appendFileSync("/tmp/shot.log", a.join(" ") + "\n");
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
app.whenReady().then(async () => {
  log("ready");
  const server = http.createServer((req, res) => {
    if (req.url.startsWith("/ollama/")) {
      const up = http.request({ host: "127.0.0.1", port: 11434, method: req.method, path: req.url.slice(7), headers: { "content-type": "application/json" } }, (u) => {
        res.writeHead(u.statusCode, { "content-type": u.headers["content-type"] || "application/json" });
        u.pipe(res);
      });
      up.on("error", () => res.writeHead(502).end("no ollama"));
      return req.pipe(up);
    }
    if (req.url.startsWith("/geocode?")) {
      http.get("http://127.0.0.1:4666/?" + req.url.split("?")[1], (u) => {
        res.writeHead(u.statusCode, { "content-type": "application/json" });
        u.pipe(res);
      }).on("error", () => res.writeHead(502).end("no geocoder"));
      return;
    }
    let f = path.join(root, decodeURIComponent(req.url.split("?")[0]));
    if (!fs.existsSync(f)) log("404", req.url);
    if (fs.existsSync(f) && fs.statSync(f).isDirectory()) f = path.join(f, "index.html");
    fs.readFile(f, (e, b) => (e ? res.writeHead(404).end() : res.writeHead(200, { "Content-Type": TYPES[path.extname(f)] || "application/octet-stream" }).end(b)));
  });
  await new Promise((r) => server.listen(4555, r));
  log("server");
  const win = new BrowserWindow({ width: 1480, height: 920, show: false, webPreferences: { offscreen: true } });
  win.webContents.on("console-message", (_e, level, msg) => log("[console]", level, msg.slice(0, 300)));
  log("window");
  await win.loadURL("http://127.0.0.1:4555/" + (process.env.SHOT_QUERY || ""));
  await sleep(6000);
  const steps = JSON.parse(process.env.SHOT_STEPS || "[]");
  let i = 0;
  const shot = async (name) => {
    const img = await win.webContents.capturePage();
    fs.writeFileSync(path.join(pngDir, name + ".png"), img.toPNG());
    log("saved", name);
  };
  await shot("00-start");
  for (const s of steps) {
    if (s.js) await win.webContents.executeJavaScript(s.js).catch((e) => log("js error", e.message));
    if (s.click) win.webContents.sendInputEvent({ type: "mouseDown", x: s.click[0], y: s.click[1], button: "left", clickCount: 1 }), win.webContents.sendInputEvent({ type: "mouseUp", x: s.click[0], y: s.click[1], button: "left", clickCount: 1 });
    await sleep(s.wait || 2500);
    await shot(String(++i).padStart(2, "0") + "-" + (s.name || "step"));
  }
  app.quit();
});
