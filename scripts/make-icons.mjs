// Builds the logo files and the Mac app icon from brand/mascot.png.
import fs from "node:fs";
import sharp from "sharp";
import png2icons from "png2icons";

const rounded = (size, r) => Buffer.from(`<svg xmlns="http://www.w3.org/2000/svg" width="${size}" height="${size}"><rect width="${size}" height="${size}" rx="${r}" fill="#fff"/></svg>`);
async function tile(size, radius) {
  return sharp("brand/mascot.png").resize(size, size).composite([{ input: rounded(size, radius), blend: "dest-in" }]).png().toBuffer();
}

fs.writeFileSync("brand/logo.png", await tile(512, 112));
fs.writeFileSync("public/logo.png", await tile(128, 28));
fs.writeFileSync("app/icon.png", await tile(256, 56));

// Mac icon: the macOS grid puts an 824 px rounded tile inside a 1024 px canvas.
const inner = await tile(824, 185);
const icon = await sharp({ create: { width: 1024, height: 1024, channels: 4, background: { r: 0, g: 0, b: 0, alpha: 0 } } })
  .composite([{ input: inner, left: 100, top: 100 }])
  .png()
  .toBuffer();
fs.writeFileSync("brand/icon.png", icon);
fs.writeFileSync("brand/icon.icns", png2icons.createICNS(icon, png2icons.BICUBIC, 0));
console.log("wrote logo and icon files");
