"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";

import { CheckSummary } from "@/components/CheckSummary";
import { CitedText } from "@/components/research/CitedText";
import { RewriteNote } from "@/components/research/RewriteNote";
import { AiMark, Caret, CheckChip, ModelLine, PrivacyNotice, StreamingDots } from "@/components/ui/ai";
import { IconSparkle } from "@/components/ui/icons";
import { InputAids } from "@/components/ui/ExampleChips";
import { RetryError } from "@/components/ui/RetryError";
import { uz } from "@/i18n/uz";
import { api, ApiError, type AnalysisRun, type Locality, type ReviewCheck, type SavedWork } from "@/lib/api";
import {
  streamRecommendations,
  type RecommendationsBody,
  type RecommendationsEvent,
  type RewriteInfo,
} from "@/lib/researchStream";
import { newestRun } from "@/lib/newestRun";
import { failureFromError, failureFromEvent, type StreamFailure } from "@/lib/streamFailure";
import { submitOnModEnter } from "@/lib/submitShortcut";

const t = uz.research.recommendations;
const MAX_WORKS = 10;
const SRC_PREFIX = "rec-src-";

type Meta = Extract<RecommendationsEvent, { type: "meta" }>;

interface RecState {
  running: boolean;
  meta: Meta | null;
  model: { provider: string; model: string; locality: Locality } | null;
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

export function RecommendationsTab() {
  const [runs, setRuns] = useState<AnalysisRun[] | null>(null);
  const [works, setWorks] = useState<SavedWork[]>([]);
  const [runId, setRunId] = useState<number | null>(null);
  const [picked, setPicked] = useState<string[]>([]);
  const [question, setQuestion] = useState("");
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
  const canRun = run !== null && !s.running;

  function toggle(id: string) {
    setPicked((p) => (p.includes(id) ? p.filter((x) => x !== id) : p.length < MAX_WORKS ? [...p, id] : p));
  }

  async function start(retry = false) {
    const body: RecommendationsBody | null = retry
      ? lastBody.current
      : run && { run_id: run.id, work_ids: picked, ...(question.trim() ? { question: question.trim() } : {}) };
    if (!body) return;
    lastBody.current = body;
    abort.current?.abort();
    const ctrl = new AbortController();
    abort.current = ctrl;
    setS({ ...EMPTY, running: true });
    try {
      await streamRecommendations(body, (e) => setS((x) => reduce(x, e)), ctrl.signal);
    } catch (e) {
      const aborted = ctrl.signal.aborted;
      setS((x) => ({
        ...x,
        error: failureFromError(e, {
          aborted,
          partial: !!x.text,
          stopped: uz.research.stopped,
          fallback: uz.research.loadError,
        }),
      }));
    } finally {
      setS((x) => ({ ...x, running: false }));
    }
  }

  const runHref = s.meta && run ? `/analysis?dataset=${encodeURIComponent(run.dataset_id)}#run-${s.meta.run.id}` : undefined;
  const nSources = s.meta?.sources.length ?? 0;
  const labels = {
    invalidMarker: t.invalidMarker,
    unverifiedNumber: t.unverifiedNumber,
    citeTitle: t.citeTitle,
    resultTitle: t.resultMarkerTitle,
  };

  return (
    <div className="tab-body">
      <section className="card" aria-labelledby="rec-title">
        <h2 id="rec-title">{t.title}</h2>
        <p className="muted small">{t.intro}</p>
        {loadError && (
          <p className="error" role="alert">
            {loadError}
          </p>
        )}
        <form
          className="tool-form"
          onSubmit={(e) => {
            e.preventDefault();
            if (canRun) void start();
          }}
        >
          <label className="field">
            {t.run}
            {runs !== null && runs.length === 0 ? (
              <span className="muted small" data-testid="rec-no-runs">
                {t.noRuns}{" "}
                <Link href="/analysis" className="small">
                  {t.analysisLink}
                </Link>
              </span>
            ) : (
              <select
                value={runId ?? ""}
                onChange={(e) => setRunId(e.target.value ? Number(e.target.value) : null)}
                disabled={runs === null}
                data-testid="rec-run"
              >
                <option value="">{t.runPlaceholder}</option>
                {(runs ?? []).map((r) => (
                  <option key={r.id} value={r.id}>
                    {t.runOption(r.id, toolLabel(r.tool), r.question)}
                  </option>
                ))}
              </select>
            )}
          </label>
          <label className="field">
            {t.question}
            <textarea
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              placeholder={t.questionPlaceholder}
              rows={2}
              maxLength={1000}
              onKeyDown={submitOnModEnter}
              aria-describedby="rec-question-hint"
              data-testid="rec-question"
            />
          </label>
          <InputAids hintId="rec-question-hint" />
          <fieldset className="field">
            <legend>{t.works(picked.length, MAX_WORKS)}</legend>
            {works.length === 0 ? (
              <span className="muted small">{t.noWorks}</span>
            ) : (
              <ul className="pick-list" data-testid="rec-works">
                {works.map((w) => (
                  <li key={w.id}>
                    <label>
                      <input
                        type="checkbox"
                        checked={picked.includes(w.id)}
                        disabled={!picked.includes(w.id) && picked.length >= MAX_WORKS}
                        onChange={() => toggle(w.id)}
                      />{" "}
                      {w.title}
                      {w.year ? ` (${w.year})` : ""}
                      {!w.has_abstract && <span className="muted small"> · {t.noAbstract}</span>}
                    </label>
                  </li>
                ))}
              </ul>
            )}
            {picked.length >= MAX_WORKS && <span className="muted small">{t.worksMax(MAX_WORKS)}</span>}
          </fieldset>
          <div className="row">
            {s.running ? (
              <button type="button" className="secondary" onClick={() => abort.current?.abort()} data-testid="rec-stop">
                {uz.research.stop}
              </button>
            ) : (
              <button type="submit" className="ai-action" disabled={!canRun} data-testid="rec-run-button">
                <IconSparkle size={15} />
                {t.submit}
              </button>
            )}
          </div>
        </form>
        {s.error && (
          <RetryError failure={s.error} onRetry={() => void start(true)} disabled={s.running} testId="rec-error" />
        )}
      </section>

      {(s.meta || s.text) && (
        <section className="card ai-card" aria-labelledby="rec-result-title" aria-busy={s.running} data-testid="rec-result">
          <header className="ai-head">
            <AiMark size="md" />
            <h2 id="rec-result-title">{t.resultTitle}</h2>
            {s.running && s.text && <StreamingDots />}
          </header>
          {s.meta && (
            <p className="muted small">
              {t.basedOn(s.meta.run.id, toolLabel(s.meta.run.tool), s.meta.run.dataset)}
              {runHref && (
                <>
                  {" · "}
                  <Link href={runHref}>{t.openRun}</Link>
                </>
              )}
            </p>
          )}
          {s.meta?.local_only && <PrivacyNotice>{t.localOnly}</PrivacyNotice>}
          {s.model && (
            <ModelLine locality={s.model.locality} text={uz.research.modelUsed(s.model.provider, s.model.model)}>
              {s.latencyMs !== null && <span>{t.latency((s.latencyMs / 1000).toFixed(1))}</span>}
            </ModelLine>
          )}
          {s.text ? (
            <div className="interpretation">
              <CitedText
                text={s.text}
                nSources={nSources}
                prefix={SRC_PREFIX}
                unverified={s.check?.numbers.unverified ?? []}
                labels={labels}
                resultHref={runHref}
              />
              {s.running && <Caret />}
            </div>
          ) : (
            s.running && <StreamingDots label={s.rewriting ? uz.research.rewriting : t.working} />
          )}
          {s.rewriting && s.text && <p className="muted small">{uz.research.rewriting}</p>}
          {s.error?.partial && !s.running && (
            <p className="warning" role="status" data-testid="partial-mark">
              {uz.stream.partialMark}
            </p>
          )}
          <RewriteNote info={s.rewrite} />
          {s.check && (
            <>
              <CheckChip kind={s.check.uses_result ? "ok" : "info"}>
                {s.check.uses_result ? t.usesResult : t.noResultUse}
              </CheckChip>
              <CheckSummary check={s.check} texts={t} />
            </>
          )}
          {s.meta && s.meta.sources.length > 0 && (
            <>
              <h3 className="subhead">{t.sourcesUsed}</h3>
              <ol className="topic-sources">
                {s.meta.sources.map((src) => (
                  <li key={src.n} id={`${SRC_PREFIX}${src.n}`} className={s.check?.cited.includes(src.n) ? "cited" : undefined}>
                    <span className="src-n">[{src.n}]</span> {src.title}
                    {src.year ? ` (${src.year})` : ""}
                  </li>
                ))}
              </ol>
            </>
          )}
          <p className="muted small">{t.aiDisclaimer}</p>
        </section>
      )}
    </div>
  );
}
