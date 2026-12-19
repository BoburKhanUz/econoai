import type { Metadata } from "next";

import { uz } from "@/i18n/uz";

import "./globals.css";

export const metadata: Metadata = {
  title: uz.appName,
  description: uz.tagline,
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="uz">
      <body>{children}</body>
    </html>
  );
}
