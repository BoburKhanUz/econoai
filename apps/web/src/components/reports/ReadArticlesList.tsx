"use client";

import { useEffect, useState } from "react";

import { uz } from "@/i18n/uz";
import { api, type ReadArticles } from "@/lib/api";

const t = uz.reports;

/** What the AI has read by itself and keeps for later questions (ADR-043). Nothing to show, nothing drawn. */
export function ReadArticlesList() {
  const [read, setRead] = useState<ReadArticles | null>(null);

  useEffect(() => {
    api.readArticles().then(setRead).catch(() => setRead(null));
  }, []);

  if (!read || read.total === 0) return null;
  return (
    <details className="report-more read-articles" data-testid="read-articles">
      <summary>{t.memory(read.total, read.pages)}</summary>
      <p className="report-hint">
        {t.memoryHint} {read.total > read.items.length && t.memoryLast(read.items.length)}
      </p>
      <ul>
        {read.items.map((a) => (
          <li key={a.url + a.title}>
            <a href={a.url} target="_blank" rel="noreferrer noopener">
              {a.title}
            </a>
            <span className="muted small">
              {[a.authors[0], a.year, uz.search.sourceNames[a.source] ?? a.source, t.memoryPages(a.n_pages), a.license]
                .filter(Boolean)
                .join(" · ")}
            </span>
          </li>
        ))}
      </ul>
    </details>
  );
}
