"use client";

import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";

import { IconClose, IconDocument } from "@/components/ui/icons";
import { uz } from "@/i18n/uz";
import { api, ApiError, type Passage } from "@/lib/api";
import type { AskSource } from "@/lib/askStream";
import { setPassage, usePassage } from "@/lib/openPassage";
import { markClaim } from "@/lib/quote";
import { sourceName } from "@/lib/sourceName";

const t = uz.documents.passage;

function Body({ s, claim }: { s: AskSource; claim: string | null }) {
  const [passage, setLoaded] = useState<Passage | null>(null);
  const [error, setError] = useState<string | null>(null);
  const markRef = useRef<HTMLElement | null>(null);
  const { chunk_id: chunk, document_id: doc } = s;

  useEffect(() => {
    if (chunk === undefined || s.deleted) return;
    let ignore = false;
    api
      .passage(doc, chunk)
      .then((p) => !ignore && setLoaded(p))
      .catch((e) => !ignore && setError(e instanceof ApiError ? e.message : uz.chat.loadError));
    return () => {
      ignore = true;
    };
  }, [chunk, doc, s.deleted]);

  useEffect(() => {
    if (passage) markRef.current?.scrollIntoView({ block: "nearest" });
  }, [passage]);

  if (s.deleted) return <p className="passage-note">{uz.documents.sourceDeleted}</p>;
  // An answer stored before passages could be opened, or one read again since: its first lines are all there is.
  const short = chunk === undefined || error !== null;
  if (!short && !passage)
    return (
      <p className="passage-note" role="status">
        {uz.admin.loading}
      </p>
    );
  const text = passage?.content ?? s.excerpt;
  const parts = claim && s.kind !== "table" ? markClaim(text, claim) : [{ text, marked: false }];
  const first = parts.findIndex((p) => p.marked);
  return (
    <>
      {s.heading && (
        <>
          <p className="passage-label">{t.section}</p>
          <p className="passage-heading">{s.heading}</p>
        </>
      )}
      <p className="passage-label">{t.text}</p>
      <div className={s.kind === "table" ? "passage-text table-excerpt" : "passage-text"} data-testid="passage-text">
        {parts.map((p, i) =>
          p.marked ? (
            <mark key={i} ref={i === first ? markRef : undefined}>
              {p.text}
            </mark>
          ) : (
            p.text
          ),
        )}
      </div>
      {error && <p className="passage-note">{error}</p>}
      {short && <p className="passage-note">{t.short}</p>}
    </>
  );
}

/** The place in the document a source of this answer comes from, beside the page (over it on a phone). */
export function PassagePanel({ owner, sources }: { owner: string; sources: AskSource[] }) {
  const open = usePassage(owner);
  const s = open && sources.find((x) => x.n === open.n);
  const titleRef = useRef<HTMLHeadingElement | null>(null);
  const cameFrom = useRef<HTMLElement | null>(null);
  const shown = !!s;

  useEffect(() => {
    if (!shown) return;
    cameFrom.current = document.activeElement as HTMLElement | null;
    titleRef.current?.focus({ preventScroll: true });
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && setPassage(null);
    window.addEventListener("keydown", onKey);
    return () => {
      window.removeEventListener("keydown", onKey);
      cameFrom.current?.focus({ preventScroll: true });
    };
  }, [shown]);

  // Leaving the page (or the conversation) closes it.
  useEffect(() => () => setPassage(null), []);

  if (!s) return null;
  return createPortal(
    <aside className="passage" aria-labelledby="passage-title" data-testid="passage">
      <header className="passage-head">
        <IconDocument size={18} />
        <h2 id="passage-title" ref={titleRef} tabIndex={-1}>
          {[s.deleted ? s.document_title : sourceName(s), s.page_label].filter(Boolean).join(", ")}
        </h2>
        <button type="button" className="icon-button" onClick={() => setPassage(null)} aria-label={t.close} title={t.close} data-testid="passage-close">
          <IconClose size={18} />
        </button>
      </header>
      <Body key={`${s.document_id}-${s.chunk_id ?? s.n}`} s={s} claim={open.claim} />
    </aside>,
    document.getElementById("main") ?? document.body,
  );
}
