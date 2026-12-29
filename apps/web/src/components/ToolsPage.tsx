"use client";

import { PageState, useRequireUser } from "@/components/AppShell";
import { ToolGroups } from "@/components/ToolGroups";
import { uz } from "@/i18n/uz";

export function ToolsPage() {
  const { user, failed } = useRequireUser();
  if (!user) return <PageState failed={failed} />;
  return (
    <main id="main" className="tools-page">
      <h1>{uz.shell.tools}</h1>
      <p className="tools-intro">{uz.shell.toolsIntro}</p>
      <ToolGroups />
    </main>
  );
}
