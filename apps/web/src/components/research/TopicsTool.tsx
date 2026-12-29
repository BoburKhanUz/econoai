"use client";

import { useEffect, useRef, useState } from "react";
import { flushSync } from "react-dom";

import { CheckSummary } from "@/components/CheckSummary";
import { CitedText } from "@/components/research/CitedText";
import {
  CopyButton,
  Examples,
  How,
  isBeyondCards,
  ModelNote,
  PanelToggle,
  Picker,
  plainText,
  sourceLines,
  Sources,
  Steps,
  type ModelInfo,
  type Step,
  type StepState,
} from "@/components/research/parts";
import { RewriteNote } from "@/components/research/RewriteNote";
import { TrendChart } from "@/components/research/TrendChart";
import { Caret, StreamingDots } from "@/components/ui/ai";
import { IconArrowRight, IconCalendar, IconSliders } from "@/components/ui/icons";
import { PromptBox } from "@/components/ui/PromptBox";
import { RetryError } from "@/components/ui/RetryError";
import { ToolPage } from "@/components/ui/ToolPage";
import { useSavedWorks } from "@/components/useSavedWorks";
import { uz } from "@/i18n/uz";
import type { ReviewCheck, TopicTrend, Work } from "@/lib/api";
import { streamTopics, type RewriteInfo, type TopicsBody, type TopicStage, type TopicsEvent } from "@/lib/researchStream";
import { focusTarget } from "@/lib/scroll";
import { failureFromError, failureFromEvent, type StreamFailure } from "@/lib/streamFailure";
import { topicTitles } from "@/lib/topicTitles";

const t = uz.research.topics;
const STAGES: TopicStage[] = ["query", "trend", "works", "write"];
const SRC_PREFIX = "topic-src-";
const MIN_LEN = 3;
const FIRST_YEAR = 1950;

interface TopicsState {
  running: boolean;
  seen: TopicStage[];
  query: Extract<TopicsEvent, { type: "query" }> | null;
  trend: TopicTrend | null;
  sources: { n: number; work: Work }[];
  text: string;
  model: ModelInfo | null;
  check: ReviewCheck | null;
  latencyMs: number | null;
  error: StreamFailure | null;
  finished: boolean;
  rewriting: boolean;
  rewrite: RewriteInfo | null;
}

const EMPTY: TopicsState = {
  running: false,
  seen: [],
  query: null,
  trend: null,
  sources: [],
  text: "",
  model: null,
  check: null,
  latencyMs: null,
  error: null,
  finished: false,
  rewriting: false,
  rewrite: null,
};

function reduce(s: TopicsState, e: TopicsEvent): TopicsState {
  switch (e.type) {
    case "stage":
      return { ...s, seen: s.seen.includes(e.stage) ? s.seen : [...s.seen, e.stage] };
    case "query":
      return { ...s, query: e };
    case "meta":
      return { ...s, trend: e.trend, sources: e.sources };
    case "start":
      return { ...s, model: { provider: e.provider, model: e.model, locality: e.locality } };
    case "delta":
      return { ...s, text: s.text + e.text };
    case "rewrite":
      return { ...s, text: "", rewriting: true };
    case "done":
      return {
        ...s,
        text: e.text,
        check: e.check,
        latencyMs: e.latency_ms,
        finished: true,
        running: false,
        rewriting: false,
        rewrite: e,
      };
    case "error":
      return { ...s, error: failureFromEvent(e.message, !!s.text), running: false };
    default:
      return s;
  }
}

function stageState(s: TopicsState, stage: TopicStage): StepState {
  const i = STAGES.indexOf(stage);
  const seenIdx = s.seen.map((x) => STAGES.indexOf(x));
  const latest = seenIdx.length ? Math.max(...seenIdx) : -1;
  if (s.seen.includes(stage)) {
    if (i < latest || s.finished) return "done";
    if (s.error) return "failed";
    return s.running ? "active" : "done";
  }
  if (i < latest) return "skipped";
  return s.running ? "pending" : "not_run";
}

const stepsOf = (s: TopicsState): Step[] =>
  STAGES.map((id) => {
    const state = stageState(s, id);
    return { id, state, text: (state === "done" ? t.stagesDone : t.stages)[id] };
  });

/** The search texts the program built: also usable by hand, e.g. on the Scopus site. */
function Query({ query }: { query: NonNullable<TopicsState["query"]> }) {
  const row = (label: string, text: string, testId: string) => (
    <div className="rs-query-row">
      <span className="muted small">{label}</span>
      <code data-testid={testId} lang="en">
        {text}
      </code>
      <CopyButton text={text} />
    </div>
  );
  return (
    <details className="rs-more" data-testid="topic-query">
      <summary>{t.queryTitle}</summary>
      {row(t.searchText, query.search_text, "topic-search-text")}
      {query.scopus_query && row(t.scopusQuery, query.scopus_query, "topic-scopus-query")}
      <p className="muted small">
        {query.scopus_query && `${t.scopusNote} `}
        {t.periodFrom(query.year_from)} {query.llm ? t.queryByLlm(query.llm.provider, query.llm.model) : t.queryByUser}
      </p>
    </details>
  );
}

const utc = (iso: string) => {
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? iso : `${d.toISOString().slice(0, 16).replace("T", " ")} UTC`;
};

function Trend({ trend }: { trend: TopicTrend }) {
  const ys = trend.years;
  const g = trend.growth;
  const p = trend.provenance;
  return (
    <section aria-labelledby="trend-title" className="rs-trend-block" data-testid="trend-card">
      <h2 className="block-title" id="trend-title">
        {t.trendTitle}{" "}
        {ys.length > 0 && <span className="muted">{t.trendTotal(trend.total, ys[0].year, ys[ys.length - 1].year)}</span>}
      </h2>
      <TrendChart years={ys} />
      <p className="small" data-testid="growth">
        {t.growthLabel}:{" "}
        {g ? (
          <>
            {t.growth(
              g.from_year,
              g.to_year,
              g.from_count,
              g.to_count,
              `${g.change_pct > 0 ? "+" : ""}${g.change_pct.toFixed(1)}`,
            )}{" "}
            <span className="muted">({t.growthNote})</span>
          </>
        ) : (
          <span className="muted">{t.noGrowth}</span>
        )}
      </p>
      <p className="muted small" data-testid="trend-provenance">
        {t.provenance}: {uz.search.sourceNames[p.source] ?? p.source} · {t.retrieved} {utc(p.retrieved_at)}
        {p.cached ? ` · ${t.cached}` : ""}
        {p.request_url && (
          <>
            {" · "}
            <a href={p.request_url} target="_blank" rel="noreferrer noopener">
              {t.requestUrl}
            </a>
          </>
        )}
      </p>
    </section>
  );
}

/** The proposal cut at its numbered «## 1. …» headings; the text before the first one is a part of its own. */
const topicParts = (text: string) => text.split(/^(?=\s{0,3}#{2,4}\s*\d{1,2}\s*[.)])/m).filter((x) => x.trim());

export function TopicsTool({ active, onUseTopic }: { active: boolean; onUseTopic: (title: string) => void }) {
  const [area, setArea] = useState("");
  const areaRef = useRef<HTMLTextAreaElement | null>(null);
  /** Area of the last run: shown above the result, and handed over when the text has no «## n.» topic headings. */
  const [ranArea, setRanArea] = useState("");
  const [year, setYear] = useState("");
  const [keywords, setKeywords] = useState("");
  const [showKeywords, setShowKeywords] = useState(false);
  const [s, setS] = useState<TopicsState>(EMPTY);
  const [allSources, setAllSources] = useState(false);
  const saved = useSavedWorks(s.sources.length > 0);
  const abort = useRef<AbortController | null>(null);
  /** Request of the last run, resent unchanged by «Qayta urinish». */
  const lastBody = useRef<TopicsBody | null>(null);

  useEffect(() => () => abort.current?.abort(), []);

  async function run(retry = false) {
    const body: TopicsBody | null = retry
      ? lastBody.current
      : {
          area: area.trim(),
          ...(year ? { year_from: Number(year) } : {}),
          ...(keywords.trim() ? { search_text: keywords.trim() } : {}),
        };
    if (!body) return;
    lastBody.current = body;
    setRanArea(body.area);
    if (!retry) setArea("");
    setShowKeywords(false);
    setAllSources(false);
    abort.current?.abort();
    const ctrl = new AbortController();
    abort.current = ctrl;
    // A run that was replaced or cleared must not write into the state of the next one.
    const update = (fn: (x: TopicsState) => TopicsState) => {
      if (abort.current === ctrl) setS(fn);
    };
    setS({ ...EMPTY, running: true });
    try {
      await streamTopics(body, (e) => update((x) => reduce(x, e)), ctrl.signal);
    } catch (e) {
      const aborted = ctrl.signal.aborted;
      // Stopped: the text comes back to be changed and sent again.
      if (aborted && abort.current === ctrl) setArea((cur) => cur || body.area);
      update((x) => ({
        ...x,
        error: failureFromError(e, {
          aborted,
          partial: !!x.text,
          stopped: uz.research.stopped,
          fallback: uz.research.loadError,
        }),
      }));
    } finally {
      update((x) => ({ ...x, running: false, rewriting: false }));
    }
  }

  function restart() {
    const ctrl = abort.current;
    abort.current = null;
    ctrl?.abort();
    setS(EMPTY);
    requestAnimationFrame(() => areaRef.current?.focus());
  }

  if (!active) return null;

  const cited = s.check ? s.check.cited : null;
  const cite = (n: number) => {
    // The source must be on the page before it can get the focus.
    if (!allSources && isBeyondCards(s.sources, cited, n)) flushSync(() => setAllSources(true));
    focusTarget(`${SRC_PREFIX}${n}`);
  };
  const started = s !== EMPTY;
  const parts = topicParts(s.text);
  // Offered for the final (checked) text only.
  const titles = parts.map((part) => (s.finished ? topicTitles(part)[0] : undefined));
  const topicLink = (title: string) => (
    <div className="rs-topic-next" data-testid="topic-next">
      <button
        type="button"
        className="link rs-go"
        onClick={() => onUseTopic(title)}
        aria-label={t.toMethodologyLabel(title)}
        data-testid="topic-to-methodology"
      >
        {t.toMethodology}
        <IconArrowRight size={15} />
      </button>
    </div>
  );
  const tooShort = area.trim().length < MIN_LEN;
  const now = new Date().getFullYear();
  // Keywords change the search: once written they stay in sight.
  const keywordsShown = showKeywords || keywords.trim() !== "";

  const composer = (
    <>
      <PromptBox
        value={area}
        onChange={setArea}
        onSubmit={() => void run()}
        placeholder={t.areaPlaceholder}
        label={t.area}
        busy={s.running}
        onStop={() => abort.current?.abort()}
        blocked={tooShort}
        maxLength={500}
        sendLabel={t.submit}
        fieldRef={areaRef}
        testId="topic-area"
        sendTestId="topic-run"
        above={
          keywordsShown && (
            <label className="rs-ask-panel" id="topic-keywords-panel">
              <span>{t.keywordsField}</span>
              <input
                value={keywords}
                onChange={(e) => setKeywords(e.target.value)}
                maxLength={200}
                lang="en"
                aria-describedby="topic-kw-hint"
                data-testid="topic-keywords"
              />
              <span id="topic-kw-hint" className="muted small">
                {t.keywordsHint}
              </span>
            </label>
          )
        }
        tools={
          <>
            <Picker icon={<IconCalendar size={16} />}>
              <select value={year} onChange={(e) => setYear(e.target.value)} aria-label={t.year} data-testid="topic-year">
                <option value="">{t.lastTen}</option>
                {Array.from({ length: now - FIRST_YEAR + 1 }, (_, i) => now - i).map((y) => (
                  <option key={y} value={y}>
                    {t.since(y)}
                  </option>
                ))}
              </select>
            </Picker>
            <PanelToggle
              icon={<IconSliders size={16} />}
              open={keywordsShown}
              controls="topic-keywords-panel"
              onToggle={() => setShowKeywords((v) => !v)}
              testId="topic-keywords-toggle"
            >
              {t.keywords}
            </PanelToggle>
          </>
        }
      />
      {area.trim() !== "" && tooShort && <p className="rs-ask-note">{t.areaNeed}</p>}
    </>
  );

  const result = (
    <>
      {!s.finished && <Steps steps={stepsOf(s)} label={t.stagesLabel} testId="stages" />}
      {(s.text || s.rewriting || s.check) && (
        <section className="rs-answer" aria-label={t.resultTitle} aria-busy={s.running} data-testid="topic-proposal">
          {s.finished && s.check && (
            <How ok={s.check.ok} summary={t.summary(s.sources.length, s.check.ok)}>
              {s.seen.length > 0 && <Steps steps={stepsOf(s)} label={t.stagesLabel} testId="stages" />}
              {s.check.ok && <p>{t.checkOk}</p>}
              {s.model && <ModelNote model={s.model} latencyMs={s.latencyMs} />}
            </How>
          )}
          {parts.map((part, i) => {
            const title = titles[i];
            return (
              <div className="rs-topic" key={i}>
                <CitedText
                  text={part}
                  nSources={s.sources.length}
                  prefix={SRC_PREFIX}
                  unverified={s.check?.numbers.unverified ?? []}
                  labels={t}
                  onCite={cite}
                />
                {s.running && i === parts.length - 1 && <Caret />}
                {title && topicLink(title)}
              </div>
            );
          })}
          {s.finished && s.text && ranArea && !titles.some(Boolean) && topicLink(ranArea)}
          {s.rewriting && <StreamingDots label={uz.research.rewriting} />}
          {s.error?.partial && !s.running && (
            <p className="warning" role="status" data-testid="partial-mark">
              {uz.stream.partialMark}
            </p>
          )}
          <RewriteNote info={s.rewrite} />
          {/* unused sources are marked in the list below */}
          {s.check && !s.check.ok && <CheckSummary check={{ ...s.check, uncited_sources: [] }} texts={t} />}
        </section>
      )}
      {s.error && <RetryError failure={s.error} onRetry={() => void run(true)} disabled={s.running} testId="topic-error" />}

      <Sources
        sources={s.sources}
        cited={cited}
        prefix={SRC_PREFIX}
        saved={saved}
        all={allSources}
        onAll={setAllSources}
        id="topic-sources-title"
        testId="topic-sources"
        itemTestId="topic-source"
      />
      {s.finished && s.text && (
        <div className="rs-answer-actions">
          <CopyButton text={[plainText(s.text), sourceLines(s.sources)].filter(Boolean).join("\n\n")} />
        </div>
      )}
      {s.trend && <Trend trend={s.trend} />}
      {s.query && <Query query={s.query} />}
      {s.text && <p className="rs-ai-note">{t.aiDisclaimer}</p>}
    </>
  );

  return (
    <ToolPage
      title={uz.research.heads.topics}
      started={started}
      asked={ranArea}
      composer={composer}
      result={result}
      onRestart={restart}
    >
      <Examples
        items={t.examples}
        onPick={(text) => {
          setArea(text);
          areaRef.current?.focus();
        }}
        testId="topic-examples"
      />
    </ToolPage>
  );
}
