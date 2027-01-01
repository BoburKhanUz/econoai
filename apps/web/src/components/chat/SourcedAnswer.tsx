"use client";

import { useState } from "react";
import { flushSync } from "react-dom";

import { AnswerWarnings } from "@/components/AnswerWarnings";
import { AiSteps } from "@/components/chat/AiSteps";
import { SourceCards } from "@/components/chat/SourceCards";
import { DocSources } from "@/components/DocSources";
import { PassagePanel } from "@/components/PassagePanel";
import { CitedText, type CitedTextLabels, type OpenMarker } from "@/components/research/CitedText";
import { Caret } from "@/components/ui/ai";
import type { SavedWorks } from "@/components/useSavedWorks";
import { WorkCard } from "@/components/WorkCard";
import { uz } from "@/i18n/uz";
import type { AnswerCheck, DocumentsToolData, SearchToolData } from "@/lib/api";
import { answerSteps } from "@/lib/answerSteps";
import type { AskSource } from "@/lib/askStream";
import { setPassage, usePassage } from "@/lib/openPassage";
import { claimAt, claimOf } from "@/lib/quote";
import { focusTarget } from "@/lib/scroll";
import type { UIMessage } from "@/lib/turnView";
import { sourceProblems } from "@/lib/works";
import { authorsOf } from "@/lib/sourceName";

const f = uz.chat.found;
const d = uz.documents;
const workLabels: CitedTextLabels = {
  invalidMarker: f.invalidMarker,
  unverifiedNumber: f.unverifiedNumber,
  citeTitle: f.citeTitle,
};
const docLabels: CitedTextLabels = {
  invalidMarker: d.invalidMarker,
  unverifiedNumber: d.unverifiedNumber,
  citeTitle: d.passage.openTitle,
};
/** A passed check is part of the line of steps. */
const docWarnings = { ...d, checkOk: undefined };

const askCheckOf = (c: AnswerCheck) => ({ invalidMarkers: c.invalid_markers, unverified: c.numbers.unverified });

/** The answer text with its [n] links. */
function Text({
  m,
  nSources,
  prefix,
  check,
  labels,
  onCite,
  current,
}: {
  m: UIMessage;
  nSources: number;
  prefix: string;
  check: AnswerCheck | null;
  labels: CitedTextLabels;
  onCite: (n: number, upTo: string) => void;
  current?: OpenMarker | null;
}) {
  if (!m.content) return null;
  return (
    <div className="msg-body">
      <CitedText
        text={m.content}
        nSources={nSources}
        prefix={prefix}
        unverified={check?.numbers.unverified ?? []}
        labels={labels}
        onCite={onCite}
        current={current}
      />
      {m.streaming && <Caret />}
    </div>
  );
}

/** Cards that open into the full list; a [n] link in the text leads to its source there. */
function useSourceList(prefix: string) {
  const [open, setOpen] = useState(false);
  return {
    open,
    show(n: number) {
      // The list must be in the page before one of its sources can get the focus.
      if (!open) flushSync(() => setOpen(true));
      focusTarget(`${prefix}${n}`);
    },
    fold: (
      <button
        type="button"
        className="ghost sources-fold"
        onClick={(e) => {
          const section = e.currentTarget.closest("section");
          flushSync(() => setOpen(false));
          section?.querySelector<HTMLElement>(".source-card")?.focus();
        }}
        data-testid="sources-fold"
      >
        {f.less}
      </button>
    ),
  };
}

function SourceProblems({ data }: { data: SearchToolData }) {
  const problems = sourceProblems(data.sources);
  if (problems.length === 0) return null;
  const s = uz.search;
  return (
    <p className="answer-note" data-testid="source-problems">
      {f.sourceProblems}{" "}
      {problems
        .map((p) => `${s.sourceNames[p.source] ?? p.source} (${p.stale ? f.sourceStale : (s.sourceStates[p.status] ?? p.status)})`)
        .join(", ")}
      .
    </p>
  );
}

/** Academic search: the AI's summary of the first works, then the works as cards; the full list has every detail. */
export function SearchAnswer({ m, prefix, saved }: { m: UIMessage; prefix: string; saved: SavedWorks }) {
  const list = useSourceList(prefix);
  const data = m.tool_data?.kind === "search" ? m.tool_data : null;
  const works = data?.works ?? [];
  const check = data?.check ?? null;
  // «The AI read none of these» is a warning, so it does not wait in the list; how many it read does.
  const unread = !m.streaming && data?.summarized === 0 && !data.author;

  return (
    <div className="tool-answer" data-testid="search-answer">
      <AiSteps steps={answerSteps(m)} running={!!m.streaming} />
      <Text m={m} nSources={data?.summarized ?? 0} prefix={prefix} check={check} labels={workLabels} onCite={list.show} />
      {check && works.length > 0 && (
        <AnswerWarnings uncited={check.uncited} check={askCheckOf(check)} weak={check.support?.weak.map((w) => w.claim)} texts={f} />
      )}
      {data && works.length > 0 && (
        <section aria-label={f.works} className="answer-sources">
          {(list.open || unread) && data.read !== null && !data.author && (
            <p className="answer-note" data-testid="summarized-note">
              {data.summarized > 0 ? f.summarized(data.summarized, works.length, data.read ?? 0) : f.summarizedNone}
            </p>
          )}
          {list.open ? (
            <>
              <div className="works works-in-chat">
                {works.map((w) => (
                  <WorkCard
                    key={w.n}
                    id={`${prefix}${w.n}`}
                    n={w.n}
                    work={w.work}
                    sources={w.sources}
                    fulltext={w.fulltext}
                    {...saved.cardProps(w.work)}
                  />
                ))}
              </div>
              {list.fold}
            </>
          ) : (
            <SourceCards
              cards={works.map((w) => ({
                n: w.n,
                title: w.work.title,
                sub: [w.work.year, w.work.venue].filter(Boolean).join(" · "),
              }))}
              cited={check?.cited ?? []}
              label={f.works}
              onOpen={list.show}
            />
          )}
        </section>
      )}
      {data && <SourceProblems data={data} />}
    </div>
  );
}

function DocNotes({ data }: { data: DocumentsToolData }) {
  const notes = [...(data.retrieval === "fulltext" && data.notes.length === 0 ? [d.fulltextOnly] : []), ...data.notes];
  if (notes.length === 0) return null;
  return <p className="answer-note">{notes.join(" ")}</p>;
}

/** The page as the reader knows it; the document's name too when the answer rests on several of them. */
function placeOf(s: AskSource, several: boolean): string {
  const page = s.page_label || String(s.n);
  if (!several && !s.article) return page;
  // in a collection of papers the reader needs to know whose words they are, not the name of the file
  const whose = s.article?.authors[0] ?? s.document_title;
  const name = whose.length > 22 ? `${whose.slice(0, 20).trimEnd()}…` : whose;
  return `${name}, ${page}`;
}

/** An answer from the user's documents: the text with the pages it rests on, its check and the passages themselves.
 * `route`: whether to say who chose to look in the documents (on their own page nobody had to). */
export function DocumentsAnswer({ m, prefix, route = true }: { m: UIMessage; prefix: string; route?: boolean }) {
  const list = useSourceList(prefix);
  const open = usePassage(prefix);
  const data = m.tool_data?.kind === "documents" ? m.tool_data : null;
  const sources = data?.sources ?? [];
  const check = data?.check ?? null;
  const cited = check?.cited ?? [];
  const several = new Set(sources.map((s) => s.document_id)).size > 1;
  const labels: CitedTextLabels = { ...docLabels, citeText: (n) => (sources[n - 1] ? placeOf(sources[n - 1], several) : String(n)) };
  const showMarker = (n: number, upTo: string) => setPassage({ owner: prefix, n, claim: claimAt(upTo), upTo });
  const showCard = (n: number) =>
    setPassage({ owner: prefix, n, claim: cited.includes(n) ? claimOf(m.content, n) : null, upTo: null });
  return (
    <div className="tool-answer" data-testid="documents-answer">
      <AiSteps steps={answerSteps(m).filter((s) => route || s.id !== "route")} running={!!m.streaming} />
      <Text
        m={m}
        nSources={sources.length}
        prefix={prefix}
        check={check}
        labels={labels}
        onCite={showMarker}
        current={open?.upTo ? { n: open.n, upTo: open.upTo } : null}
      />
      {check && sources.length > 0 && <AnswerWarnings uncited={check.uncited} check={askCheckOf(check)} texts={docWarnings} />}
      {sources.length > 0 && (
        <section aria-label={uz.chat.excerpts} className="answer-sources">
          {check?.not_found && (
            <p className="answer-note" data-testid="nearest-note">
              {d.nearest}
            </p>
          )}
          {list.open ? (
            <>
              <DocSources
                sources={sources}
                cited={cited}
                prefix={prefix}
                title={uz.chat.sourcesCount(sources.length)}
                open
                onOpen={showCard}
              />
              {list.fold}
            </>
          ) : (
            <SourceCards
              cards={sources.map((s) => ({
                n: s.n,
                place: s.deleted ? undefined : s.page_label,
                // bullets and hyphens left from the page's layout are not worth a card's first letters
                title: s.deleted
                  ? uz.chat.deletedDocument
                  : s.article?.title || s.heading || s.excerpt.replace(/^[^\p{L}\p{N}]+/u, "") || s.document_title,
                sub: s.deleted ? "" : s.article ? `${authorsOf(s.article)} // ${s.document_title}` : s.document_title,
              }))}
              cited={cited}
              label={uz.chat.excerpts}
              onOpen={showCard}
              onMore={list.show}
            />
          )}
        </section>
      )}
      <PassagePanel owner={prefix} sources={sources} />
      {data && <DocNotes data={data} />}
    </div>
  );
}
