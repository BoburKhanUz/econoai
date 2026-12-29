import type { Metadata, Viewport } from "next";

import { uz } from "@/i18n/uz";

import "./globals.css";
import "./styles/shell.css";
import "./styles/tool-page.css";
import "./styles/chat.css";
import "./styles/analysis.css";
import "./styles/sources.css";
import "./styles/research.css";
import "./styles/library.css";
import "./styles/account.css";
import "./styles/touch.css";

export const metadata: Metadata = {
  title: uz.appName,
  description: uz.tagline,
};

/** `resizes-content`: the keyboard of an Android phone makes the page shorter, so the text field stays above it. */
export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  interactiveWidget: "resizes-content",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="uz">
      <body>{children}</body>
    </html>
  );
}
