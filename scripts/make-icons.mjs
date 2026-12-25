// Builds the app icons from brand/logo.svg. Usage: npm run icons
import fs from "node:fs";
import sharp from "sharp";
import png2icons from "png2icons";

const tile = (size) => sharp("brand/logo.svg", { density: (72 * size) / 512 }).resize(size, size).png().toBuffer();

fs.writeFileSync("brand/logo.png", await tile(512));
fs.writeFileSync("web/public/icon.png", await tile(256));

// The app header shows the mark on its own, without the tile.
fs.copyFileSync("brand/mark-on-light.svg", "web/public/logo.svg");

// Mac icon: the macOS grid puts an 824 px rounded tile inside a 1024 px canvas.
const icon = await sharp({ create: { width: 1024, height: 1024, channels: 4, background: { r: 0, g: 0, b: 0, alpha: 0 } } })
  .composite([{ input: await tile(824), left: 100, top: 100 }])
  .png()
  .toBuffer();
fs.writeFileSync("brand/icon.png", icon);
fs.writeFileSync("brand/icon.icns", png2icons.createICNS(icon, png2icons.BICUBIC, 0));
// Windows draws no canvas around an icon, so the tile fills it
fs.writeFileSync("brand/icon.ico", png2icons.createICO(await tile(1024), png2icons.BICUBIC, 0, true, true));
console.log("wrote logo and icon files");
