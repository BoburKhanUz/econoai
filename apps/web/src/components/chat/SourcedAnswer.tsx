"use client";

import { useState } from "react";
import { flushSync } from "react-dom";

import { AnswerWarnings } from "@/components/AnswerWarnings";
import { AiSteps } from "@/components/chat/AiSteps";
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
import { isFolded, sourceProblems, WORKS_SHOWN } from "@/lib/works";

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

function SourceProblems({ data }: { data: SearchToolData }) {
  const problems = sourceProblems(data.sources);
  if (problems.length === 0) return null;
  const s = uz.search;
  return (
    <p className="muted small" data-testid="source-problems">
      {f.sourceProblems}{" "}
      {problems
        .map((p) => `${s.sourceNames[p.source] ?? p.source} (${p.stale ? f.sourceStale : (s.sourceStates[p.status] ?? p.status)})`)
        .join(", ")}
      .
    </p>
  );
}

/** Academic search: the AI's summary of the first works, then all found works. */
export function SearchAnswer({ m, prefix, saved }: { m: UIMessage; prefix: string; saved: SavedWorks }) {
  const [all, setAll] = useState(false);
  const data = m.tool_data?.kind === "search" ? m.tool_data : null;
  const works = data?.works ?? [];
  const check = data?.check ?? null;

  function cite(n: number) {
    // The card must be in the page before it can get the focus.
    if (isFolded(works, n)) flushSync(() => setAll(true));
    focusTarget(`${prefix}${n}`);
  }

  return (
    <div className="tool-answer" data-testid="search-answer">
      <AiSteps steps={answerSteps(m)} />
      <Text m={m} nSources={data?.summarized ?? 0} prefix={prefix} check={check} labels={workLabels} onCite={cite} />
      {check && works.length > 0 && <AnswerWarnings uncited={check.uncited} check={askCheckOf(check)} texts={f} />}
      {data && works.length > 0 && (
        <section aria-label={f.works}>
          <p className="answer-sub">{f.works}</p>
          <p className="muted small" data-testid="summarized-note">
            {data.read === null
              ? f.reading
              : data.summarized > 0
                ? f.summarized(data.summarized, works.length, data.read ?? 0)
                : f.summarizedNone}
          </p>
          <div className="works works-in-chat">
            {(all ? works : works.slice(0, WORKS_SHOWN)).map((w) => (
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
          {works.length > WORKS_SHOWN && (
            <button
              type="button"
              className="link small"
              aria-expanded={all}
              onClick={() => setAll(!all)}
              data-testid="works-more"
            >
              {all ? f.less : f.more(works.length - WORKS_SHOWN)}
            </button>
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
  return <p className="muted small">{notes.join(" ")}</p>;
}

/** An answer from the attached documents: the text, its check and the excerpts it was written from. */
export function DocumentsAnswer({ m, prefix }: { m: UIMessage; prefix: string }) {
  const data = m.tool_data?.kind === "documents" ? m.tool_data : null;
  const sources = data?.sources ?? [];
  const check = data?.check ?? null;
  return (
    <div className="tool-answer" data-testid="documents-answer">
      <AiSteps steps={answerSteps(m)} />
      <Text
        m={m}
        nSources={sources.length}
        prefix={prefix}
        check={check}
        labels={docLabels}
        onCite={(n) => focusTarget(`${prefix}${n}`)}
      />
      {check && sources.length > 0 && <AnswerWarnings uncited={check.uncited} check={askCheckOf(check)} />}
      <DocSources
        sources={sources}
        cited={check?.cited ?? []}
        prefix={prefix}
        title={uz.chat.sourcesCount(sources.length)}
      />
      {data && <DocNotes data={data} />}
    </div>
  );
}
