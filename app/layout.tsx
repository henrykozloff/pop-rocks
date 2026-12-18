import type { Metadata } from "next";
import "@fontsource-variable/inter";
import "./globals.css";

export const metadata: Metadata = {
  title: "Pop Rocks",
  description: "Can the grid power your site? Type a US site and the MW it needs, and get one answer from public grid data.",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en" className="dark h-full antialiased">
      <body className="h-full">{children}</body>
    </html>
  );
}
