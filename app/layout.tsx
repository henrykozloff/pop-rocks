import type { Metadata } from "next";
import "@fontsource-variable/overpass";
import "@fontsource-variable/overpass-mono";
import "./globals.css";

export const metadata: Metadata = {
  title: "Pop Rocks",
  description: "Industrial site selection on top of the US power grid: transmission lines, substations, power plants and a power readiness score.",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en" className="dark h-full antialiased">
      <body className="h-full">{children}</body>
    </html>
  );
}
