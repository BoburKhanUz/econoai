import Link from "next/link";
import type { ReactNode } from "react";

import { IconChevronLeft } from "@/components/ui/icons";
import { uz } from "@/i18n/uz";

/**
 * A tool opened from «Vositalar»: the way back, a title that asks for the input, then the tool itself.
 * `started`: there is a result on the page, so the title gives up its height to it. `wide`: tables and charts.
 */
export function ToolPage({
  title,
  intro,
  actions,
  started = false,
  wide = false,
  children,
}: {
  title: string;
  intro?: ReactNode;
  /** right end of the top line, e.g. «Word hisobot» */
  actions?: ReactNode;
  started?: boolean;
  wide?: boolean;
  children: ReactNode;
}) {
  return (
    <main id="main" className="tool-page" data-started={started} data-wide={wide}>
      <div className="page-top">
        <Link href="/tools" className="page-back">
          <IconChevronLeft size={16} />
          {uz.shell.tools}
        </Link>
        {actions && <div className="page-actions">{actions}</div>}
      </div>
      <header className="tool-head">
        <h1>{title}</h1>
        {intro && <p>{intro}</p>}
      </header>
      {children}
    </main>
  );
}
