import type { Metadata } from "next";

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
