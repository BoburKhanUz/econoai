"use client";

import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";

import { ConfidentialBadge, DatasetMenu, DatasetView, sourceLabel } from "@/components/analysis/DatasetView";
import { SiatImport, UploadDataset, WorldBankImport } from "@/components/analysis/DataSources";
import { ImfImport } from "@/components/analysis/ImfImport";
import { RunCard, type LiveInterpretation } from "@/components/analysis/RunCard";
import { ToolForm } from "@/components/analysis/ToolForm";
import { PageState, useRequireUser } from "@/components/AppShell";
import { PrivacyNotice, StreamingDots } from "@/components/ui/ai";
import { IconBank, IconClose, IconGlobe, IconPlus, IconSliders, IconSparkle, IconTable, IconTrend } from "@/components/ui/icons";
import { PromptBox } from "@/components/ui/PromptBox";
import { RetryError } from "@/components/ui/RetryError";
import { ToolPage } from "@/components/ui/ToolPage";
import { uz } from "@/i18n/uz";
import { api, ApiError, type AnalysisRun, type DatasetInfo } from "@/lib/api";
import { analysisExamples } from "@/lib/analysisExamples";
import { columnLabels } from "@/lib/columnLabels";
import { streamAnalysisAsk, streamInterpret, type AnalysisEvent } from "@/lib/analysisStream";
import { clearLastDataset, getLastDataset, pickInitialDataset, setLastDataset } from "@/lib/lastDataset";
import { scrollIntoViewGently } from "@/lib/scroll";
import { failureFromError, failureFromEvent, failureText, type StreamFailure } from "@/lib/streamFailure";

const t = uz.analysis;

type AskState = {
  question: string;
  /** Dataset the question was asked about: «Qayta urinish» resends exactly this request. */
  datasetId: string;
  plan: Extract<AnalysisEvent, { type: "plan" }> | null;
  localOnly: boolean;
  error: StreamFailure | null;
  done: boolean;
  /** the stored result: from here on the run card shows the question and the answer */
  runId: number | null;
};

const blankLive: LiveInterpretation = {
  text: "",
  check: null,
  provider: null,
  locality: null,
  error: null,
  streaming: true,
  rewriting: false,
  rewrite: null,
};

type Source = keyof typeof t.tiles;
const SOURCES: { id: Source; icon: ReactNode; testId: string }[] = [
  { id: "upload", icon: <IconTable size={20} />, testId: "upload-details" },
  { id: "siat", icon: <IconBank size={20} />, testId: "siat-details" },
  { id: "worldbank", icon: <IconGlobe size={20} />, testId: "wb-details" },
  { id: "imf", icon: <IconTrend size={20} />, testId: "imf-details" },
];
const LISTED = 8;
const RUNS_SHOWN = 5;

/** What tells two datasets with the same title apart; the file name only when the title is not made from it. */
const datasetLine = (d: DatasetInfo) =>
  [
    sourceLabel(d),
    t.rows(d.rows),
    t.cols(d.columns.length),
    d.created_at.slice(0, 10),
    d.filename && !d.filename.startsWith(`${d.title}.`) && d.filename,
  ]
    .filter(Boolean)
    .join(" · ");

/** How the model was chosen: by the AI or by the user's words, with every correction the program made to the plan. */
function PlanLine({ plan }: { plan: NonNullable<AskState["plan"]> }) {
  const model = plan.provider && `${plan.provider} · ${plan.model}`;
  if (!plan.tool)
    return plan.reason ? (
      <p className="run-plan" data-testid="plan-no-tool">
        <strong>{t.planNoTool}:</strong> {plan.reason} {model && <span className="muted">{model}</span>}
      </p>
    ) : null;
  return (
    <p className="run-plan" data-testid="plan">
      {plan.source === "llm" ? t.planLabel : t.planUser}: {t.tools[plan.tool]} {model && <span className="muted">{model}</span>}
      {(plan.column_corrections ?? []).map((c) => (
        <span key={c} className="run-plan-change">
          {t.corrected}: {c}
        </span>
      ))}
      {(plan.adjustments ?? []).map((a) => (
        <span key={a} className="run-plan-change" data-testid="plan-adjustment">
          {t.adjusted}: {a}
        </span>
      ))}
    </p>
  );
}

export function AnalysisApp() {
  const { user, failed } = useRequireUser();
  const [ready, setReady] = useState(false);
  const [datasets, setDatasets] = useState<DatasetInfo[]>([]);
  const [allListed, setAllListed] = useState(false);
  const [source, setSource] = useState<Source | null>(null);
  const [current, setCurrent] = useState<DatasetInfo | null>(null);
  const [imported, setImported] = useState<{ testId: string; text: string } | null>(null);
  /** newest first, as the API lists them; the page shows the newest last, like a chat */
  const [runs, setRuns] = useState<AnalysisRun[]>([]);
  const [allRuns, setAllRuns] = useState(false);
  const [live, setLive] = useState<Record<number, LiveInterpretation>>({});
  const [error, setError] = useState<string | null>(null);
  const [question, setQuestion] = useState("");
  const [ask, setAsk] = useState<AskState | null>(null);
  const [busy, setBusy] = useState(false);
  /** asked for before there was data: done as soon as a dataset is chosen */
  const [pending, setPending] = useState<"ask" | "manual" | null>(null);
  const [manual, setManual] = useState<{ from: AnalysisRun | null; key: number } | null>(null);
  /** the run to bring into view; `gentle`: made just now, not opened from a link or the history */
  const [target, setTarget] = useState<{ run: number; gentle: boolean } | null>(null);
  const [focusRun, setFocusRun] = useState<number | null>(null);
  const abortRef = useRef<AbortController | null>(null);
  const fieldRef = useRef<HTMLTextAreaElement | null>(null);
  const askRef = useRef<HTMLDivElement | null>(null);
  const manualRef = useRef<HTMLElement | null>(null);
  const openId = useRef<string | null>(null);
  // An upload or import ends long after it was started: it goes on with what is asked for by then.
  const asked = useRef({ question, pending });
  useEffect(() => {
    asked.current = { question, pending };
  }, [question, pending]);

  const fail = (e: unknown) => setError(e instanceof ApiError ? e.message : t.loadError);

  const show = useCallback((ds: DatasetInfo, rs: AnalysisRun[]) => {
    openId.current = ds.id;
    setLastDataset(ds.id);
    setCurrent(ds);
    setRuns(rs);
    setAllRuns(false);
    setAsk(null);
    setLive({});
    setManual(null);
    setFocusRun(null);
  }, []);

  // The dataset of the link (/analysis?dataset=<id>, with #run-<n> or &edit=<n> for one of its results), else the one
  // this browser opened last, else the only one there is (UX-1); else the page starts from choosing the data.
  useEffect(() => {
    if (!user) return;
    let ignore = false;
    const query = new URLSearchParams(window.location.search);
    const linked = query.get("dataset");
    const edited = Number(query.get("edit"));
    const hash = /^#run-(\d+)$/.exec(window.location.hash);
    const openOne = async (id: string | null) => {
      if (!id) return;
      const [ds, rs] = await Promise.all([api.dataset(id), api.runs(id)]);
      if (ignore) return;
      show(ds, rs);
      const from = rs.find((r) => r.id === edited);
      const run = rs.find((r) => r.id === Number(hash?.[1]))?.id;
      if (from) setManual({ from, key: from.id });
      else if (run !== undefined) {
        setFocusRun(run);
        setTarget({ run, gentle: false });
      } else if (rs.length > 0) setTarget({ run: rs[0].id, gentle: false });
    };
    const listed = api.datasets().then((d) => {
      if (!ignore) setDatasets(d);
      return d;
    });
    (linked
      ? Promise.all([openOne(linked), listed])
      : listed.then((d) => openOne(pickInitialDataset(d.map((x) => x.id), getLastDataset())))
    )
      .catch((e) => !ignore && fail(e))
      .finally(() => !ignore && setReady(true));
    return () => {
      ignore = true;
    };
  }, [user, show]);

  // A result is brought to the top of the screen once: when it was just made, or when the page opened on it.
  const reached = useRef<number | null>(null);
  useEffect(() => {
    if (!ready || !target || reached.current === target.run) return;
    const el = document.getElementById(`run-${target.run}`);
    if (!el) return;
    reached.current = target.run;
    if (target.gentle) scrollIntoViewGently(el);
    else el.scrollIntoView({ block: "start" });
  }, [ready, target, runs]);

  const asking = ask !== null && ask.runId === null ? ask.question : null;
  useEffect(() => {
    if (asking !== null) scrollIntoViewGently(askRef.current);
  }, [asking]);
  useEffect(() => {
    if (manual && ready) scrollIntoViewGently(manualRef.current);
  }, [manual, ready]);

  const reloadList = async () => {
    try {
      setDatasets(await api.datasets());
    } catch (e) {
      fail(e);
    }
  };

  /** The address follows the open dataset, so a reload or a copied link opens the same one. */
  const address = (id: string | null) => window.history.replaceState(null, "", id ? `/analysis?dataset=${id}` : "/analysis");

  /** The user chose data: a question or a model asked for before that goes on now. */
  function chosen(ds: DatasetInfo, rs: AnalysisRun[]) {
    show(ds, rs);
    address(ds.id);
    setError(null);
    setSource(null);
    setPending(null);
    window.scrollTo({ top: 0 });
    const q = asked.current.question.trim();
    if (asked.current.pending === "ask" && q.length > 1) void askAi(q, ds.id);
    else if (asked.current.pending === "manual") setManual({ from: null, key: 0 });
    else if (rs.length > 0) setTarget({ run: rs[0].id, gentle: false });
    fieldRef.current?.focus({ preventScroll: true });
  }

  async function open(id: string) {
    setError(null);
    setImported(null);
    try {
      const [ds, rs] = await Promise.all([api.dataset(id), api.runs(id)]);
      chosen(ds, rs);
    } catch (e) {
      fail(e);
    }
  }

  function created(ds: DatasetInfo) {
    setImported(
      ds.source === "siat"
        ? { testId: "siat-imported", text: t.siatImported(ds.title) }
        : ds.source === "imf"
          ? { testId: "imf-imported", text: uz.imf.imported(ds.title) }
          : { testId: "dataset-added", text: t.siatImported(ds.title) },
    );
    chosen(ds, []);
    void reloadList();
  }

  /** Back to choosing data. The dataset and its results stay stored. */
  function restart(then: Source | null = null) {
    abortRef.current?.abort();
    openId.current = null;
    reached.current = null;
    clearLastDataset();
    address(null);
    setCurrent(null);
    setImported(null);
    setRuns([]);
    setAsk(null);
    setLive({});
    setManual(null);
    setTarget(null);
    setError(null);
    setSource(then);
    window.scrollTo({ top: 0 });
  }

  async function markConfidential(ds: DatasetInfo) {
    if (!window.confirm(t.confirmConfidential)) return;
    try {
      const updated = await api.updateDataset(ds.id, { confidential: true });
      setCurrent((c) => (c?.id === ds.id ? { ...c, ...updated } : c));
      await reloadList();
    } catch (e) {
      fail(e);
    }
  }

  async function removeDataset(ds: DatasetInfo) {
    if (!window.confirm(t.confirmDelete)) return;
    try {
      await api.deleteDataset(ds.id);
      clearLastDataset(ds.id);
      if (openId.current === ds.id) restart();
      await reloadList();
    } catch (e) {
      fail(e);
    }
  }

  function addRun(run: AnalysisRun) {
    // The dataset may have been closed while the program was still computing: the run is stored with it.
    if (openId.current !== run.dataset_id) return;
    setRuns((rs) => [run, ...rs.filter((r) => r.id !== run.id)]);
    setTarget({ run: run.id, gentle: true });
  }

  async function removeRun(run: AnalysisRun) {
    try {
      await api.deleteRun(run.id);
      setRuns((rs) => rs.filter((r) => r.id !== run.id));
    } catch (e) {
      fail(e);
    }
  }

  const patchLive = (id: number, f: (l: LiveInterpretation) => LiveInterpretation) =>
    setLive((m) => ({ ...m, [id]: f(m[id] ?? blankLive) }));

  /** Events shared by "ask" and "interpret": interpretation stream of one run. */
  function onInterpretEvent(runId: number, e: AnalysisEvent) {
    if (e.type === "start") patchLive(runId, (l) => ({ ...l, provider: `${e.provider} · ${e.model}`, locality: e.locality }));
    else if (e.type === "delta") patchLive(runId, (l) => ({ ...l, text: l.text + e.text }));
    // N-3: the draft failed the check; the rewritten text replaces it (done.text is the text that was checked).
    else if (e.type === "rewrite") patchLive(runId, (l) => ({ ...l, text: "", rewriting: true }));
    else if (e.type === "done")
      patchLive(runId, (l) => ({
        ...l,
        text: e.text ?? l.text,
        check: e.check,
        streaming: false,
        rewriting: false,
        rewrite: e.rewrites
          ? { rewrites: e.rewrites, rewrite_kept: e.rewrite_kept ?? null, rewrite_error: e.rewrite_error ?? null }
          : null,
      }));
    // The run card shows a plain message; its own «Qayta sharhlash» button resends the same interpretation request.
    else if (e.type === "error")
      patchLive(runId, (l) => ({ ...l, error: failureText(failureFromEvent(e.message, !!l.text)), streaming: false }));
  }

  const streamFailure = (e: unknown, aborted: boolean, partial: boolean) =>
    failureFromError(e, { aborted, partial, stopped: uz.chat.stopped, fallback: t.loadError });

  async function interpret(run: AnalysisRun) {
    const controller = new AbortController();
    abortRef.current = controller;
    setBusy(true);
    setLive((m) => ({ ...m, [run.id]: blankLive }));
    try {
      await streamInterpret(run.id, (e) => onInterpretEvent(run.id, e), controller.signal);
    } catch (e) {
      const aborted = controller.signal.aborted;
      patchLive(run.id, (l) => ({ ...l, error: failureText(streamFailure(e, aborted, !!l.text)), streaming: false }));
    } finally {
      setBusy(false);
      abortRef.current = null;
    }
  }

  /**
   * Asks the AI about a dataset; «Qayta urinish» sends the failed question again unchanged. A failure after the run
   * was computed is retried on the run card with «Qayta sharhlash» (interpretation of the stored run only; the
   * result is not computed again).
   */
  async function askAi(q: string, datasetId: string) {
    if (busy) return;
    const controller = new AbortController();
    abortRef.current = controller;
    setBusy(true);
    setQuestion("");
    setManual(null);
    setAsk({ question: q, datasetId, plan: null, localOnly: false, error: null, done: false, runId: null });
    let runId: number | null = null;
    try {
      await streamAnalysisAsk(
        { dataset_id: datasetId, question: q },
        (e) => {
          if (e.type === "meta") setAsk((a) => a && { ...a, localOnly: e.local_only });
          else if (e.type === "plan") setAsk((a) => a && { ...a, plan: e });
          else if (e.type === "result") {
            const id = e.run.id;
            runId = id;
            setLive((m) => ({ ...m, [id]: blankLive }));
            setAsk((a) => a && { ...a, runId: id });
            addRun(e.run);
          } else if (runId !== null) onInterpretEvent(runId, e);
          else if (e.type === "error") setAsk((a) => a && { ...a, error: failureFromEvent(e.message, false) });
        },
        controller.signal,
      );
    } catch (e) {
      const aborted = controller.signal.aborted;
      const id = runId as number | null;
      if (id !== null)
        patchLive(id, (l) => ({ ...l, error: failureText(streamFailure(e, aborted, !!l.text)), streaming: false }));
      else setAsk((a) => a && { ...a, error: streamFailure(e, aborted, false) });
    } finally {
      setAsk((a) => a && { ...a, done: true });
      setBusy(false);
      abortRef.current = null;
    }
  }

  if (!user || !ready) return <PageState failed={failed} />;

  const labels = columnLabels(current);
  const examples = current && runs.length === 0 && !ask ? analysisExamples(current.columns) : [];
  const ordered = [...runs].reverse();
  const older = allRuns || (focusRun !== null && ordered.findIndex((r) => r.id === focusRun) < ordered.length - RUNS_SHOWN);
  const shownRuns = older ? ordered : ordered.slice(-RUNS_SHOWN);
  const newest = target?.gentle ? target.run : null;
  const listed = allListed ? datasets : datasets.slice(0, LISTED);

  const errorLine = error && (
    <p className="error" role="alert">
      {error}
    </p>
  );

  const composer = (
    <>
      <PromptBox
        value={question}
        onChange={(v) => {
          setQuestion(v);
          if (pending === "ask") setPending(null);
        }}
        onSubmit={() => (current ? void askAi(question.trim(), current.id) : setPending("ask"))}
        placeholder={current ? t.titleChosen : t.askPlaceholder}
        label={t.askLabel}
        busy={busy}
        onStop={() => abortRef.current?.abort()}
        blocked={question.trim().length < 2}
        sendLabel={t.ask}
        fieldRef={fieldRef}
        testId="analysis-ask-input"
        sendTestId="analysis-ask-submit"
        above={
          current && (
            <span className="data-chip" data-testid="dataset-chip">
              <IconTable size={15} />
              <span>{current.title}</span>
              <button type="button" onClick={() => restart()} aria-label={t.changeDataset} title={t.changeDataset} data-testid="dataset-change">
                <IconClose size={14} />
              </button>
            </span>
          )
        }
        tools={
          <>
            <button
              type="button"
              className="prompt-icon"
              aria-label={t.otherData}
              title={t.otherData}
              aria-expanded={!current && source === "upload"}
              onClick={() => (current ? restart("upload") : setSource((s) => (s === "upload" ? null : "upload")))}
              data-testid="dataset-add"
            >
              <IconPlus size={20} />
            </button>
            <button
              type="button"
              className="ghost"
              aria-expanded={manual !== null}
              onClick={() => {
                if (!current) setPending("manual");
                else setManual((m) => (m ? null : { from: null, key: 0 }));
              }}
              data-testid="manual-open"
            >
              <IconSliders size={16} />
              {t.manualTitle}
            </button>
          </>
        }
      />
      {current ? (
        <p className="dock-note">{t.computedNote}</p>
      ) : (
        <p className="pending-note" role="status" data-testid="pending-note">
          {pending === "ask" ? t.pendingAsk : pending === "manual" ? t.pendingManual : ""}
        </p>
      )}
    </>
  );

  const result = current && (
    <>
      <DatasetView
        key={current.id}
        ds={current}
        menu={<DatasetMenu ds={current} onConfidential={(d) => void markConfidential(d)} onDelete={(d) => void removeDataset(d)} />}
      />
      {imported && (
        <p className="sr-only" role="status" data-testid={imported.testId}>
          {imported.text}
        </p>
      )}
      {errorLine}
      {examples.length > 0 && !manual && (
        <div className="chips start-chips" role="group" aria-label={uz.forms.examplesLabel} data-testid="analysis-examples">
          {examples.map((text) => (
            <button
              key={text}
              type="button"
              className="chip-start"
              onClick={() => {
                setQuestion(text);
                fieldRef.current?.focus();
              }}
            >
              <IconSparkle size={14} />
              {text}
            </button>
          ))}
        </div>
      )}
      {shownRuns.length < ordered.length && (
        <button type="button" className="ghost older-runs" onClick={() => setAllRuns(true)} data-testid="older-runs">
          {t.olderRuns(ordered.length - shownRuns.length)}
        </button>
      )}
      {shownRuns.length > 0 && (
        <section className="runs" aria-label={t.runs}>
          {shownRuns.map((r) => (
            <div key={r.id} className="turn" data-new={r.id === newest && !manual}>
              <RunCard
                run={r}
                labels={labels}
                live={live[r.id]}
                plan={
                  ask?.runId === r.id && (
                    <>
                      {ask.localOnly && <PrivacyNotice>{t.localOnly}</PrivacyNotice>}
                      {ask.plan && <PlanLine plan={ask.plan} />}
                    </>
                  )
                }
                busy={busy}
                focused={r.id === focusRun}
                onInterpret={(run) => void interpret(run)}
                onDelete={(run) => void removeRun(run)}
                onEdit={(run) => setManual({ from: run, key: run.id })}
              />
            </div>
          ))}
        </section>
      )}
      {ask && ask.runId === null && (
        <div ref={askRef} className="turn ask-turn" data-new="true" data-testid="ask-state">
          <p className="asked">{ask.question}</p>
          {ask.localOnly && <PrivacyNotice>{t.localOnly}</PrivacyNotice>}
          {ask.plan && <PlanLine plan={ask.plan} />}
          {!ask.error && !ask.done && <StreamingDots label={t.working} />}
          {ask.error && (
            <RetryError
              failure={ask.error}
              onRetry={() => void askAi(ask.question, ask.datasetId)}
              disabled={busy}
              testId="ask-error"
            />
          )}
        </div>
      )}
      {manual && (
        <section ref={manualRef} className="manual" aria-labelledby="manual-title">
          <div className="manual-head">
            <h2 id="manual-title" className="block-title">
              {t.manualTitle}
            </h2>
            <button type="button" className="prompt-icon" onClick={() => setManual(null)} aria-label={t.manualClose} title={t.manualClose}>
              <IconClose size={18} />
            </button>
          </div>
          <ToolForm key={`${current.id}-${manual.key}`} dataset={current} onRun={addRun} initial={manual.from} />
        </section>
      )}
    </>
  );

  return (
    <ToolPage
      title={current ? t.titleChosen : t.title}
      started={current !== null}
      composer={composer}
      result={result}
      onRestart={() => restart()}
    >
      <ul className="tiles data-tiles" aria-label={t.tilesLabel}>
        {SOURCES.map(({ id, icon }) => (
          <li key={id}>
            <button
              type="button"
              className="tile"
              aria-expanded={source === id}
              aria-controls={`source-${id}`}
              onClick={() => setSource((s) => (s === id ? null : id))}
              data-testid={`source-${id}`}
            >
              {icon}
              <strong>{t.tiles[id].name}</strong>
              <span>{t.tiles[id].note}</span>
            </button>
          </li>
        ))}
      </ul>
      {/* All four stay in the page, so half-filled choices are kept while another one is looked at. */}
      {SOURCES.map(({ id, testId }) => (
        <section key={id} id={`source-${id}`} className="data-panel" aria-label={t.tiles[id].name} hidden={source !== id} data-testid={testId}>
          {id === "upload" && <UploadDataset onCreated={created} />}
          {id === "siat" && <SiatImport onCreated={created} />}
          {id === "worldbank" && <WorldBankImport onCreated={created} />}
          {id === "imf" && <ImfImport onCreated={created} />}
        </section>
      ))}
      {errorLine}
      {datasets.length > 0 && (
        <section aria-labelledby="recent-title">
          <h2 id="recent-title" className="block-title">
            {t.recent}
          </h2>
          <ul className="item-list">
            {listed.map((d) => (
              <li key={d.id} className="item-row" data-testid="dataset">
                <button type="button" className="item-main item-open" onClick={() => void open(d.id)} data-testid="dataset-open">
                  <span className="item-title">{d.title}</span>
                  <span className="item-sub">{datasetLine(d)}</span>
                </button>
                <ConfidentialBadge ds={d} />
                <div className="item-actions">
                  <DatasetMenu ds={d} onConfidential={(x) => void markConfidential(x)} onDelete={(x) => void removeDataset(x)} />
                </div>
              </li>
            ))}
          </ul>
          {listed.length < datasets.length && (
            <button type="button" className="ghost" onClick={() => setAllListed(true)} data-testid="datasets-more">
              {t.showMore(datasets.length - listed.length)}
            </button>
          )}
        </section>
      )}
    </ToolPage>
  );
}
