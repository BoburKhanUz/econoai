"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";

import { formatValue, Highlighted } from "@/components/analysis/RunCard";
import { AiMark, CheckChip, ComputedLabel, ModelLine, PrivacyNotice, StreamingDots } from "@/components/ui/ai";
import { InputAids } from "@/components/ui/ExampleChips";
import { IconSparkle } from "@/components/ui/icons";
import { RetryError } from "@/components/ui/RetryError";
import { uz } from "@/i18n/uz";
import {
  api,
  ApiError,
  type DatasetInfo,
  type Hypothesis,
  type HypothesisTestResult,
  type MethodologyResult,
  type ResearchMethod,
  type VerdictStatus,
} from "@/lib/api";
import { streamMethodology, type MethodologyStage } from "@/lib/researchStream";
import { failureFromError, failureFromEvent, type StreamFailure } from "@/lib/streamFailure";
import { submitOnModEnter } from "@/lib/submitShortcut";

const t = uz.research.methodology;
const ALPHAS = [0.01, 0.05, 0.1] as const;
const VERDICT_ICON: Record<VerdictStatus, string> = { supported: "✓", opposite: "✗", not_significant: "≈", not_estimated: "?" };

/** Progress of the streamed plan: the model's JSON is not shown, only how much of it has arrived. */
interface Progress {
  stage: MethodologyStage;
  started: boolean;
  chars: number;
}

const progressLabel = (p: Progress | null) =>
  !p || !p.started ? t.waiting : p.stage === "repair" ? t.repairing(p.chars) : t.writing(p.chars);

interface TestState {
  alpha: number;
  running: boolean;
  result: HypothesisTestResult | null;
  error: string | null;
}

const errorText = (e: unknown) => (e instanceof ApiError ? e.message : uz.research.loadError);

function MethodCard({ m, unverified = [] }: { m: ResearchMethod; unverified?: string[] }) {
  return (
    <article className="method" data-testid="method">
      <header className="method-head">
        <h4>{m.name}</h4>
        {m.available ? (
          <span className="badge badge-ok" data-testid="method-available">
            <span aria-hidden="true">✓ </span>
            {t.available}
          </span>
        ) : (
          <span className="badge badge-muted" data-testid="method-unavailable">
            <span aria-hidden="true">○ </span>
            {t.unavailable}
          </span>
        )}
        {m.available && m.tool && <span className="muted small">{t.toolLabel(uz.analysis.tools[m.tool] ?? m.tool)}</span>}
      </header>
      {m.why && (
        <p className="method-why">
          <strong>{t.why}:</strong> <Highlighted text={m.why} unverified={unverified} />
        </p>
      )}
      <dl className="method-facts">
        <dt>{t.when}</dt>
        <dd>{m.when}</dd>
        <dt>{t.data}</dt>
        <dd>{m.data}</dd>
      </dl>
      {m.refs.length > 0 && (
        <div className="method-refs">
          <span className="small muted">{t.refs}:</span>
          <ul>
            {m.refs.map((r) => (
              <li key={r.doi}>
                {r.citation}{" "}
                <a href={r.url} target="_blank" rel="noreferrer noopener">
                  doi:{r.doi}
                </a>
              </li>
            ))}
          </ul>
        </div>
      )}
    </article>
  );
}

function Verdict({ res }: { res: HypothesisTestResult }) {
  const v = res.verdict;
  return (
    <div className={`verdict verdict-${v.status}`} role="status" data-testid="verdict">
      <ComputedLabel />
      <p className="verdict-head">
        <span className={`badge verdict-badge verdict-badge-${v.status}`} data-testid={`verdict-${v.status}`}>
          <span aria-hidden="true">{VERDICT_ICON[v.status]} </span>
          {t.verdicts[v.status] ?? v.label}
        </span>
        {v.coef !== null && (
          <span className="small">
            {t.coef} ({v.term}): <strong>{formatValue(v.coef)}</strong>
          </span>
        )}
        {v.p_value !== null && (
          <span className="small">
            {t.pValue}: <strong>{formatValue(v.p_value)}</strong> (α = {v.alpha})
          </span>
        )}
        {v.model && <span className="small muted">{t.model}: {t.modelNames[v.model] ?? v.model}</span>}
      </p>
      <p className="small">{v.explanation}</p>
      {res.corrections.length > 0 && (
        <p className="small muted">
          {res.corrections.map((c) => (
            <span key={c} className="badge">
              {t.corrected}: {c}
            </span>
          ))}
        </p>
      )}
      <p className="small">
        <Link href={`/analysis?dataset=${encodeURIComponent(res.run.dataset_id)}#run-${res.run.id}`} data-testid="verdict-run-link">
          {t.runLink(res.run.id)}
        </Link>
      </p>
    </div>
  );
}

function HypothesisCard({
  h,
  hasDataset,
  unverified,
  test,
  onAlpha,
  onTest,
}: {
  h: Hypothesis;
  hasDataset: boolean;
  unverified: string[];
  test: TestState | undefined;
  onAlpha: (a: number) => void;
  onTest: () => void;
}) {
  const spec = h.spec;
  const alphaId = `alpha-${h.n}`;
  return (
    <li className="hypothesis" data-testid="hypothesis">
      <p className="hyp-statement">
        <strong>H{h.n}.</strong> <Highlighted text={h.statement} unverified={unverified} />
      </p>
      <p className="hyp-h small">{h.h0}</p>
      <p className="hyp-h small">{h.h1}</p>
      <dl className="method-facts compact">
        <dt>{t.y}</dt>
        <dd>
          <code>{h.y}</code>
        </dd>
        <dt>{t.xMain}</dt>
        <dd>
          <code>{h.x_main}</code>
        </dd>
        {spec && spec.controls.length > 0 && (
          <>
            <dt>{t.controls}</dt>
            <dd>
              {spec.controls.map((c, i) => (
                <span key={c}>
                  {i > 0 && ", "}
                  <code>{c}</code>
                </span>
              ))}
            </dd>
          </>
        )}
        <dt>{t.expectedSign}</dt>
        <dd>{t.signs[h.expected_sign] ?? h.expected_sign}</dd>
        {h.tool && (
          <>
            <dt>{t.model}</dt>
            <dd>
              {t.tools[h.tool] ?? h.tool}
              {spec?.entity && spec.time && (
                <span className="muted">
                  {" "}
                  · {t.entity}: <code>{spec.entity}</code> · {t.time}: <code>{spec.time}</code>
                </span>
              )}
            </dd>
          </>
        )}
      </dl>
      {(h.corrections ?? []).length > 0 && (
        <p className="small">
          {(h.corrections ?? []).map((c) => (
            <span key={c} className="badge">
              {t.corrected}: {c}
            </span>
          ))}
        </p>
      )}
      {h.testable && spec ? (
        <div className="row hyp-actions">
          <label className="field" htmlFor={alphaId}>
            {t.alpha}
            <select id={alphaId} value={test?.alpha ?? 0.05} onChange={(e) => onAlpha(Number(e.target.value))} disabled={test?.running}>
              {ALPHAS.map((a) => (
                <option key={a} value={a}>
                  {a}
                </option>
              ))}
            </select>
          </label>
          <button type="button" onClick={onTest} disabled={test?.running} data-testid="hypothesis-test">
            {test?.running ? t.testing : test?.result ? t.retest : t.test}
          </button>
        </div>
      ) : (
        <p className="muted small">{hasDataset ? t.notTestableHere : t.notTestable}</p>
      )}
      {test?.error && (
        <p className="error" role="alert">
          {test.error}
        </p>
      )}
      {test?.result && <Verdict res={test.result} />}
    </li>
  );
}

/** A text handed over from another tab (a proposed topic); `n` changes on every hand-over, even of the same text. */
export interface MethodologySeed {
  text: string;
  n: number;
}

export function MethodologyTab({ seed = null }: { seed?: MethodologySeed | null }) {
  const [question, setQuestion] = useState("");
  // A new seed replaces the question (state adjusted during render, not in an effect).
  const [seenSeed, setSeenSeed] = useState<MethodologySeed | null>(null);
  if (seed !== seenSeed) {
    setSeenSeed(seed);
    if (seed) setQuestion(seed.text);
  }
  const questionRef = useRef<HTMLTextAreaElement | null>(null);
  useEffect(() => {
    if (!seed) return;
    // The panel becomes visible in the same update: focus once it is shown, ready for Ctrl+Enter.
    const id = requestAnimationFrame(() => questionRef.current?.focus());
    return () => cancelAnimationFrame(id);
  }, [seed]);
  const [datasetId, setDatasetId] = useState("");
  const [datasets, setDatasets] = useState<DatasetInfo[] | null>(null);
  const [datasetsError, setDatasetsError] = useState(false);
  const [catalog, setCatalog] = useState<ResearchMethod[]>([]);
  const [running, setRunning] = useState(false);
  const [result, setResult] = useState<MethodologyResult | null>(null);
  const [error, setError] = useState<StreamFailure | null>(null);
  const [progress, setProgress] = useState<Progress | null>(null);
  const [tests, setTests] = useState<Record<number, TestState>>({});
  const abort = useRef<AbortController | null>(null);
  /** Request of the last plan, resent unchanged by «Qayta urinish». */
  const lastBody = useRef<{ question: string; dataset_id?: string } | null>(null);
  const testAborts = useRef<Set<AbortController>>(new Set());

  useEffect(() => {
    const pending = testAborts.current;
    api
      .datasets()
      .then(setDatasets)
      .catch(() => {
        setDatasets([]);
        setDatasetsError(true);
      });
    api
      .researchMethods()
      .then(setCatalog)
      .catch(() => setCatalog([]));
    return () => {
      abort.current?.abort();
      pending.forEach((c) => c.abort());
    };
  }, []);

  const canRun = question.trim().length >= 10 && !running;

  async function suggest(retry = false) {
    const body = retry ? lastBody.current : { question: question.trim(), ...(datasetId ? { dataset_id: datasetId } : {}) };
    if (!body) return;
    lastBody.current = body;
    abort.current?.abort();
    testAborts.current.forEach((c) => c.abort());
    testAborts.current.clear();
    const ctrl = new AbortController();
    abort.current = ctrl;
    setRunning(true);
    setError(null);
    setResult(null);
    setTests({});
    setProgress({ stage: "plan", started: false, chars: 0 });
    let chars = 0;
    let failed: string | null = null;
    try {
      await streamMethodology(
        body,
        (e) => {
          if (e.type === "stage") {
            chars = 0;
            setProgress({ stage: e.stage, started: false, chars: 0 });
          } else if (e.type === "start") {
            setProgress((p) => p && { ...p, started: true });
          } else if (e.type === "delta") {
            chars += e.text.length;
            setProgress((p) => p && { ...p, started: true, chars });
          } else if (e.type === "done") {
            setResult(e);
          } else if (e.type === "error") {
            failed = e.message;
          }
        },
        ctrl.signal,
      );
      // The model's JSON is never shown (only its length), so there is no partial text to mark.
      if (failed) setError(failureFromEvent(failed, false));
    } catch (e) {
      setError(
        failureFromError(e, {
          aborted: ctrl.signal.aborted,
          partial: false,
          stopped: uz.research.stopped,
          fallback: uz.research.loadError,
        }),
      );
    } finally {
      setRunning(false);
      setProgress(null);
    }
  }

  const blankTest: TestState = { alpha: 0.05, running: false, result: null, error: null };
  const patchTest = (n: number, patch: Partial<TestState>) => setTests((m) => ({ ...m, [n]: { ...(m[n] ?? blankTest), ...patch } }));

  async function test(h: Hypothesis) {
    if (!h.spec || !result?.dataset) return;
    const alpha = tests[h.n]?.alpha ?? 0.05;
    const ctrl = new AbortController();
    testAborts.current.add(ctrl);
    patchTest(h.n, { running: true, error: null });
    try {
      const res = await api.testHypothesis(h.spec, result.dataset.id, alpha, ctrl.signal);
      patchTest(h.n, { running: false, result: res });
    } catch (e) {
      if (!ctrl.signal.aborted) patchTest(h.n, { running: false, error: errorText(e) });
    } finally {
      testAborts.current.delete(ctrl);
    }
  }

  const unverified = result?.check.unverified ?? [];

  return (
    <div className="tab-body">
      <section className="card" aria-labelledby="method-title">
        <h2 id="method-title">{t.title}</h2>
        <p className="muted small">{t.intro}</p>
        <form
          className="tool-form"
          onSubmit={(e) => {
            e.preventDefault();
            if (canRun) void suggest();
          }}
        >
          <label className="field">
            {t.question}
            <textarea
              ref={questionRef}
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              onKeyDown={submitOnModEnter}
              placeholder={t.questionPlaceholder}
              rows={3}
              minLength={10}
              maxLength={1000}
              required
              aria-describedby="method-question-hint"
              data-testid="method-question"
            />
          </label>
          <InputAids
            hintId="method-question-hint"
            examples={t.examples}
            disabled={running}
            onPick={(text) => {
              setQuestion(text);
              questionRef.current?.focus();
            }}
            testId="method-examples"
          />
          <label className="field">
            {t.dataset}
            <select value={datasetId} onChange={(e) => setDatasetId(e.target.value)} disabled={running} data-testid="method-dataset">
              <option value="">{t.noDataset}</option>
              {(datasets ?? []).map((d) => (
                <option key={d.id} value={d.id}>
                  {d.title} · {uz.analysis.rows(d.rows)}
                  {d.confidential ? ` · ${t.confidential}` : ""}
                </option>
              ))}
            </select>
          </label>
          {datasetsError && <p className="muted small">{t.datasetsError}</p>}
          {datasets && datasets.length === 0 && !datasetsError && (
            <p className="muted small">
              {t.noDatasets} <Link href="/analysis">{uz.nav.analysis} →</Link>
            </p>
          )}
          <div className="row">
            {running ? (
              <button type="button" className="secondary" onClick={() => abort.current?.abort()}>
                {uz.research.stop}
              </button>
            ) : (
              <button type="submit" className="ai-action" disabled={!canRun} data-testid="method-run">
                <IconSparkle size={15} />
                {t.submit}
              </button>
            )}
            {!running && question.trim().length < 10 && <span className="muted small">{t.questionNeed}</span>}
          </div>
        </form>
        {running && <StreamingDots label={progressLabel(progress)} />}
        {error && <RetryError failure={error} onRetry={() => void suggest(true)} disabled={running} testId="method-error" />}
        {catalog.length > 0 && (
          <details className="catalog">
            <summary>{t.catalogTitle(catalog.length)}</summary>
            <p className="muted small">{t.catalogIntro}</p>
            <div className="methods">
              {catalog.map((m) => (
                <MethodCard key={m.id} m={m} />
              ))}
            </div>
          </details>
        )}
      </section>

      {result && (
        <>
          <section className="card ai-card" aria-labelledby="method-result-title" data-testid="method-result">
            <header className="ai-head">
              <AiMark size="md" />
              <h2 id="method-result-title">{t.methodsTitle}</h2>
            </header>
            <ModelLine
              locality={result.llm.locality}
              text={
                <>
                  {uz.research.modelUsed(result.llm.provider, result.llm.model)}
                  {result.llm.attempts > 1 ? ` (${t.attempts(result.llm.attempts)})` : ""}
                </>
              }
            >
              {result.dataset && <span>{t.datasetUsed(result.dataset.title)}</span>}
            </ModelLine>
            {result.local_only && <PrivacyNotice>{t.localOnly}</PrivacyNotice>}
            {result.privacy_findings.length > 0 && (
              <PrivacyNotice>{t.privacyFindings(result.privacy_findings.join(", "))}</PrivacyNotice>
            )}
            {unverified.length > 0 && (
              <CheckChip kind="unverified" role="alert" testId="method-unverified">
                {t.numbersWarning(unverified.join(", "))}
              </CheckChip>
            )}
            {result.dropped.length > 0 && (
              <div className="dropped" data-testid="method-dropped">
                <p className="small">{t.dropped}</p>
                <ul>
                  {result.dropped.map((d, i) => (
                    <li key={i}>{d}</li>
                  ))}
                </ul>
              </div>
            )}
            {result.methods.length === 0 ? (
              <p className="muted">{t.noMethods}</p>
            ) : (
              <div className="methods">
                {result.methods.map((m) => (
                  <MethodCard key={m.id} m={m} unverified={unverified} />
                ))}
              </div>
            )}

            <h3 className="subhead">{t.questionsTitle}</h3>
            {result.research_questions.length === 0 ? (
              <p className="muted small">{t.noQuestions}</p>
            ) : (
              <ol className="rq-list" data-testid="research-questions">
                {result.research_questions.map((q) => (
                  <li key={q}>
                    <Highlighted text={q} unverified={unverified} />
                  </li>
                ))}
              </ol>
            )}
          </section>

          <section className="card ai-card" aria-labelledby="hyp-title">
            <header className="ai-head">
              <AiMark size="md" />
              <h2 id="hyp-title">{t.hypothesesTitle}</h2>
            </header>
            {result.hypotheses.length === 0 ? (
              <p className="muted">{t.noHypotheses}</p>
            ) : (
              <ol className="hypotheses" data-testid="hypotheses">
                {result.hypotheses.map((h) => (
                  <HypothesisCard
                    key={h.n}
                    h={h}
                    hasDataset={result.dataset !== null}
                    unverified={unverified}
                    test={tests[h.n]}
                    onAlpha={(a) => patchTest(h.n, { alpha: a })}
                    onTest={() => void test(h)}
                  />
                ))}
              </ol>
            )}
            <p className="muted small">{t.aiDisclaimer}</p>
          </section>
        </>
      )}
    </div>
  );
}
