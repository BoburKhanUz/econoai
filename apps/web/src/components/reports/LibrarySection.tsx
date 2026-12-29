"use client";

import Link from "next/link";
import { useState } from "react";

import { IconCopy, IconTrash } from "@/components/ui/icons";
import { uz } from "@/i18n/uz";
import { api, ApiError, type CitationStyle, type SavedWork } from "@/lib/api";
import { copySegments } from "@/lib/clipboard";

const t = uz.reports;

/** Saved works as references of the chosen style; the ticked ones go into the review and the report. */
export function LibrarySection({
  items,
  loadError,
  style,
  onStyle,
  selected,
  onSelect,
  onAdded,
  onRemoved,
}: {
  /** null while loading */
  items: SavedWork[] | null;
  loadError: string | null;
  style: CitationStyle;
  onStyle: (style: CitationStyle) => void;
  selected: string[];
  onSelect: (ids: string[]) => void;
  onAdded: (work: SavedWork) => void;
  onRemoved: (id: string) => void;
}) {
  const [doi, setDoi] = useState("");
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  function start() {
    setNote(null);
    setError(null);
  }

  async function addDoi() {
    setBusy(true);
    start();
    try {
      const saved = await api.saveDoi(doi.trim(), style);
      if (saved.created) {
        onAdded(saved);
        setDoi("");
      } else {
        setNote(t.already);
      }
    } catch (e) {
      setError(e instanceof ApiError ? e.message : t.loadError);
    } finally {
      setBusy(false);
    }
  }

  async function remove(id: string) {
    start();
    try {
      await api.deleteSaved(id);
      onRemoved(id);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : t.loadError);
    }
  }

  async function copy(work: SavedWork) {
    start();
    setNote((await copySegments(work.formatted.segments)) ? t.copied : t.copyFailed);
  }

  const shownError = error ?? loadError;
  return (
    <section aria-labelledby="lib-title">
      <h2 id="lib-title" className="sr-only">
        {t.libraryTitle}
      </h2>
      <div className="lib-top">
        <form
          className="doi-form soft-fields"
          onSubmit={(e) => {
            e.preventDefault();
            if (!busy && doi.trim().length >= 4) void addDoi();
          }}
        >
          <input
            value={doi}
            onChange={(e) => setDoi(e.target.value)}
            placeholder={t.addDoi}
            aria-label={t.addDoi}
            maxLength={300}
            data-testid="doi-input"
          />
          {doi.trim() !== "" && (
            <button type="submit" className="ghost" disabled={busy || doi.trim().length < 4} data-testid="doi-add">
              {busy ? t.adding : t.add}
            </button>
          )}
        </form>
        <div className="style-switch" role="group" aria-label={t.style} data-testid="style">
          {(["apa", "gost"] as const).map((s) => (
            <button key={s} type="button" aria-pressed={style === s} title={t.styles[s]} onClick={() => onStyle(s)} data-testid={`style-${s}`}>
              {t.stylesShort[s]}
            </button>
          ))}
        </div>
      </div>
      <p className="lib-note" role="status">
        {note}
      </p>
      {shownError && (
        <p className="error" role="alert">
          {shownError}
        </p>
      )}
      {items === null && !shownError && (
        <p className="muted" role="status">
          {uz.admin.loading}
        </p>
      )}
      {items?.length === 0 && (
        <p className="lib-empty">
          {t.libraryEmpty} <Link href="/search">{t.toSearch}</Link>
        </p>
      )}
      {items && items.length > 0 && (
        <ol className="library" data-testid="library">
          {items.map((it) => {
            const basis = t.basis[it.meta_provenance.basis] ?? it.meta_provenance.basis;
            return (
              <li key={it.id}>
                <label>
                  <input
                    type="checkbox"
                    checked={selected.includes(it.id)}
                    onChange={() => onSelect(selected.includes(it.id) ? selected.filter((x) => x !== it.id) : [...selected, it.id])}
                  />
                  <span>
                    <span className="ref" data-testid="ref">
                      {it.formatted.segments.map(([text, italic], i) => (italic ? <em key={i}>{text}</em> : <span key={i}>{text}</span>))}
                    </span>
                    <span className="lib-meta">
                      <span title={it.meta_provenance.enrichment_error ?? undefined}>
                        {it.meta_provenance.enrichment_error ? t.enrichmentFailed : basis}
                      </span>
                      {!it.has_abstract && <span>{t.noAbstract}</span>}
                    </span>
                  </span>
                </label>
                <div className="lib-actions">
                  <button type="button" className="icon-button" aria-label={t.copy} title={t.copy} onClick={() => void copy(it)}>
                    <IconCopy size={17} />
                  </button>
                  <button type="button" className="icon-button" aria-label={t.remove} title={t.remove} onClick={() => void remove(it.id)}>
                    <IconTrash size={17} />
                  </button>
                </div>
              </li>
            );
          })}
        </ol>
      )}
    </section>
  );
}
