import Link from "next/link";

import { uz } from "@/i18n/uz";
import { TOOL_GROUPS } from "@/lib/tools";

/** Every tool with one line on what it does, in the two groups of the project. */
export function ToolGroups() {
  return (
    <div className="tool-groups">
      {TOOL_GROUPS.map((g) => (
        <section key={g.id} aria-labelledby={`tools-${g.id}`} data-testid={`module-${g.id}`}>
          <h2 id={`tools-${g.id}`}>{g.title}</h2>
          <ul aria-label={uz.home.toolsLabel(g.title)}>
            {g.tools.map((t) => (
              <li key={t.href}>
                <Link href={t.href} className="tool-item">
                  {t.icon}
                  <span>
                    <strong>{t.name}</strong>
                    <span className="tool-item-desc">{t.desc}</span>
                  </span>
                </Link>
              </li>
            ))}
          </ul>
        </section>
      ))}
    </div>
  );
}
