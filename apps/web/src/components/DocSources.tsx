"use client";

import { useState } from "react";

import { uz } from "@/i18n/uz";
import type { AskSource } from "@/lib/askStream";
import { sourceName } from "@/lib/sourceName";

const t = uz.documents;
/** On a phone longer excerpts are cut to a few lines until the reader asks for more (or comes from a [n] link). */
const LONG_EXCERPT = 260;

function Excerpt({ s }: { s: AskSource }) {
  const [all, setAll] = useState(false);
  const table = s.kind === "table";
  const long = !table && s.excerpt.length > LONG_EXCERPT;
  return (
    <>
      <blockquote className={table ? "table-excerpt" : undefined} data-cut={long && !all}>
        {s.excerpt}
      </blockquote>
      {long && (
        <button type="button" className="link small" aria-expanded={all} onClick={() => setAll(!all)}>
          {all ? t.hideExcerpt : t.showExcerpt}
        </button>
      )}
    </>
  );
}

/** Document excerpts an answer was written from; [n] in the text points to `#{prefix}{n}`. */
export function DocSources({
  sources,
  cited,
  prefix,
  title = t.sources,
  open = false,
  onOpen,
}: {
  sources: AskSource[];
  cited: number[];
  prefix: string;
  title?: string;
  open?: boolean;
  /** opens the whole passage beside the page */
  onOpen?: (n: number) => void;
}) {
  if (sources.length === 0) return null;
  return (
    <details open={open} className="sources doc-sources">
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
            <p className="doc-source-head">
              <span className="doc-source-n">
                <span className="sr-only">[</span>
                {s.n}
                <span className="sr-only">]</span>
              </span>{" "}
              <span>
                <strong>{sourceName(s)}</strong>
                {s.heading && ` — ${t.section}: ${s.heading}`}
                {s.page_label && `, ${s.page_label}`}
                {s.kind === "table" && ` (${t.table})`}
              </span>
            </p>
            {s.deleted ? (
              <p className="muted" data-testid="source-deleted">
                {t.sourceDeleted}
              </p>
            ) : (
              <>
                <Excerpt s={s} />
                {onOpen && (
                  <button type="button" className="link small" onClick={() => onOpen(s.n)} data-testid="source-open">
                    {t.passage.open}
                  </button>
                )}
              </>
            )}
          </li>
        ))}
      </ol>
    </details>
  );
}
