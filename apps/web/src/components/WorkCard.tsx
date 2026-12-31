"use client";

import Link from "next/link";
import { Fragment, useState } from "react";

import { IconBookmark, IconCheck, IconChevronDown } from "@/components/ui/icons";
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
  const names = work.authors.map((a) => a.name);
  const authors = names.length > 2 ? `${names[0]} ${t.etAl}` : names.join(", ");
  const link = work.doi ? `https://doi.org/${work.doi}` : work.url;
  const retrieved = new Date(work.provenance.retrieved_at).toLocaleString("uz");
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
      <p className="work-by" title={names.length > 2 ? names.join(", ") : undefined}>
        {[authors, work.year, work.venue].filter(Boolean).join(" · ")}
      </p>
      <div className="work-line">
        {work.cited_by !== null && work.cited_by > 0 && <span>{t.citedBy(work.cited_by)}</span>}
        {work.open_access_url && (
          <a href={work.open_access_url} target="_blank" rel="noreferrer noopener">
            {t.openAccess}
          </a>
        )}
        {work.doi && (
          <a
            href={`https://doi.org/${work.doi}`}
            target="_blank"
            rel="noreferrer noopener"
            title={work.doi}
            aria-label={`${t.doi}: ${work.doi}`}
            data-testid="doi"
          >
            {t.doi}
          </a>
        )}
        <span title={[t.retrievedAt(retrieved), work.provenance.cached && t.cached].filter(Boolean).join(", ")}>
          {sources.map((s, i) => (
            <Fragment key={s}>
              {i > 0 && ", "}
              {/* the first one is where this record came from */}
              <span className={i === 0 ? "badge-source" : undefined}>{t.sourceNames[s] ?? s}</span>
            </Fragment>
          ))}
        </span>
        {fulltext?.remembered && (
          <span className="badge-source" title={t.rememberedHint} data-testid="remembered">
            {t.remembered}
          </span>
        )}
        <span className="work-actions">
          {fulltext && (
            <button
              type="button"
              className="ghost"
              onClick={() => setPassages(!passages)}
              aria-expanded={passages}
              data-testid="fulltext-toggle"
            >
              <IconChevronDown size={14} />
              {t.fulltext(fulltext.passages.length)}
            </button>
          )}
          {work.abstract && (
            <button type="button" className="ghost" onClick={() => setOpen(!open)} aria-expanded={open}>
              <IconChevronDown size={14} />
              {t.showAbstract}
            </button>
          )}
          {saveState === "saved" ? (
            <Link href="/reports" className="ghost work-saved" title={t.openLibrary} data-testid="saved">
              <IconCheck size={15} />
              {t.saved}
            </Link>
          ) : (
            <button type="button" className="ghost" onClick={onSave} disabled={saveState === "saving"} data-testid="save-work">
              <IconBookmark size={15} />
              {saveState === "saving" ? t.saving : saveState === "failed" ? `${t.saveFailed} — ${t.save}` : t.save}
            </button>
          )}
        </span>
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
            {[
              t.fulltextPages(fulltext.n_pages),
              fulltext.license,
              t.retrievedAt(new Date(fulltext.retrieved_at).toLocaleString("uz")),
            ]
              .filter(Boolean)
              .join(" · ")}
          </p>
        </div>
      )}
    </article>
  );
}
