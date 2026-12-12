import type { NextConfig } from "next";

// RELATIVE_ASSETS=1 builds a static copy whose files load by relative path,
// so the export can be opened from any folder (used for the preview link).
const relative = process.env.RELATIVE_ASSETS === "1";

const nextConfig: NextConfig = {
  output: "export",
  images: { unoptimized: true },
  ...(relative ? { assetPrefix: "." } : {}),
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
};

export default nextConfig;
