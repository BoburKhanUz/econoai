"use client";

import { useState } from "react";
import { flushSync } from "react-dom";

import { AnswerWarnings } from "@/components/AnswerWarnings";
import { AiSteps } from "@/components/chat/AiSteps";
import { SourceCards } from "@/components/chat/SourceCards";
import { DocSources } from "@/components/DocSources";
import { CitedText, type CitedTextLabels } from "@/components/research/CitedText";
import { Caret } from "@/components/ui/ai";
import type { SavedWorks } from "@/components/useSavedWorks";
import { WorkCard } from "@/components/WorkCard";
import { uz } from "@/i18n/uz";
import type { AnswerCheck, DocumentsToolData, SearchToolData } from "@/lib/api";
import { answerSteps } from "@/lib/answerSteps";
import { focusTarget } from "@/lib/scroll";
import type { UIMessage } from "@/lib/turnView";
import { sourceProblems } from "@/lib/works";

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
  citeTitle: d.citeTitle,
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
}: {
  m: UIMessage;
  nSources: number;
  prefix: string;
  check: AnswerCheck | null;
  labels: CitedTextLabels;
  onCite: (n: number) => void;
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
  const unread = !m.streaming && data?.summarized === 0;

  return (
    <div className="tool-answer" data-testid="search-answer">
      <AiSteps steps={answerSteps(m)} running={!!m.streaming} />
      <Text m={m} nSources={data?.summarized ?? 0} prefix={prefix} check={check} labels={workLabels} onCite={list.show} />
      {check && works.length > 0 && <AnswerWarnings uncited={check.uncited} check={askCheckOf(check)} texts={f} />}
      {data && works.length > 0 && (
        <section aria-label={f.works} className="answer-sources">
          {(list.open || unread) && data.read !== null && (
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

/** An answer from the attached documents: the text, its check and the excerpts it was written from. */
export function DocumentsAnswer({ m, prefix }: { m: UIMessage; prefix: string }) {
  const list = useSourceList(prefix);
  const data = m.tool_data?.kind === "documents" ? m.tool_data : null;
  const sources = data?.sources ?? [];
  const check = data?.check ?? null;
  const cited = check?.cited ?? [];
  return (
    <div className="tool-answer" data-testid="documents-answer">
      <AiSteps steps={answerSteps(m)} running={!!m.streaming} />
      <Text m={m} nSources={sources.length} prefix={prefix} check={check} labels={docLabels} onCite={list.show} />
      {check && sources.length > 0 && <AnswerWarnings uncited={check.uncited} check={askCheckOf(check)} texts={docWarnings} />}
      {sources.length > 0 && (
        <section aria-label={uz.chat.excerpts} className="answer-sources">
          {list.open ? (
            <>
              <DocSources sources={sources} cited={cited} prefix={prefix} title={uz.chat.sourcesCount(sources.length)} open />
              {list.fold}
            </>
          ) : (
            <SourceCards
              cards={sources.map((s) => ({
                n: s.n,
                // bullets and hyphens left from the page's layout are not worth a card's first letters
                title: s.deleted ? uz.chat.deletedDocument : s.excerpt.replace(/^[^\p{L}\p{N}]+/u, "") || s.document_title,
                sub: s.deleted ? "" : [s.page_label, s.document_title].filter(Boolean).join(" · "),
              }))}
              cited={cited}
              label={uz.chat.excerpts}
              onOpen={list.show}
            />
          )}
        </section>
      )}
      {data && <DocNotes data={data} />}
    </div>
  );
}
