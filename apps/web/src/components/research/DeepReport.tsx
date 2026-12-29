import Link from "next/link";
import { useEffect, useState } from "react";
import { flushSync } from "react-dom";

import { CitedText } from "@/components/research/CitedText";
import { DeepStages, formatTime, markers, PartProblems } from "@/components/research/deepParts";
import {
  CopyButton,
  How,
  isBeyondCards,
  ModelNote,
  plainText,
  sourceLines,
  Sources,
  type Source,
} from "@/components/research/parts";
import { IconAlert, IconDocument } from "@/components/ui/icons";
import { useSavedWorks } from "@/components/useSavedWorks";
import { uz } from "@/i18n/uz";
import type { DeepResult, DeepRun } from "@/lib/deepResearch";
import { focusTarget, scrollIntoViewGently } from "@/lib/scroll";

const t = uz.research.deep;
const SRC_PREFIX = "deep-src-";
const SOURCES_ID = "deep-sources-title";
const partId = (key: string) => `deep-part-${key}`;

/** The heading that is being read: the last one above the upper third of the window. */
function useCurrentHeading(ids: string[]): string {
  const key = ids.join(" ");
  const [current, setCurrent] = useState(ids[0]);
  useEffect(() => {
    const all = key.split(" ");
    const update = () => {
      const atEnd = window.innerHeight + window.scrollY >= document.documentElement.scrollHeight - 4;
      const passed = all.filter(
        (id) => (document.getElementById(id)?.getBoundingClientRect().top ?? Infinity) < window.innerHeight / 3,
      );
      setCurrent(atEnd && window.scrollY > 0 ? all[all.length - 1] : (passed.at(-1) ?? all[0]));
    };
    update();
    window.addEventListener("scroll", update, { passive: true });
    window.addEventListener("resize", update);
    return () => {
      window.removeEventListener("scroll", update);
      window.removeEventListener("resize", update);
    };
  }, [key]);
  return current;
}

function goTo(id: string) {
  const el = document.getElementById(id);
  el?.focus({ preventScroll: true });
  scrollIntoViewGently(el);
}

function Outline({ items }: { items: { id: string; text: string }[] }) {
  const current = useCurrentHeading(items.map((x) => x.id));
  return (
    <nav className="rs-outline" aria-label={t.outline} data-testid="deep-outline">
      <ul>
        {items.map((x) => (
          <li key={x.id}>
            <button type="button" aria-current={x.id === current ? "location" : undefined} onClick={() => goTo(x.id)}>
              {x.text}
            </button>
          </li>
        ))}
      </ul>
      {/* the same on a phone, where there is no room for a column */}
      <select value={current} onChange={(e) => goTo(e.target.value)} aria-label={t.outline}>
        {items.map((x) => (
          <option key={x.id} value={x.id}>
            {x.text}
          </option>
        ))}
      </select>
    </nav>
  );
}

/** The program's check of the whole report: every problem is named above the text. */
function Problems({ result }: { result: DeepResult }) {
  const c = result.check;
  if (c.ok) return null;
  return (
    <div className="check-chip check-warn" role="alert">
      <span className="check-icon">
        <IconAlert size={14} />
      </span>
      <div>
        {t.checkFailTitle}
        <ul>
          {c.failed_parts.length > 0 && <li>{t.checkFailedParts(c.failed_parts.map((h) => `«${h}»`).join(", "))}</li>}
          {c.invalid_markers.length > 0 && <li>{t.checkInvalid(c.invalid_markers.join(", "))}</li>}
          {c.unverified_numbers.length > 0 && <li>{t.checkNumbers(c.unverified_numbers.join(", "))}</li>}
        </ul>
      </div>
    </div>
  );
}

/** How the report was made: stages, sub-questions, searches and the sources each part was given. */
function Making({ run, result }: { run: DeepRun; result: DeepResult }) {
  return (
    <>
      <p>
        {t.created(formatTime(run.created_at))}
        {run.updated_at && `. ${t.updated(formatTime(run.updated_at))}`}
      </p>
      <DeepStages run={run} />
      {result.searches.length > 0 ? (
        <div data-testid="deep-subquestions">
          <h3>{t.subQuestions}</h3>
          <ol className="rs-plain-numbers" data-testid="deep-searches">
            {result.searches.map((x, i) => (
              <li key={i}>
                {x.question}
                <span className="rs-making-line">
                  <code lang="en">{x.search_text}</code>
                </span>
                <span className="rs-making-line">
                  {t.searchLine(x.found, x.with_abstract, x.new)}
                  {x.used.length > 0 && `, ${t.searchUsed(markers(x.used))}`}
                </span>
              </li>
            ))}
          </ol>
          <p>{t.searchesNote}</p>
        </div>
      ) : (
        result.sub_questions.length > 0 && (
          <div>
            <h3>{t.subQuestions}</h3>
            <ol className="rs-plain-numbers" data-testid="deep-subquestions">
              {result.sub_questions.map((x, i) => (
                <li key={i}>{x.question}</li>
              ))}
            </ol>
          </div>
        )
      )}
      <h3>{t.partsTitle}</h3>
      <ul>
        {result.parts.map((p) => (
          <li key={p.key}>
            {p.heading}: {p.sources.length > 0 ? markers(p.sources) : "—"}
            {p.revisions > 0 && ` (${t.revised(p.revisions)})`}
          </li>
        ))}
      </ul>
      <div data-testid="deep-llm">
        {result.llm.map((m) => (
          <ModelNote key={`${m.provider}/${m.model}`} model={m} />
        ))}
      </div>
    </>
  );
}

/** A finished deep research run, read like a document: outline, text with [n], sources. */
export function DeepReport({ run, result }: { run: DeepRun; result: DeepResult }) {
  const [allSources, setAllSources] = useState(false);
  const saved = useSavedWorks(true);
  const uncited = new Set(result.check.uncited_sources);
  const cited = result.sources.map((s) => s.n).filter((n) => !uncited.has(n));
  const sources: Source[] = result.sources.map((s) => ({
    n: s.n,
    work: s.work,
    note: s.sub_questions.length > 0 ? t.servedSub(s.sub_questions.map((i) => i + 1).join(", ")) : undefined,
  }));
  const labels = { invalidMarker: t.invalidMarker, unverifiedNumber: t.unverifiedNumber, citeTitle: t.citeTitle };
  const cite = (n: number) => {
    // The source must be on the page before it can get the focus.
    if (!allSources && isBeyondCards(sources, cited, n)) flushSync(() => setAllSources(true));
    focusTarget(`${SRC_PREFIX}${n}`);
  };
  const outline = [
    ...result.parts.map((p) => ({ id: partId(p.key), text: p.heading })),
    ...(sources.length > 0 ? [{ id: SOURCES_ID, text: t.outlineSources(sources.length) }] : []),
  ];
  const text = [result.question, ...result.parts.map((p) => `${p.heading}\n${plainText(p.text)}`), sourceLines(sources)].join(
    "\n\n",
  );

  return (
    <div className="rs-deep-report" data-testid="deep-result">
      <Outline items={outline} />
      <article className="rs-answer">
        <div data-testid="deep-check" data-ok={result.check.ok}>
          <How ok={result.check.ok} summary={result.check.ok ? t.summaryOk(sources.length) : t.summaryProblems(sources.length)}>
            <Making run={run} result={result} />
          </How>
        </div>
        <Problems result={result} />
        {result.warnings.map((w) => (
          <p key={w} className="warning">
            {w}
          </p>
        ))}

        {result.parts.map((part) => (
          <section key={part.key} aria-labelledby={partId(part.key)} data-testid="deep-part">
            <h2 id={partId(part.key)} tabIndex={-1}>
              {part.heading}
            </h2>
            <CitedText
              text={part.text}
              nSources={result.sources.length}
              prefix={SRC_PREFIX}
              unverified={part.check.numbers?.unverified ?? []}
              labels={labels}
              onCite={cite}
            />
            <PartProblems check={part.check} />
          </section>
        ))}

        <Sources
          sources={sources}
          cited={cited}
          prefix={SRC_PREFIX}
          saved={saved}
          all={allSources}
          onAll={setAllSources}
          id={SOURCES_ID}
          testId="deep-sources"
          itemTestId="deep-source"
        />
        <div className="rs-answer-actions">
          <CopyButton text={text} />
          <Link href={`/reports?research=${encodeURIComponent(run.id)}`} className="ghost" data-testid="deep-add-report">
            <IconDocument size={16} />
            {uz.research.addToReport}
          </Link>
        </div>
        <p className="rs-ai-note">{t.aiDisclaimer}</p>
      </article>
    </div>
  );
}
