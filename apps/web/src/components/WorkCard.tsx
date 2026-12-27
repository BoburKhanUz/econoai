"use client";

import { useState } from "react";

import { IconCheck } from "@/components/ui/icons";
import type { SaveState } from "@/components/useSavedWorks";
import { uz } from "@/i18n/uz";
import type { SourceName, Work, WorkFullText } from "@/lib/api";

const t = uz.search;

/** A found work with its source, links and «Saqlash». In a chat answer it carries the number its [n] markers use. */
export function WorkCard({
  work,
  n,
  id,
  sources,
  fulltext,
  saveState,
  saveError,
  onSave,
}: {
  work: Work;
  /** number in the answer above */
  n?: number;
  /** target of the [n] links */
  id?: string;
  sources: SourceName[];
  /** passages of the open full text the AI was given */
  fulltext?: WorkFullText;
  saveState: SaveState;
  /** Backend reason of the last failed save (Uzbek). */
  saveError?: string;
  onSave: () => void;
}) {
  const [open, setOpen] = useState(false);
  const [passages, setPassages] = useState(false);
  const authors = work.authors.slice(0, 4).map((a) => a.name).join(", ") + (work.authors.length > 4 ? ` ${t.etAl}` : "");
  const link = work.doi ? `https://doi.org/${work.doi}` : work.url;
  return (
    <article className="work" id={id} tabIndex={id ? -1 : undefined} data-testid="work">
      <h3>
        {n !== undefined && <span className="work-n">[{n}] </span>}
        {link ? (
          <a href={link} target="_blank" rel="noreferrer noopener">
            {work.title}
          </a>
        ) : (
          work.title
        )}
      </h3>
      <p className="muted small">
        {[authors, work.year, work.venue].filter(Boolean).join(" · ")}
      </p>
      <div className="work-meta">
        {sources.map((s, i) => (
          <span key={s} className={`badge ${i === 0 ? "badge-source" : ""}`} title={i === 0 ? undefined : t.alsoIn}>
            {t.sourceNames[s] ?? s}
          </span>
        ))}
        {work.provenance.cached && (
          <span className="badge" title={t.retrievedAt(new Date(work.provenance.retrieved_at).toLocaleString("uz"))}>
            {t.cached}
          </span>
        )}
        {work.doi ? (
          <a className="small" href={`https://doi.org/${work.doi}`} target="_blank" rel="noreferrer noopener" data-testid="doi">
            doi:{work.doi}
          </a>
        ) : (
          <span className="muted small">{t.noDoi}</span>
        )}
        {work.cited_by !== null && <span className="muted small">{t.citedBy(work.cited_by)}</span>}
        {work.open_access_url && (
          <a className="small" href={work.open_access_url} target="_blank" rel="noreferrer noopener">
            {t.openAccess}
          </a>
        )}
        {work.abstract && (
          <button type="button" className="link small" onClick={() => setOpen(!open)} aria-expanded={open}>
            {t.showAbstract}
          </button>
        )}
        {fulltext && (
          <button
            type="button"
            className="link small"
            onClick={() => setPassages(!passages)}
            aria-expanded={passages}
            data-testid="fulltext-toggle"
          >
            {t.fulltext(fulltext.passages.length)}
          </button>
        )}
        {saveState === "saved" ? (
          <span className="badge badge-ok" data-testid="saved">
            <IconCheck size={12} />
            {t.saved}
          </span>
        ) : (
          <button
            type="button"
            className="secondary small-button"
            onClick={onSave}
            disabled={saveState === "saving"}
            data-testid="save-work"
          >
            {saveState === "saving" ? t.saving : saveState === "failed" ? `${t.saveFailed} — ${t.save}` : t.save}
          </button>
        )}
      </div>
      {saveState === "failed" && saveError && (
        <p className="error small" role="alert">
          {saveError}
        </p>
      )}
      {open && work.abstract && <p className="abstract">{work.abstract}</p>}
      {passages && fulltext && (
        <div data-testid="fulltext">
          {fulltext.passages.map((p) => (
            <p key={`${p.page}-${p.text.slice(0, 40)}`} className="abstract">
              <strong>{t.fulltextPage(p.page)}</strong> {p.text}
            </p>
          ))}
          <p className="muted small">
            <a href={fulltext.url} target="_blank" rel="noreferrer noopener">
              {t.fulltextSource}
            </a>{" "}
            {[t.fulltextPages(fulltext.n_pages), fulltext.license, t.retrievedAt(new Date(fulltext.retrieved_at).toLocaleString("uz"))]
              .filter(Boolean)
              .join(" · ")}
          </p>
        </div>
      )}
    </article>
  );
}
