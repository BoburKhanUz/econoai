import { uz } from "@/i18n/uz";
import type { AskSource } from "@/lib/askStream";

const t = uz.documents;

/** Document excerpts an answer was written from; [n] in the text points to `#{prefix}{n}`. */
export function DocSources({
  sources,
  cited,
  prefix,
  title = t.sources,
  open = false,
}: {
  sources: AskSource[];
  cited: number[];
  prefix: string;
  title?: string;
  open?: boolean;
}) {
  if (sources.length === 0) return null;
  return (
    <details open={open} className="sources">
      <summary>{title}</summary>
      <ol>
        {sources.map((s) => (
          <li
            key={s.n}
            id={`${prefix}${s.n}`}
            tabIndex={-1}
            className={cited.includes(s.n) ? "cited" : undefined}
            data-testid="source"
          >
            <strong>
              [{s.n}] {s.document_title}
            </strong>
            {s.heading && ` — ${t.section}: ${s.heading}`}
            {s.page_label && `, ${s.page_label}`}
            {s.kind === "table" && ` (${t.table})`}
            {s.deleted ? (
              <p className="muted" data-testid="source-deleted">
                {t.sourceDeleted}
              </p>
            ) : (
              <blockquote className={s.kind === "table" ? "table-excerpt" : undefined}>{s.excerpt}</blockquote>
            )}
          </li>
        ))}
      </ol>
    </details>
  );
}
