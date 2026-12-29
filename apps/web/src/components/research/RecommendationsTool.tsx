"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";

import { CheckSummary } from "@/components/CheckSummary";
import { CitedText } from "@/components/research/CitedText";
import {
  AddTextToReport,
  CopyButton,
  Examples,
  How,
  LocalOnly,
  ModelNote,
  PanelToggle,
  Picker,
  plainText,
  type ModelInfo,
} from "@/components/research/parts";
import { RewriteNote } from "@/components/research/RewriteNote";
import { Caret, CheckChip, StreamingDots } from "@/components/ui/ai";
import { IconChart, IconLibrary } from "@/components/ui/icons";
import { PromptBox } from "@/components/ui/PromptBox";
import { RetryError } from "@/components/ui/RetryError";
import { ToolPage } from "@/components/ui/ToolPage";
import { uz } from "@/i18n/uz";
import { api, ApiError, type AnalysisRun, type ReviewCheck, type SavedWork } from "@/lib/api";
import { newestRun } from "@/lib/newestRun";
import {
  streamRecommendations,
  type RecommendationsBody,
  type RecommendationsEvent,
  type RewriteInfo,
} from "@/lib/researchStream";
import { focusTarget } from "@/lib/scroll";
import { failureFromError, failureFromEvent, type StreamFailure } from "@/lib/streamFailure";

const t = uz.research.recommendations;
const MAX_WORKS = 10;
const SRC_PREFIX = "rec-src-";

type Meta = Extract<RecommendationsEvent, { type: "meta" }>;

interface RecState {
  running: boolean;
  meta: Meta | null;
  model: ModelInfo | null;
  text: string;
  check: (ReviewCheck & { uses_result: boolean }) | null;
  latencyMs: number | null;
  error: StreamFailure | null;
  rewriting: boolean;
  rewrite: RewriteInfo | null;
}

const EMPTY: RecState = {
  running: false,
  meta: null,
  model: null,
  text: "",
  check: null,
  latencyMs: null,
  error: null,
  rewriting: false,
  rewrite: null,
};

function reduce(s: RecState, e: RecommendationsEvent): RecState {
  switch (e.type) {
    case "meta":
      return { ...s, meta: e };
    case "start":
      return { ...s, model: { provider: e.provider, model: e.model, locality: e.locality } };
    case "delta":
      return { ...s, text: s.text + e.text };
    case "rewrite":
      return { ...s, text: "", rewriting: true };
    case "done":
      return { ...s, text: e.text, check: e.check, latencyMs: e.latency_ms, running: false, rewriting: false, rewrite: e };
    case "error":
      return { ...s, error: failureFromEvent(e.message, !!s.text), running: false };
    default:
      return s;
  }
}

const toolLabel = (tool: string) => uz.analysis.tools[tool] ?? tool;

const dayOf = (d: Date) => new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime();

/** «bugun», «kecha» or the date. */
function dayLabel(iso: string): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  const days = Math.round((dayOf(new Date()) - dayOf(d)) / 86_400_000);
  if (days === 0) return t.today;
  if (days === 1) return t.yesterday;
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
}

const runLabel = (r: AnalysisRun) => t.runOption(r.id, toolLabel(r.tool), dayLabel(r.created_at), r.question);

export function RecommendationsTool({ active }: { active: boolean }) {
  const [runs, setRuns] = useState<AnalysisRun[] | null>(null);
  const [works, setWorks] = useState<SavedWork[]>([]);
  const [runId, setRunId] = useState<number | null>(null);
  const [picked, setPicked] = useState<string[]>([]);
  const [showWorks, setShowWorks] = useState(false);
  const [question, setQuestion] = useState("");
  const questionRef = useRef<HTMLTextAreaElement | null>(null);
  /** What the last answer was asked for, shown above it. */
  const [asked, setAsked] = useState("");
  const [lastRunId, setLastRunId] = useState<number | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [s, setS] = useState<RecState>(EMPTY);
  const abort = useRef<AbortController | null>(null);
  /** Request of the last run, resent unchanged by «Qayta urinish». */
  const lastBody = useRef<RecommendationsBody | null>(null);

  useEffect(() => {
    Promise.all([api.allRuns(), api.library("apa")])
      .then(([r, lib]) => {
        const done = r.filter((x) => x.result !== null);
        setRuns(done);
        // UX-1: the newest run is preselected (usually the one just computed); the user can pick another.
        setRunId((cur) => cur ?? newestRun(done)?.id ?? null);
        setWorks(lib.items);
      })
      .catch((e) => setLoadError(e instanceof ApiError ? e.message : uz.research.loadError));
    return () => abort.current?.abort();
  }, []);

  const run = runs?.find((r) => r.id === runId) ?? null;

  function toggle(id: string) {
    setPicked((p) => (p.includes(id) ? p.filter((x) => x !== id) : p.length < MAX_WORKS ? [...p, id] : p));
  }

  async function start(retry = false) {
    const body: RecommendationsBody | null = retry
      ? lastBody.current
      : run && { run_id: run.id, work_ids: picked, ...(question.trim() ? { question: question.trim() } : {}) };
    if (!body) return;
    lastBody.current = body;
    if (!retry && run) {
      setAsked(body.question ?? runLabel(run));
      setLastRunId(run.id);
      setQuestion("");
    }
    setShowWorks(false);
    abort.current?.abort();
    const ctrl = new AbortController();
    abort.current = ctrl;
    // An answer that was replaced or cleared must not write into the state of the next one.
    const update = (fn: (x: RecState) => RecState) => {
      if (abort.current === ctrl) setS(fn);
    };
    setS({ ...EMPTY, running: true });
    try {
      await streamRecommendations(body, (e) => update((x) => reduce(x, e)), ctrl.signal);
    } catch (e) {
      const aborted = ctrl.signal.aborted;
      // Stopped: the text comes back to be changed and sent again.
      if (aborted && abort.current === ctrl) setQuestion((cur) => cur || (body.question ?? ""));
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
    setAsked("");
    requestAnimationFrame(() => questionRef.current?.focus());
  }

  if (!active) return null;

  // The link opens the result the text was written from, also after another one is picked for the next question.
  const usedRun = s.meta && runs?.find((r) => r.id === s.meta?.run.id);
  const runHref = usedRun ? `/analysis?dataset=${encodeURIComponent(usedRun.dataset_id)}#run-${usedRun.id}` : undefined;
  const sources = s.meta?.sources ?? [];
  const labels = {
    invalidMarker: t.invalidMarker,
    unverifiedNumber: t.unverifiedNumber,
    citeTitle: t.citeTitle,
    resultTitle: t.resultMarkerTitle,
    resultMarker: t.resultMarker,
  };
  const checked = s.check !== null && s.check.ok && s.check.uses_result;
  const basis = s.meta && t.basedOn(s.meta.run.id, toolLabel(s.meta.run.tool), s.meta.run.dataset);
  const sourceTexts = sources.map((x) => `[${x.n}] ${x.title}${x.year ? ` (${x.year})` : ""}`);
  const copied = [plainText(s.text).replaceAll("[R]", `[${t.resultMarker}]`), basis ?? "", sourceTexts.join("\n")]
    .filter(Boolean)
    .join("\n\n");
  const noRuns = runs !== null && runs.length === 0;

  const composer = (
    <>
      <PromptBox
        value={question}
        onChange={setQuestion}
        onSubmit={() => void start()}
        placeholder={t.questionPlaceholder}
        label={t.question}
        busy={s.running}
        onStop={() => abort.current?.abort()}
        blocked={run === null}
        // Without a question only for a result not answered yet: a second Enter must not replace the answer.
        optional={s === EMPTY || runId !== lastRunId}
        maxLength={1000}
        sendLabel={t.submit}
        fieldRef={questionRef}
        testId="rec-question"
        sendTestId="rec-run-button"
        above={
          showWorks && (
            <fieldset className="rs-ask-panel" id="rec-works-panel">
              <legend>{t.worksTitle(picked.length, MAX_WORKS)}</legend>
              {works.length === 0 ? (
                <p className="muted small">
                  {t.noWorks} <Link href="/search">{t.searchLink}</Link>
                </p>
              ) : (
                <ul className="rs-works-list" data-testid="rec-works">
                  {works.map((w) => (
                    <li key={w.id}>
                      <label>
                        <input
                          type="checkbox"
                          checked={picked.includes(w.id)}
                          disabled={!picked.includes(w.id) && picked.length >= MAX_WORKS}
                          onChange={() => toggle(w.id)}
                        />
                        <span>
                          {w.title}
                          {w.year ? ` (${w.year})` : ""}
                          {!w.has_abstract && <span className="muted small"> · {t.noAbstract}</span>}
                        </span>
                      </label>
                    </li>
                  ))}
                </ul>
              )}
              {picked.length >= MAX_WORKS && <p className="muted small">{t.worksMax(MAX_WORKS)}</p>}
            </fieldset>
          )
        }
        tools={
          <>
            {!noRuns && (
              <Picker icon={<IconChart size={16} />}>
                <select
                  value={runId ?? ""}
                  onChange={(e) => setRunId(e.target.value ? Number(e.target.value) : null)}
                  disabled={runs === null}
                  aria-label={t.run}
                  data-testid="rec-run"
                >
                  <option value="">{t.runPlaceholder}</option>
                  {(runs ?? []).map((r) => (
                    <option key={r.id} value={r.id}>
                      {runLabel(r)}
                    </option>
                  ))}
                </select>
              </Picker>
            )}
            <PanelToggle
              icon={<IconLibrary size={16} />}
              open={showWorks}
              controls="rec-works-panel"
              onToggle={() => setShowWorks((v) => !v)}
              testId="rec-works-toggle"
            >
              {t.works(picked.length)}
            </PanelToggle>
          </>
        }
      />
      {noRuns && (
        <p className="rs-ask-note" data-testid="rec-no-runs">
          {t.noRuns} <Link href="/analysis">{t.analysisLink}</Link>
        </p>
      )}
      {loadError && (
        <p className="error" role="alert">
          {loadError}
        </p>
      )}
    </>
  );

  const result = (
    <>
      {(s.meta || s.text) && (
        <section className="rs-answer" aria-label={t.resultTitle} aria-busy={s.running} data-testid="rec-result">
          {s.check && (
            <How ok={checked} summary={checked ? t.summaryOk : t.summaryProblems}>
              {basis && (
                <p>
                  {basis}
                  {runHref && (
                    <>
                      {" · "}
                      <Link href={runHref}>{t.openRun}</Link>
                    </>
                  )}
                </p>
              )}
              {s.model && <ModelNote model={s.model} latencyMs={s.latencyMs} />}
            </How>
          )}
          {s.meta?.local_only && <LocalOnly>{t.localOnly}</LocalOnly>}
          {s.text && (
            <div>
              <CitedText
                text={s.text}
                nSources={sources.length}
                prefix={SRC_PREFIX}
                unverified={s.check?.numbers.unverified ?? []}
                labels={labels}
                resultHref={runHref}
                onCite={(n) => focusTarget(`${SRC_PREFIX}${n}`)}
              />
              {s.running && <Caret />}
            </div>
          )}
          {s.running && (!s.text || s.rewriting) && <StreamingDots label={s.rewriting ? uz.research.rewriting : t.working} />}
          {s.error?.partial && !s.running && (
            <p className="warning" role="status" data-testid="partial-mark">
              {uz.stream.partialMark}
            </p>
          )}
          <RewriteNote info={s.rewrite} />
          {s.check && !s.check.uses_result && <CheckChip kind="info">{t.noResultUse}</CheckChip>}
          {/* unused sources are marked in the list below */}
          {s.check && !s.check.ok && <CheckSummary check={{ ...s.check, uncited_sources: [] }} texts={t} />}
          {sources.length > 0 && (
            <div className="rs-sources-block">
              <h2 className="block-title">{t.sourcesUsed}</h2>
              <ol className="rs-source-rows">
                {sources.map((src) => (
                  <li key={src.n} id={`${SRC_PREFIX}${src.n}`} tabIndex={-1}>
                    <span className="rs-source-title">
                      <span className="rs-src-n">{src.n}</span> {src.title}
                      {src.year ? ` (${src.year})` : ""}
                    </span>
                    {s.check && !s.check.cited.includes(src.n) && (
                      <span className="rs-source-sub">{uz.research.sources.notCited}</span>
                    )}
                  </li>
                ))}
              </ol>
            </div>
          )}
          {s.check && s.text && (
            <div className="rs-answer-actions">
              <CopyButton text={copied} />
              <AddTextToReport
                key={`${s.meta?.run.id}-${s.latencyMs}`}
                heading={t.resultTitle}
                body={[
                  t.reportNote,
                  ...(s.check.ok ? [] : [t.reportProblems]),
                  ...(s.check.numbers.unverified.length > 0 ? [t.checkNumbers(s.check.numbers.unverified.join(", "))] : []),
                  copied,
                ].join("\n\n")}
              />
            </div>
          )}
          {s.text && <p className="rs-ai-note">{t.aiDisclaimer}</p>}
        </section>
      )}
      {s.running && !s.meta && !s.text && <StreamingDots label={t.working} />}
      {s.error && <RetryError failure={s.error} onRetry={() => void start(true)} disabled={s.running} testId="rec-error" />}
    </>
  );

  return (
    <ToolPage
      title={uz.research.heads.recommendations}
      started={s !== EMPTY}
      asked={asked}
      composer={composer}
      result={result}
      onRestart={restart}
    >
      {!noRuns && (
        <Examples
          items={t.examples}
          onPick={(text) => {
            setQuestion(text);
            questionRef.current?.focus();
          }}
          testId="rec-examples"
        />
      )}
    </ToolPage>
  );
}
