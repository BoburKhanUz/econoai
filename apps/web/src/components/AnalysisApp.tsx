"use client";

import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";

import { SiatImport, UploadDataset, WorldBankImport } from "@/components/analysis/DataSources";
import { ImfImport } from "@/components/analysis/ImfImport";
import { formatValue, RunCard, type LiveInterpretation } from "@/components/analysis/RunCard";
import { ToolForm } from "@/components/analysis/ToolForm";
import { AppNav, PageState, useRequireUser } from "@/components/AppNav";
import { AiMark, PrivacyNotice, StreamingDots } from "@/components/ui/ai";
import { InputAids } from "@/components/ui/ExampleChips";
import { IconLock, IconSparkle } from "@/components/ui/icons";
import { RetryError } from "@/components/ui/RetryError";
import { uz } from "@/i18n/uz";
import { api, ApiError, type AnalysisRun, type DatasetInfo } from "@/lib/api";
import { analysisExamples } from "@/lib/analysisExamples";
import { columnLabels } from "@/lib/columnLabels";
import { streamAnalysisAsk, streamInterpret, type AnalysisEvent } from "@/lib/analysisStream";
import { clearLastDataset, getLastDataset, pickInitialDataset, setLastDataset } from "@/lib/lastDataset";
import { useRememberedOpen } from "@/lib/rememberedOpen";
import { scrollIntoViewGently } from "@/lib/scroll";
import { failureFromError, failureFromEvent, failureText, type StreamFailure } from "@/lib/streamFailure";
import { submitOnModEnter } from "@/lib/submitShortcut";

const t = uz.analysis;

type AskState = {
  question: string;
  /** Dataset the question was asked about: «Qayta urinish» resends exactly this request. */
  datasetId: string;
  plan: Extract<AnalysisEvent, { type: "plan" }> | null;
  localOnly: boolean;
  error: StreamFailure | null;
  done: boolean;
};

/** Remembers only that the user closed (or reopened) the SIAT block; open by default. */
const SIAT_OPEN_KEY = "econoai.analysis.siatOpen";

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

type WbProvenance = {
  source?: string;
  retrieved_at?: string;
  license?: string;
  cached?: boolean;
  endpoints?: string[];
  request_urls?: string[];
  indicators?: Record<string, string>;
};

/**
 * SIAT provenance (CC BY 4.0): an uploaded workbook that declares SIAT in a «Manba» sheet (R-5,
 * datasets/declared_source.py: `declared_in`), or an import through the SIAT connector (ADR-019: `via: "siat_api"`,
 * `request_urls`, `cached`, `stale`).
 */
type SiatProvenance = {
  source: "siat";
  via?: string;
  declared_in?: string;
  request_urls?: string[];
  cached?: boolean;
  stale?: boolean;
  publisher?: string;
  title?: string;
  url?: string;
  license?: string;
  license_url?: string;
  retrieved_at?: string;
  indicators?: Record<string, string>;
  pages?: string[];
  prepared_note?: string;
};

function ExternalLink({ href, children }: { href: string; children: ReactNode }) {
  return (
    <a href={href} target="_blank" rel="noreferrer noopener">
      {children}
    </a>
  );
}

function Indicators({ items }: { items: Record<string, string> | undefined }) {
  const list = Object.entries(items ?? {});
  if (list.length === 0) return null;
  return (
    <p className="muted small">
      {t.indicatorNames}:{" "}
      {list.map(([code, name], i) => (
        <span key={code}>
          {i > 0 && "; "}
          <code>{code}</code>
          {name ? ` — ${name}` : ""}
        </span>
      ))}
    </p>
  );
}

function UrlList({ urls, summary }: { urls: string[]; summary: string }) {
  if (urls.length === 0) return null;
  return (
    <details className="small">
      <summary>{summary}</summary>
      <ul className="notes request-urls">
        {urls.map((u) => (
          <li key={u}>
            <ExternalLink href={u}>{u}</ExternalLink>
          </li>
        ))}
      </ul>
    </details>
  );
}

function SiatSource({ p }: { p: SiatProvenance }) {
  const pages = p.pages ?? [];
  const viaApi = p.via === "siat_api";
  return (
    <div data-testid="provenance" data-source="siat" data-via={p.via ?? "upload"}>
      <p className="muted small">
        {t.provenance}: {p.publisher}, {p.url ? <ExternalLink href={p.url}>{p.title}</ExternalLink> : p.title}
        {p.retrieved_at ? ` · ${t.retrieved} ${p.retrieved_at.slice(0, 10)}` : ""} · {t.license}{" "}
        {p.license_url ? <ExternalLink href={p.license_url}>{p.license}</ExternalLink> : p.license}
        {viaApi ? ` · ${t.siatViaApi}` : p.declared_in ? ` · ${t.siatDeclaredIn(p.declared_in)}` : ""}
        {viaApi && p.cached ? ` · ${t.cached}` : ""}
      </p>
      {viaApi && p.stale && (
        <p className="warning small" data-testid="provenance-stale">
          {t.siatStaleImport}
        </p>
      )}
      <Indicators items={p.indicators} />
      {p.prepared_note && (
        <p className="muted small">
          {t.siatNote}: {p.prepared_note}
        </p>
      )}
      <UrlList urls={pages} summary={t.siatPages(pages.length)} />
      {viaApi && <UrlList urls={p.request_urls ?? []} summary={t.requestUrls((p.request_urls ?? []).length)} />}
    </div>
  );
}

/** IMF WEO provenance (ADR-021): source, database link, terms, retrieval date, projection years, request URLs. */
type ImfProvenance = {
  source: "imf";
  publisher?: string;
  title?: string;
  url?: string;
  license_url?: string;
  retrieved_at?: string;
  cached?: boolean;
  stale?: boolean;
  indicators?: Record<string, string>;
  request_urls?: string[];
  include_projections?: boolean;
  indicator_meta?: Record<string, { projection_years_included?: Record<string, string> }>;
};

function ImfSource({ p }: { p: ImfProvenance }) {
  const ti = uz.imf;
  const urls = p.request_urls ?? [];
  const projected = Object.entries(p.indicator_meta ?? {})
    .filter(([, m]) => m && Object.keys(m.projection_years_included ?? {}).length > 0)
    .map(([code, m]) => `${code} — ${Object.entries(m.projection_years_included ?? {}).map(([c, y]) => `${c}: ${y}`).join(", ")}`);
  return (
    <div data-testid="provenance" data-source="imf">
      <p className="muted small">
        {t.provenance}: {p.publisher}, {p.url ? <ExternalLink href={p.url}>{p.title}</ExternalLink> : p.title}
        {p.retrieved_at ? ` · ${t.retrieved} ${p.retrieved_at.slice(0, 10)}` : ""}
        {p.license_url ? (
          <>
            {" · "}
            <ExternalLink href={p.license_url}>{ti.terms}</ExternalLink>
          </>
        ) : null}
        {` · ${ti.viaApi}`}
        {p.cached ? ` · ${t.cached}` : ""}
      </p>
      {p.stale && (
        <p className="warning small" data-testid="provenance-stale">
          {ti.staleImport}
        </p>
      )}
      <p className={projected.length ? "warning small" : "muted small"} data-testid="provenance-projections">
        {projected.length ? ti.projectionsIncluded(projected.join("; ")) : ti.projectionsExcluded}
      </p>
      <Indicators items={p.indicators} />
      <UrlList urls={urls} summary={t.requestUrls(urls.length)} />
    </div>
  );
}

/** Badge text of a dataset source; the IMF label lives in its own i18n block. */
const sourceLabel = (source: string) => t.sources[source] ?? (source === "imf" ? uz.imf.sourceLabel : source);

function Provenance({ ds }: { ds: DatasetInfo }) {
  if (ds.provenance?.source === "siat") return <SiatSource p={ds.provenance as SiatProvenance} />;
  if (ds.provenance?.source === "imf") return <ImfSource p={ds.provenance as ImfProvenance} />;
  const p = ds.provenance as WbProvenance | null;
  if (!p || ds.source !== "worldbank") return null;
  const urls = p.request_urls ?? [];
  return (
    <div data-testid="provenance">
      <p className="muted small">
        {t.provenance}: World Bank WDI ({(p.endpoints ?? []).join(", ")}) · {t.retrieved} {p.retrieved_at?.slice(0, 10)} · {t.license}{" "}
        {p.license}
        {p.cached ? ` · ${t.cached}` : ""}
      </p>
      <Indicators items={p.indicators} />
      <UrlList urls={urls} summary={t.requestUrls(urls.length)} />
    </div>
  );
}

function DatasetDetail({ ds }: { ds: DatasetInfo }) {
  return (
    <section className="card" data-testid="dataset-detail">
      <h2>{ds.title}</h2>
      <p className="muted small">
        {[sourceLabel(ds.source), t.rows(ds.rows), t.cols(ds.columns.length), ds.sheet].filter(Boolean).join(" · ")}
      </p>
      <Provenance ds={ds} />
      {ds.report.length > 0 && (
        <details open>
          <summary>{t.report}</summary>
          <ul className="notes" data-testid="report">
            {ds.report.map((line, i) => (
              <li key={i}>{line}</li>
            ))}
          </ul>
        </details>
      )}
      <details>
        <summary>{t.columns}</summary>
        <div className="table-wrap">
          <table className="data-table">
            <thead>
              <tr>
                <th scope="col">{t.colName}</th>
                <th scope="col">{t.colOriginal}</th>
                <th scope="col">{t.colType}</th>
                <th scope="col">{t.colMissing}</th>
                <th scope="col">{t.colInvalid}</th>
                <th scope="col">{t.colNote}</th>
              </tr>
            </thead>
            <tbody>
              {ds.columns.map((c) => (
                <tr key={c.name}>
                  <td>{c.name}</td>
                  <td>{c.original}</td>
                  <td>{t.types[c.type] ?? c.type}</td>
                  <td className="num">{c.missing}</td>
                  <td className="num">{c.invalid ?? "—"}</td>
                  <td>{c.note ?? ""}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </details>
      {ds.preview && ds.preview.length > 0 && (
        <details open>
          <summary>{t.preview(ds.preview.length)}</summary>
          <div className="table-wrap">
            <table className="data-table" data-testid="preview">
              <thead>
                <tr>
                  {ds.columns.map((c) => (
                    <th key={c.name} scope="col">
                      {c.name}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {ds.preview.map((row, i) => (
                  <tr key={i}>
                    {row.map((v, j) => (
                      <td key={j} className={typeof v === "number" ? "num" : undefined}>
                        {formatValue(v)}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </details>
      )}
    </section>
  );
}

export function AnalysisApp() {
  const { user, failed } = useRequireUser();
  const [datasets, setDatasets] = useState<DatasetInfo[]>([]);
  const [current, setCurrent] = useState<DatasetInfo | null>(null);
  const [runs, setRuns] = useState<AnalysisRun[]>([]);
  const [live, setLive] = useState<Record<number, LiveInterpretation>>({});
  const [error, setError] = useState<string | null>(null);
  const [question, setQuestion] = useState("");
  const [ask, setAsk] = useState<AskState | null>(null);
  const [busy, setBusy] = useState(false);
  const [listLoaded, setListLoaded] = useState(false);
  const abortRef = useRef<AbortController | null>(null);
  const askRef = useRef<HTMLTextAreaElement | null>(null);
  /** Set once the user opens or creates a dataset: the automatic reopen on page load must not override it. */
  const userPicked = useRef(false);
  // SIAT is the main source for this audience and its block is short until a search: open unless the user closed it.
  const [siatOpen, setSiatOpen] = useRememberedOpen(SIAT_OPEN_KEY, true);

  const fail = (e: unknown) => setError(e instanceof ApiError ? e.message : t.loadError);

  const reloadList = useCallback(async () => {
    try {
      setDatasets(await api.datasets());
    } catch (e) {
      fail(e);
    }
  }, []);

  // UX-1: without a ?dataset= link, reopen the dataset this browser opened last (or the only one there is).
  useEffect(() => {
    if (!user) return;
    let ignore = false;
    const linked = new URLSearchParams(window.location.search).get("dataset");
    api
      .datasets()
      .then(async (d) => {
        if (ignore) return;
        setDatasets(d);
        setListLoaded(true);
        const pick = linked ? null : pickInitialDataset(d.map((x) => x.id), getLastDataset());
        if (!pick || userPicked.current) return;
        const [ds, rs] = await Promise.all([api.dataset(pick), api.runs(pick)]);
        if (ignore || userPicked.current) return;
        setCurrent(ds);
        setRuns(rs);
      })
      .catch((e) => !ignore && fail(e));
    return () => {
      ignore = true;
    };
  }, [user]);

  const currentId = current?.id ?? null;
  useEffect(() => {
    if (currentId) setLastDataset(currentId);
  }, [currentId]);

  // Deep link from other pages (e.g. a hypothesis test on /research): /analysis?dataset=<id>#run-<n>.
  const [focusRun, setFocusRun] = useState<number | null>(null);
  const scrolledTo = useRef<number | null>(null);
  useEffect(() => {
    if (!user) return;
    const id = new URLSearchParams(window.location.search).get("dataset");
    if (!id) return;
    const run = /^#run-(\d+)$/.exec(window.location.hash);
    let ignore = false;
    Promise.all([api.dataset(id), api.runs(id)])
      .then(([ds, rs]) => {
        if (ignore) return;
        setCurrent(ds);
        setRuns(rs);
        if (run) setFocusRun(Number(run[1]));
      })
      .catch((e) => !ignore && fail(e));
    return () => {
      ignore = true;
    };
  }, [user]);
  useEffect(() => {
    if (focusRun !== null && scrolledTo.current !== focusRun && runs.some((r) => r.id === focusRun)) {
      scrolledTo.current = focusRun;
      document.getElementById(`run-${focusRun}`)?.scrollIntoView({ block: "start" });
    }
  }, [focusRun, runs]);

  // UX-1: a new run (manual tool or AI assistant) is scrolled into view, so its result is seen at once.
  const [newRun, setNewRun] = useState<number | null>(null);
  useEffect(() => {
    if (newRun === null || !runs.some((r) => r.id === newRun)) return;
    scrollIntoViewGently(document.getElementById(`run-${newRun}`));
  }, [newRun, runs]);

  function addRun(run: AnalysisRun) {
    setRuns((rs) => [run, ...rs.filter((r) => r.id !== run.id)]);
    setNewRun(run.id);
  }

  async function open(id: string) {
    userPicked.current = true;
    setError(null);
    setAsk(null);
    setLive({});
    try {
      const [ds, rs] = await Promise.all([api.dataset(id), api.runs(id)]);
      setCurrent(ds);
      setRuns(rs);
    } catch (e) {
      fail(e);
    }
  }

  async function created(ds: DatasetInfo) {
    userPicked.current = true;
    await reloadList();
    setCurrent(ds);
    setRuns([]);
    setAsk(null);
    setLive({});
  }

  async function markConfidential(ds: DatasetInfo) {
    if (!window.confirm(t.confirmConfidential)) return;
    try {
      const updated = await api.updateDataset(ds.id, { confidential: true });
      await reloadList();
      if (current?.id === ds.id) setCurrent({ ...current, ...updated });
    } catch (e) {
      fail(e);
    }
  }

  async function removeDataset(ds: DatasetInfo) {
    if (!window.confirm(t.confirmDelete)) return;
    try {
      await api.deleteDataset(ds.id);
      clearLastDataset(ds.id);
      if (current?.id === ds.id) {
        setCurrent(null);
        setRuns([]);
      }
      await reloadList();
    } catch (e) {
      fail(e);
    }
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
   * AI assistant; with `retry` the failed question is sent again unchanged (same dataset and text, even if the
   * input was edited). A failure after the run was computed is retried on the run card with «Qayta sharhlash»
   * (interpretation of the stored run only; the result is not computed again).
   */
  async function askAi(retry = false) {
    const last = retry ? ask : null;
    const q = last ? last.question : question.trim();
    const datasetId = last ? last.datasetId : current?.id;
    if (!datasetId || busy || q.length < 2) return;
    const controller = new AbortController();
    abortRef.current = controller;
    setBusy(true);
    setAsk({ question: q, datasetId, plan: null, localOnly: false, error: null, done: false });
    let runId: number | null = null;
    try {
      await streamAnalysisAsk(
        { dataset_id: datasetId, question: q },
        (e) => {
          if (e.type === "meta") setAsk((a) => a && { ...a, localOnly: e.local_only });
          else if (e.type === "plan") setAsk((a) => a && { ...a, plan: e });
          else if (e.type === "result") {
            runId = e.run.id;
            addRun(e.run);
            setLive((m) => ({ ...m, [e.run.id]: blankLive }));
          } else if (runId !== null) onInterpretEvent(runId, e);
          else if (e.type === "error") setAsk((a) => a && { ...a, error: failureFromEvent(e.message, false) });
        },
        controller.signal,
      );
      if (!retry) setQuestion("");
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

  if (!user) return <PageState failed={failed} />;

  const examples = current ? analysisExamples(current.columns) : [];
  const labels = columnLabels(current);

  return (
    <>
      <AppNav user={user} />
      <main className="container wide">
        <header className="page-header">
          <p className="eyebrow">
            <span className="module-letter">B</span>
            {uz.shell.moduleB}
          </p>
          <h1>{t.title}</h1>
          <p className="muted">{t.intro}</p>
        </header>

        <section className="card">
          <h2>{t.datasets}</h2>
          <UploadDataset onCreated={(d) => void created(d)} />
          {error && (
            <p className="error" role="alert">
              {error}
            </p>
          )}
          {datasets.length === 0 ? (
            <p className="muted">{t.empty}</p>
          ) : (
            <ul className="doc-list">
              {datasets.map((d) => (
                <li key={d.id} data-testid="dataset" className={current?.id === d.id ? "active" : undefined}>
                  <div>
                    <strong>{d.title}</strong> <span className="badge">{sourceLabel(d.source)}</span>{" "}
                    {d.confidential && (
                      <span className="badge badge-local" title={d.confidential_reason ? t.confidentialReasons[d.confidential_reason] : undefined}>
                        <IconLock size={12} />
                        {t.confidentialBadge}
                      </span>
                    )}
                    <div className="muted small">{[t.rows(d.rows), t.cols(d.columns.length), d.filename].filter(Boolean).join(" · ")}</div>
                  </div>
                  <div className="chat-actions">
                    <button
                      type="button"
                      className="small-button"
                      onClick={() => void open(d.id)}
                      disabled={current?.id === d.id}
                      data-testid="dataset-open"
                    >
                      {current?.id === d.id ? t.selected : t.select}
                    </button>
                    {!d.confidential && (
                      <button type="button" className="secondary small-button" onClick={() => void markConfidential(d)}>
                        {t.markConfidential}
                      </button>
                    )}
                    <button type="button" className="secondary danger small-button" onClick={() => void removeDataset(d)}>
                      {t.delete}
                    </button>
                  </div>
                </li>
              ))}
            </ul>
          )}
          <details
            className="wb-details siat-details"
            open={siatOpen}
            onToggle={(e) => setSiatOpen(e.currentTarget.open)}
            data-testid="siat-details"
          >
            <summary>{t.siatTitle}</summary>
            <SiatImport onCreated={(d) => void created(d)} />
          </details>
          <details className="wb-details" data-testid="imf-details">
            <summary>{uz.imf.title}</summary>
            <ImfImport onCreated={(d) => void created(d)} />
          </details>
          {/* UX-1: the import form is long; it starts open only for a user without any dataset. */}
          <details className="wb-details" open={listLoaded && datasets.length === 0} data-testid="wb-details">
            <summary>{t.wbTitle}</summary>
            <WorldBankImport onCreated={(d) => void created(d)} />
          </details>
        </section>

        {current && (
          <>
            <DatasetDetail ds={current} />

            <section className="card">
              <h2 className="ai-head">
                <AiMark />
                {t.askTitle}
              </h2>
              <p className="muted small">{t.askIntro}</p>
              <form
                className="composer"
                onSubmit={(e) => {
                  e.preventDefault();
                  void askAi();
                }}
              >
                <textarea
                  ref={askRef}
                  value={question}
                  onChange={(e) => setQuestion(e.target.value)}
                  onKeyDown={submitOnModEnter}
                  placeholder={t.askPlaceholder}
                  aria-label={t.askTitle}
                  aria-describedby="analysis-ask-hint"
                  rows={2}
                  maxLength={2000}
                  data-testid="analysis-ask-input"
                />
                {busy ? (
                  <button type="button" className="secondary" onClick={() => abortRef.current?.abort()}>
                    {t.stop}
                  </button>
                ) : (
                  <button type="submit" className="ai-action" disabled={question.trim().length < 2} data-testid="analysis-ask-submit">
                    <IconSparkle size={15} />
                    {t.ask}
                  </button>
                )}
              </form>
              <InputAids
                hintId="analysis-ask-hint"
                examples={examples}
                disabled={busy}
                onPick={(text) => {
                  setQuestion(text);
                  askRef.current?.focus();
                }}
                testId="analysis-examples"
              />
              {ask && (
                <div className="ask-state" data-testid="ask-state">
                  <p className="msg-who">«{ask.question}»</p>
                  {ask.localOnly && <PrivacyNotice>{t.localOnly}</PrivacyNotice>}
                  {!ask.plan && !ask.error && !ask.done && <StreamingDots label={t.working} />}
                  {ask.plan?.tool && (
                    <p className="small plan" data-testid="plan">
                      <strong>{ask.plan.source === "llm" ? t.planLabel : t.planUser}:</strong> {t.tools[ask.plan.tool]}
                      {ask.plan.provider && <span className="muted"> · {ask.plan.provider} · {ask.plan.model}</span>}
                      {(ask.plan.column_corrections ?? []).map((c) => (
                        <span key={c} className="badge">
                          {t.corrected}: {c}
                        </span>
                      ))}
                      {(ask.plan.adjustments ?? []).map((a) => (
                        <span key={a} className="badge" data-testid="plan-adjustment">
                          {t.adjusted}: {a}
                        </span>
                      ))}
                    </p>
                  )}
                  {ask.plan && !ask.plan.tool && ask.plan.reason && (
                    <p className="small plan" data-testid="plan-no-tool">
                      <strong>{t.planNoTool}:</strong> {ask.plan.reason}
                      {ask.plan.provider && <span className="muted"> · {ask.plan.provider} · {ask.plan.model}</span>}
                    </p>
                  )}
                  {ask.error && (
                    <RetryError failure={ask.error} onRetry={() => void askAi(true)} disabled={busy} testId="ask-error" />
                  )}
                </div>
              )}
            </section>

            <section className="card">
              <h2>{t.manualTitle}</h2>
              <p className="muted small">{t.manualIntro}</p>
              <ToolForm key={current.id} dataset={current} onRun={addRun} />
            </section>

            <section className="card">
              <h2>{t.runs}</h2>
              {runs.length === 0 ? (
                <p className="muted">{t.noRuns}</p>
              ) : (
                <div className="runs">
                  {runs.map((r) => (
                    <RunCard key={r.id} run={r} labels={labels} live={live[r.id]} busy={busy} focused={r.id === focusRun} onInterpret={(run) => void interpret(run)} onDelete={(run) => void removeRun(run)} />
                  ))}
                </div>
              )}
            </section>
          </>
        )}
      </main>
    </>
  );
}
