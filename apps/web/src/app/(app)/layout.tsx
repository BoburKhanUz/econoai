import type { ReactNode } from "react";

import { AppShell } from "@/components/AppShell";

/** Every page behind the login: one sidebar that stays in place while the pages change. */
export default function AppLayout({ children }: { children: ReactNode }) {
  return <AppShell>{children}</AppShell>;
}
