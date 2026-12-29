"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";

import { formatValue, Highlighted } from "@/components/analysis/RunCard";
import { AddTextToReport, CopyButton, Examples, How, LocalOnly, ModelNote, Picker } from "@/components/research/parts";
import { CheckChip, ComputedLabel, PrivacyNotice, StreamingDots } from "@/components/ui/ai";
import { IconAlert, IconCheck, IconClose, IconDocument, IconLibrary, IconPlus } from "@/components/ui/icons";
import { PromptBox } from "@/components/ui/PromptBox";
import { RetryError } from "@/components/ui/RetryError";
import { ToolPage } from "@/components/ui/ToolPage";
import { uz } from "@/i18n/uz";
import {
  api,
  ApiError,
  type DatasetInfo,
  type Hypothesis,
  type HypothesisTestResult,
  type MethodologyResult,
  type ResearchMethod,
} from "@/lib/api";
import { streamMethodology, type MethodologyStage } from "@/lib/researchStream";
import { failureFromError, failureFromEvent, type StreamFailure } from "@/lib/streamFailure";

const t = uz.research.methodology;
const MIN_LEN = 10;
const ALPHAS = [0.01, 0.05, 0.1] as const;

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

function Facts({ m }: { m: ResearchMethod }) {
  return (
    <>
      <p>
        <span className="muted">{t.data}:</span> {m.data}
      </p>
      {m.refs.length > 0 && (
        <ul className="rs-method-refs" aria-label={t.refs}>
          {m.refs.map((r) => (
            <li key={r.doi}>
              {r.citation}{" "}
              <a href={r.url} target="_blank" rel="noreferrer noopener">
                doi:{r.doi}
              </a>
            </li>
          ))}
        </ul>
      )}
    </>
  );
}

function Availability({ m }: { m: ResearchMethod }) {
  return m.available ? (
    <span className="rs-method-state" data-ok="true" data-testid="method-available">
      <IconCheck size={15} />
      {t.available}
      {m.tool && ` (${t.toolLabel(uz.analysis.tools[m.tool] ?? m.tool)})`}
    </span>
  ) : (
    <span className="rs-method-state" data-testid="method-unavailable">
      {t.unavailable}
    </span>
  );
}

/** All methods the AI may choose from, over the page: it can be read at the start and next to a result. */
function Catalog({ methods }: { methods: ResearchMethod[] }) {
  const dialog = useRef<HTMLDialogElement | null>(null);
  return (
    <>
      <button
        type="button"
        className="ghost rs-panel-toggle"
        onClick={() => dialog.current?.showModal()}
        data-testid="method-catalog-open"
      >
        <IconLibrary size={16} />
        <span>{t.catalog}</span>
      </button>
      <dialog
        ref={dialog}
        className="rs-catalog"
        aria-labelledby="catalog-title"
        // a click on the backdrop closes it, like Escape
        onClick={(e) => {
          if (e.target === e.currentTarget) e.currentTarget.close();
        }}
        data-testid="method-catalog"
      >
        <div className="rs-catalog-body">
          <header className="rs-catalog-head">
            <h2 id="catalog-title">{t.catalogTitle(methods.length)}</h2>
            <button type="button" className="prompt-icon" onClick={() => dialog.current?.close()} aria-label={t.catalogClose}>
              <IconClose size={18} />
            </button>
          </header>
          <p className="muted small">{t.catalogIntro}</p>
          <ul className="rs-catalog-list">
            {methods.map((m) => (
              <li key={m.id} data-testid="method">
                <h4>{m.name}</h4>
                <p>{m.when}</p>
                <Availability m={m} />
                <details className="rs-more">
                  <summary>{t.catalogDetails}</summary>
                  <Facts m={m} />
                </details>
              </li>
            ))}
          </ul>
        </div>
      </dialog>
    </>
  );
}

function ChosenMethod({ m, unverified }: { m: ResearchMethod; unverified: string[] }) {
  return (
    <li data-testid="method">
      <p>
        <strong>{/[.!?]$/.test(m.name) ? m.name : `${m.name}.`}</strong>{" "}
        {m.why && <Highlighted text={m.why} unverified={unverified} />}
      </p>
      <Availability m={m} />
      <details className="rs-more">
        <summary>{t.details}</summary>
        <p>
          <span className="muted">{t.when}:</span> {m.when}
        </p>
        <Facts m={m} />
      </details>
    </li>
  );
}

function Verdict({ res }: { res: HypothesisTestResult }) {
  const v = res.verdict;
  return (
    <div className="rs-verdict" data-status={v.status} role="status" data-testid="verdict">
      <ComputedLabel />
      <p className="rs-verdict-head">
        <span className="rs-verdict-name" data-testid={`verdict-${v.status}`}>
          {v.status === "supported" ? <IconCheck size={16} /> : <IconAlert size={16} />}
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
        {v.model && (
          <span className="small muted">
            {t.model}: {t.modelNames[v.model] ?? v.model}
          </span>
        )}
      </p>
      <p className="small">{v.explanation}</p>
      {res.corrections.length > 0 && (
        <p className="small muted">
          {res.corrections.map((c) => (
            <span key={c}>
              {t.corrected}: {c}{" "}
            </span>
          ))}
        </p>
      )}
      <p className="small">
        <Link
          href={`/analysis?dataset=${encodeURIComponent(res.run.dataset_id)}#run-${res.run.id}`}
          data-testid="verdict-run-link"
        >
          {t.runLink(res.run.id)}
        </Link>
      </p>
    </div>
  );
}

function HypothesisRow({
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
  const canTest = h.testable && spec !== null;
  return (
    <li className="rs-hypothesis" data-testid="hypothesis">
      <div className="rs-hyp-line">
        <p>
          <strong>H{h.n}.</strong> <Highlighted text={h.statement} unverified={unverified} />
        </p>
        {canTest && (
          <button
            type="button"
            className="rs-hyp-test"
            onClick={onTest}
            disabled={test?.running}
            aria-label={test?.running ? undefined : `${test?.result ? t.retest : t.test}: H${h.n}`}
            data-testid="hypothesis-test"
          >
            {test?.running ? t.testing : test?.result ? t.retest : t.test}
          </button>
        )}
      </div>
      {(h.corrections ?? []).map((c) => (
        <p key={c} className="muted small">
          {t.corrected}: {c}
        </p>
      ))}
      {!canTest && hasDataset && <p className="muted small">{t.notTestableHere}</p>}
      <details className="rs-more">
        <summary>{t.hypDetails}</summary>
        <p>{h.h0}</p>
        <p>{h.h1}</p>
        <dl className="rs-hyp-facts">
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
          {canTest && (
            <>
              <dt>
                <label htmlFor={`alpha-${h.n}`}>{t.alpha}</label>
              </dt>
              <dd>
                <select
                  id={`alpha-${h.n}`}
                  value={test?.alpha ?? 0.05}
                  onChange={(e) => onAlpha(Number(e.target.value))}
                  disabled={test?.running}
                >
                  {ALPHAS.map((a) => (
                    <option key={a} value={a}>
                      {a}
                    </option>
                  ))}
                </select>
              </dd>
            </>
          )}
        </dl>
      </details>
      {test?.error && (
        <p className="error" role="alert">
          {test.error}
        </p>
      )}
      {test?.result && <Verdict res={test.result} />}
    </li>
  );
}

/** The plan as plain text, for copying and for the report. */
function planText(result: MethodologyResult): string {
  const block = (title: string, lines: string[]) => (lines.length ? [[title, ...lines].join("\n")] : []);
  const refs = result.methods.flatMap((m) => m.refs.map((r) => `${r.citation} doi:${r.doi}`));
  return [
    ...block(
      t.methodsTitle,
      result.methods.map((m) => `- ${m.name}${m.why ? `: ${m.why}` : ""}`),
    ),
    ...block(
      t.questionsTitle,
      result.research_questions.map((q, i) => `${i + 1}. ${q}`),
    ),
    ...block(
      t.hypothesesTitle,
      result.hypotheses.map((h) => `H${h.n}. ${h.statement}`),
    ),
    ...block(
      t.refs,
      [...new Set(refs)].map((r) => `- ${r}`),
    ),
  ].join("\n\n");
}

/** A text handed over from another tool (a proposed topic); `n` changes on every hand-over, even of the same text. */
export interface MethodologySeed {
  text: string;
  n: number;
}

export function MethodologyTool({ active, seed = null }: { active: boolean; seed?: MethodologySeed | null }) {
  const [question, setQuestion] = useState("");
  /** Question of the last plan, shown above it; "" = nothing asked yet. */
  const [asked, setAsked] = useState("");
  // A new seed replaces the question (state adjusted during render, not in an effect).
  const [seenSeed, setSeenSeed] = useState<MethodologySeed | null>(null);
  if (seed !== seenSeed) {
    setSeenSeed(seed);
    if (seed) setQuestion(seed.text);
  }
  const questionRef = useRef<HTMLTextAreaElement | null>(null);
  useEffect(() => {
    if (!seed) return;
    // The tool appears in the same update: focus once it is shown, ready for Enter.
    const id = requestAnimationFrame(() => questionRef.current?.focus());
    return () => cancelAnimationFrame(id);
  }, [seed]);
  const [datasetId, setDatasetId] = useState("");
  const [datasets, setDatasets] = useState<DatasetInfo[] | null>(null);
  const [datasetsError, setDatasetsError] = useState(false);
  const [methods, setMethods] = useState<ResearchMethod[]>([]);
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
      .then(setMethods)
      .catch(() => setMethods([]));
    return () => {
      abort.current?.abort();
      pending.forEach((c) => c.abort());
    };
  }, []);

  async function suggest(retry = false) {
    const body = retry ? lastBody.current : { question: question.trim(), ...(datasetId ? { dataset_id: datasetId } : {}) };
    if (!body) return;
    lastBody.current = body;
    setAsked(body.question);
    if (!retry) setQuestion("");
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
    // A plan that was replaced or cleared must not write into the state of the next one.
    const current = () => abort.current === ctrl;
    try {
      await streamMethodology(
        body,
        (e) => {
          if (!current()) return;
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
      if (failed && current()) setError(failureFromEvent(failed, false));
    } catch (e) {
      if (!current()) return;
      // Stopped: the text comes back to be changed and sent again.
      if (ctrl.signal.aborted) setQuestion((cur) => cur || body.question);
      setError(
        failureFromError(e, {
          aborted: ctrl.signal.aborted,
          partial: false,
          stopped: uz.research.stopped,
          fallback: uz.research.loadError,
        }),
      );
    } finally {
      if (current()) {
        setRunning(false);
        setProgress(null);
      }
    }
  }

  function restart() {
    const ctrl = abort.current;
    abort.current = null;
    ctrl?.abort();
    testAborts.current.forEach((c) => c.abort());
    testAborts.current.clear();
    setRunning(false);
    setProgress(null);
    setError(null);
    setResult(null);
    setTests({});
    setAsked("");
    requestAnimationFrame(() => questionRef.current?.focus());
  }

  const blankTest: TestState = { alpha: 0.05, running: false, result: null, error: null };
  const patchTest = (n: number, patch: Partial<TestState>) =>
    setTests((m) => ({ ...m, [n]: { ...(m[n] ?? blankTest), ...patch } }));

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

  if (!active) return null;

  const tooShort = question.trim().length < MIN_LEN;
  const composer = (
    <>
      <PromptBox
        value={question}
        onChange={setQuestion}
        onSubmit={() => void suggest()}
        placeholder={t.questionPlaceholder}
        label={t.question}
        busy={running}
        onStop={() => abort.current?.abort()}
        blocked={tooShort}
        maxLength={1000}
        sendLabel={t.submit}
        fieldRef={questionRef}
        testId="method-question"
        sendTestId="method-run"
        tools={
          <>
            {datasets?.length === 0 && !datasetsError ? (
              <Link href="/analysis" className="ghost rs-panel-toggle" title={t.datasetHint}>
                <IconPlus size={16} />
                <span>{t.addDataset}</span>
              </Link>
            ) : (
              <Picker icon={<IconDocument size={16} />}>
                <select
                  value={datasetId}
                  onChange={(e) => setDatasetId(e.target.value)}
                  aria-label={t.dataset}
                  title={t.datasetHint}
                  data-testid="method-dataset"
                >
                  <option value="">{t.noDataset}</option>
                  {(datasets ?? []).map((d) => (
                    <option key={d.id} value={d.id}>
                      {d.title} · {uz.analysis.rows(d.rows)}
                      {d.confidential ? ` · ${t.confidential}` : ""}
                    </option>
                  ))}
                </select>
              </Picker>
            )}
            {methods.length > 0 && <Catalog methods={methods} />}
          </>
        }
      />
      {question.trim() !== "" && tooShort && <p className="rs-ask-note">{t.questionNeed}</p>}
      {datasetsError && <p className="rs-ask-note">{t.datasetsError}</p>}
    </>
  );

  const view = (
    <>
      {running && <StreamingDots label={progressLabel(progress)} />}
      {error && <RetryError failure={error} onRetry={() => void suggest(true)} disabled={running} testId="method-error" />}
      {result && (
        <section className="rs-answer" aria-label={t.methodsTitle} data-testid="method-result">
          <How
            ok={unverified.length === 0 && result.methods.length > 0}
            summary={t.summary(methods.length, result.methods.length, result.hypotheses.length)}
          >
            {result.dataset && <p>{t.datasetUsed(result.dataset.title)}</p>}
            <ModelNote model={result.llm}>{result.llm.attempts > 1 && <span>{t.attempts(result.llm.attempts)}</span>}</ModelNote>
          </How>
          {result.local_only && <LocalOnly>{t.localOnly}</LocalOnly>}
          {result.privacy_findings.length > 0 && (
            <PrivacyNotice>{t.privacyFindings(result.privacy_findings.join(", "))}</PrivacyNotice>
          )}
          {unverified.length > 0 && (
            <CheckChip kind="unverified" role="alert" testId="method-unverified">
              {t.numbersWarning(unverified.join(", "))}
            </CheckChip>
          )}
          {result.dropped.length > 0 && (
            <div className="muted small" data-testid="method-dropped">
              <p>{t.dropped}</p>
              <ul>
                {result.dropped.map((d, i) => (
                  <li key={i}>{d}</li>
                ))}
              </ul>
            </div>
          )}

          <h2 className="block-title">{t.methodsTitle}</h2>
          {result.methods.length === 0 ? (
            <p className="muted">{t.noMethods}</p>
          ) : (
            <ul className="rs-chosen-methods">
              {result.methods.map((m) => (
                <ChosenMethod key={m.id} m={m} unverified={unverified} />
              ))}
            </ul>
          )}

          <h2 className="block-title">{t.questionsTitle}</h2>
          {result.research_questions.length === 0 ? (
            <p className="muted">{t.noQuestions}</p>
          ) : (
            <ol className="rs-plain-numbers" data-testid="research-questions">
              {result.research_questions.map((q) => (
                <li key={q}>
                  <Highlighted text={q} unverified={unverified} />
                </li>
              ))}
            </ol>
          )}

          <h2 className="block-title">{t.hypothesesTitle}</h2>
          {result.hypotheses.length === 0 ? (
            <p className="muted">{t.noHypotheses}</p>
          ) : (
            <>
              <ol className="rs-hypotheses" data-testid="hypotheses">
                {result.hypotheses.map((h) => (
                  <HypothesisRow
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
              {result.dataset === null && <p className="muted small">{t.notTestable}</p>}
            </>
          )}
          <div className="rs-answer-actions">
            <CopyButton text={planText(result)} />
            <AddTextToReport
              key={asked}
              heading={t.reportHeading}
              body={[
                `${t.question}: ${asked}`,
                t.reportNote,
                ...(unverified.length > 0 ? [t.numbersWarning(unverified.join(", "))] : []),
                planText(result),
              ].join("\n\n")}
            />
          </div>
          <p className="rs-ai-note">{t.aiDisclaimer}</p>
        </section>
      )}
    </>
  );

  return (
    <ToolPage
      title={uz.research.heads.methodology}
      started={asked !== ""}
      asked={asked}
      composer={composer}
      result={view}
      onRestart={restart}
    >
      <Examples
        items={t.examples}
        onPick={(text) => {
          setQuestion(text);
          questionRef.current?.focus();
        }}
        testId="method-examples"
      />
    </ToolPage>
  );
}
