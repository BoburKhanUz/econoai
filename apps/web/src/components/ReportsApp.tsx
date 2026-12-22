"use client";

import { useEffect, useMemo, useRef, useState } from "react";

import { AppNav, PageState, useRequireUser } from "@/components/AppNav";
import { CheckSummary } from "@/components/CheckSummary";
import { Highlighted } from "@/components/analysis/RunCard";
import { AiMark, Caret, ModelLine, PrivacyNotice, StreamingDots } from "@/components/ui/ai";
import { IconSparkle } from "@/components/ui/icons";
import { RetryError } from "@/components/ui/RetryError";
import { uz } from "@/i18n/uz";
import {
  api,
  ApiError,
  type AnalysisRun,
  type CitationStyle,
  type DatasetInfo,
  type ReportSection,
  type ReviewCheck,
  type SavedWork,
} from "@/lib/api";
import { deepApi, type DeepRunSummary } from "@/lib/deepResearch";
import { streamReview, type ReviewEvent } from "@/lib/reviewStream";
import { failureFromError, failureFromEvent, type StreamFailure } from "@/lib/streamFailure";

const t = uz.reports;
const STORAGE_KEY = "econoai.report.v1";
/** /reports?research=<run id> (from the deep research tab) adds that run as a section. */
const RUN_ID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

type Saved = {
  title: string;
  author: string;
  style: CitationStyle;
  sections: ReportSection[];
  includeSoftware: boolean;
  selected: string[];
};

type ReviewState = {
  running: boolean;
  text: string;
  sources: Extract<ReviewEvent, { type: "meta" }>["sources"];
  localOnly: boolean;
  model: string | null;
  locality: "local" | "cloud" | null;
  check: ReviewCheck | null;
  error: StreamFailure | null;
  workIds: string[];
  topic: string;
};

const EMPTY_REVIEW: ReviewState = {
  running: false,
  text: "",
  sources: [],
  localOnly: false,
  model: null,
  locality: null,
  check: null,
  error: null,
  workIds: [],
  topic: "",
};

function loadSaved(): Saved | null {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    return raw ? (JSON.parse(raw) as Saved) : null;
  } catch {
    return null;
  }
}

function Formatted({ segments }: { segments: [string, boolean][] }) {
  return (
    <>
      {segments.map(([text, italic], i) => (italic ? <em key={i}>{text}</em> : <span key={i}>{text}</span>))}
    </>
  );
}

export function ReportsApp() {
  const { user, failed } = useRequireUser();
  const [style, setStyle] = useState<CitationStyle>("apa");
  const [items, setItems] = useState<SavedWork[]>([]);
  const [selected, setSelected] = useState<string[]>([]);
  const [doi, setDoi] = useState("");
  const [libBusy, setLibBusy] = useState(false);
  const [libNote, setLibNote] = useState<string | null>(null);
  const [libError, setLibError] = useState<string | null>(null);

  const [topic, setTopic] = useState("");
  const [review, setReview] = useState<ReviewState>(EMPTY_REVIEW);
  const abort = useRef<AbortController | null>(null);

  const [title, setTitle] = useState("");
  const [author, setAuthor] = useState("");
  const [sections, setSections] = useState<ReportSection[]>([]);
  const [includeSoftware, setIncludeSoftware] = useState(true);
  const [runs, setRuns] = useState<AnalysisRun[]>([]);
  const [datasets, setDatasets] = useState<Record<string, DatasetInfo>>({});
  const [runChoice, setRunChoice] = useState("");
  const [downloading, setDownloading] = useState(false);
  const [reportError, setReportError] = useState<string | null>(null);
  const [restored, setRestored] = useState(false);
  const [deepRuns, setDeepRuns] = useState<Record<string, DeepRunSummary> | null>(null);
  const [builderNote, setBuilderNote] = useState<string | null>(null);

  // Restore the builder from localStorage once, then keep it saved.
  useEffect(() => {
    const s = loadSaved();
    let restoredSections: ReportSection[] = s && Array.isArray(s.sections) ? s.sections : [];
    if (s) {
      setTitle(s.title ?? "");
      setAuthor(s.author ?? "");
      setStyle(s.style ?? "apa");
      setIncludeSoftware(s.includeSoftware ?? true);
      setSelected(Array.isArray(s.selected) ? s.selected : []);
    }
    const researchId = new URLSearchParams(window.location.search).get("research");
    if (researchId !== null) {
      if (RUN_ID.test(researchId)) {
        if (!restoredSections.some((x) => x.kind === "research" && x.run_id === researchId)) {
          restoredSections = [...restoredSections, { kind: "research", run_id: researchId, heading: "" }];
          // Persist now: the param is removed below, so a re-run of this effect must find the section stored.
          const base: Saved = s ?? { title: "", author: "", style: "apa", sections: [], includeSoftware: true, selected: [] };
          localStorage.setItem(STORAGE_KEY, JSON.stringify({ ...base, sections: restoredSections }));
        }
        setBuilderNote(t.researchAdded);
      }
      window.history.replaceState(null, "", window.location.pathname);
    }
    setSections(restoredSections);
    setRestored(true);
  }, []);
  useEffect(() => {
    if (!restored) return;
    const s: Saved = { title, author, style, sections, includeSoftware, selected };
    localStorage.setItem(STORAGE_KEY, JSON.stringify(s));
  }, [restored, title, author, style, sections, includeSoftware, selected]);

  useEffect(() => {
    if (!user || !restored) return;
    api
      .library(style)
      .then((lib) => {
        setItems(lib.items);
        const ids = new Set(lib.items.map((i) => i.id));
        setSelected((sel) => sel.filter((id) => ids.has(id)));
      })
      .catch(() => setLibError(t.loadError));
  }, [user, style, restored]);

  useEffect(() => {
    if (!user) return;
    api.allRuns().then(setRuns).catch(() => setRuns([]));
    api
      .datasets()
      .then((ds) => setDatasets(Object.fromEntries(ds.map((d) => [d.id, d]))))
      .catch(() => setDatasets({}));
    deepApi
      .list()
      .then((rs) => setDeepRuns(Object.fromEntries(rs.map((r) => [r.id, r]))))
      .catch(() => setDeepRuns(null));
  }, [user]);

  useEffect(() => () => abort.current?.abort(), []);

  const runLabel = useMemo(() => {
    const m: Record<number, string> = {};
    for (const r of runs) {
      const ds = datasets[r.dataset_id]?.title ?? "";
      m[r.id] = `${t.runLabel(r.id, uz.analysis.tools[r.tool] ?? r.tool, r.created_at.slice(0, 10))}${ds ? ` · ${ds}` : ""}`;
    }
    return m;
  }, [runs, datasets]);

  function toggle(id: string) {
    setSelected((sel) => (sel.includes(id) ? sel.filter((x) => x !== id) : [...sel, id]));
  }

  async function addDoi() {
    setLibBusy(true);
    setLibError(null);
    setLibNote(null);
    try {
      const saved = await api.saveDoi(doi.trim(), style);
      if (saved.created) {
        setItems((xs) => [saved, ...xs]);
        setDoi("");
      } else {
        setLibNote(t.already);
      }
    } catch (e) {
      setLibError(e instanceof ApiError ? e.message : t.loadError);
    } finally {
      setLibBusy(false);
    }
  }

  async function remove(id: string) {
    try {
      await api.deleteSaved(id);
      setItems((xs) => xs.filter((x) => x.id !== id));
      setSelected((sel) => sel.filter((x) => x !== id));
    } catch (e) {
      setLibError(e instanceof ApiError ? e.message : t.loadError);
    }
  }

  /** With `retry` the failed review is requested again with the same works and topic (kept in the state). */
  async function runReview(retry = false) {
    const workIds = retry ? review.workIds : items.filter((i) => selected.includes(i.id)).map((i) => i.id);
    const reviewTopic = retry ? review.topic : topic.trim();
    abort.current?.abort();
    const ctrl = new AbortController();
    abort.current = ctrl;
    setReview({ ...EMPTY_REVIEW, running: true, workIds, topic: reviewTopic });
    try {
      await streamReview(
        { work_ids: workIds, topic: reviewTopic },
        (e) => {
          setReview((r) => {
            switch (e.type) {
              case "meta":
                return { ...r, sources: e.sources, localOnly: e.local_only };
              case "start":
                return { ...r, model: `${e.provider} · ${e.model}`, locality: e.locality };
              case "delta":
                return { ...r, text: r.text + e.text };
              case "done":
                return { ...r, check: e.check, running: false };
              case "error":
                return { ...r, error: failureFromEvent(e.message, !!r.text), running: false };
              default:
                return r;
            }
          });
        },
        ctrl.signal,
      );
    } catch (e) {
      // Only the current request may update the state (an older, replaced one is aborted silently).
      if (abort.current === ctrl) {
        const aborted = ctrl.signal.aborted;
        setReview((r) => ({
          ...r,
          error: failureFromError(e, { aborted, partial: !!r.text, stopped: uz.chat.stopped, fallback: t.loadError }),
        }));
      }
    } finally {
      if (abort.current === ctrl) setReview((r) => ({ ...r, running: false }));
    }
  }

  function addSection(s: ReportSection) {
    setSections((xs) => [...xs, s]);
  }

  function updateSection(i: number, patch: Partial<ReportSection>) {
    setSections((xs) => xs.map((s, j) => (j === i ? ({ ...s, ...patch } as ReportSection) : s)));
  }

  function move(i: number, d: -1 | 1) {
    setSections((xs) => {
      const j = i + d;
      if (j < 0 || j >= xs.length) return xs;
      const out = [...xs];
      [out[i], out[j]] = [out[j], out[i]];
      return out;
    });
  }

  async function download() {
    setDownloading(true);
    setReportError(null);
    try {
      const references = items.filter((i) => selected.includes(i.id)).map((i) => i.id);
      const { blob, filename } = await api.reportDocx({
        title: title.trim(),
        author: author.trim(),
        style,
        sections,
        references,
        include_software: includeSoftware,
      });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = filename;
      document.body.appendChild(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (e) {
      setReportError(e instanceof ApiError ? e.message : t.loadError);
    } finally {
      setDownloading(false);
    }
  }

  if (!user) return <PageState failed={failed} />;

  const chosen = items.filter((i) => selected.includes(i.id));
  const canReview = chosen.length >= 2 && chosen.length <= 20 && !review.running;
  const flagged = review.check ? [...review.check.invalid_markers, ...review.check.numbers.unverified] : [];

  return (
    <>
      <AppNav user={user} />
      <main className="container wide">
        <header className="page-header">
          <p className="eyebrow">
            <span className="module-letter">A</span>
            {uz.shell.moduleA}
          </p>
          <h1>{t.title}</h1>
          <p className="muted">{t.intro}</p>
        </header>

        <section className="card" aria-labelledby="lib-title">
          <div className="card-header">
            <h2 id="lib-title">{t.libraryTitle}</h2>
            <label className="field">
              {t.style}
              <select value={style} onChange={(e) => setStyle(e.target.value as CitationStyle)} data-testid="style">
                {(["apa", "gost"] as const).map((s) => (
                  <option key={s} value={s}>
                    {t.styles[s]}
                  </option>
                ))}
              </select>
            </label>
          </div>
          <form
            className="row"
            onSubmit={(e) => {
              e.preventDefault();
              void addDoi();
            }}
          >
            <input
              value={doi}
              onChange={(e) => setDoi(e.target.value)}
              placeholder={t.doiPlaceholder}
              aria-label={t.addDoi}
              maxLength={300}
              className="grow"
              data-testid="doi-input"
            />
            <button type="submit" disabled={libBusy || doi.trim().length < 4}>
              {libBusy ? t.adding : t.addDoi}
            </button>
          </form>
          {libNote && <p className="muted small">{libNote}</p>}
          {libError && (
            <p className="error" role="alert">
              {libError}
            </p>
          )}
          {items.length === 0 ? (
            <p className="muted">{t.libraryEmpty}</p>
          ) : (
            <>
              <p className="muted small">
                <button
                  type="button"
                  className="link small"
                  onClick={() => setSelected(selected.length === items.length ? [] : items.map((i) => i.id))}
                >
                  {t.selectAll}
                </button>{" "}
                · {t.selected(chosen.length)}
              </p>
              <ol className="library" data-testid="library">
                {items.map((it) => (
                  <li key={it.id}>
                    <label className="lib-item">
                      <input type="checkbox" checked={selected.includes(it.id)} onChange={() => toggle(it.id)} />
                      <span className="ref" data-testid="ref">
                        <Formatted segments={it.formatted.segments} />
                      </span>
                    </label>
                    <div className="lib-meta">
                      <span className="badge">{t.basis[it.meta_provenance.basis] ?? it.meta_provenance.basis}</span>
                      {it.meta_provenance.enrichment_error && (
                        <span className="muted small" title={it.meta_provenance.enrichment_error}>
                          {t.enrichmentFailed}
                        </span>
                      )}
                      {!it.has_abstract && <span className="muted small">{t.noAbstract}</span>}
                      <button type="button" className="link small danger-link" onClick={() => void remove(it.id)}>
                        {t.remove}
                      </button>
                    </div>
                  </li>
                ))}
              </ol>
            </>
          )}
        </section>

        <section className="card" aria-labelledby="review-title">
          <h2 id="review-title" className="ai-head">
            <AiMark />
            {t.reviewTitle}
          </h2>
          <p className="muted small">{t.reviewIntro}</p>
          <div className="row">
            <input
              value={topic}
              onChange={(e) => setTopic(e.target.value)}
              placeholder={t.topicPlaceholder}
              aria-label={t.topic}
              maxLength={500}
              className="grow"
            />
            {review.running ? (
              <button type="button" className="secondary" onClick={() => abort.current?.abort()}>
                {t.stop}
              </button>
            ) : (
              <button type="button" className="ai-action" disabled={!canReview} onClick={() => void runReview()} data-testid="review-run">
                <IconSparkle size={15} />
                {t.reviewRun}
              </button>
            )}
          </div>
          {!canReview && !review.running && <p className="muted small">{t.reviewNeed}</p>}
          {review.localOnly && <PrivacyNotice>{uz.analysis.localOnly}</PrivacyNotice>}
          {review.running && !review.text && <StreamingDots label={t.reviewWorking} />}
          {review.error && (
            <RetryError
              failure={review.error}
              onRetry={() => void runReview(true)}
              disabled={review.running}
              testId="review-error"
            />
          )}
          {(review.text || review.check) && (
            <div className="interpretation" data-testid="review">
              <header className="ai-head">
                <AiMark />
                <h3>{t.kind.review}</h3>
              </header>
              {review.model && <ModelLine locality={review.locality} text={review.model} />}
              <div className="review-text">
                <Highlighted text={review.text} unverified={flagged} title={() => t.checkNumbers("")} />
                {review.running && <Caret />}
              </div>
              {review.sources.length > 0 && (
                <details className="sources">
                  <summary>{t.sourcesUsed}</summary>
                  <ol>
                    {review.sources.map((s) => (
                      <li key={s.n} className={review.check?.cited.includes(s.n) ? "cited" : undefined}>
                        [{s.n}] {s.title} {s.year ? `(${s.year})` : ""}{" "}
                        {!s.has_abstract && <span className="muted small">— {t.noAbstract}</span>}
                      </li>
                    ))}
                  </ol>
                </details>
              )}
              {review.check && <CheckSummary check={review.check} />}
              <p className="muted small">{t.aiDisclaimer}</p>
              {review.check && !review.running && review.text && (
                <div>
                  <button
                    type="button"
                    className="secondary"
                    data-testid="review-add"
                    onClick={() =>
                      addSection({
                        kind: "review",
                        heading: uz.reports.kind.review,
                        text: review.text,
                        topic: review.topic,
                        work_ids: review.workIds,
                      })
                    }
                  >
                    {t.addReview}
                  </button>
                </div>
              )}
            </div>
          )}
        </section>

        <section className="card" aria-labelledby="builder-title">
          <h2 id="builder-title">{t.builderTitle}</h2>
          <div className="tool-form">
            <label className="field">
              {t.reportTitle}
              <input
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                placeholder={t.reportTitlePlaceholder}
                maxLength={300}
                data-testid="report-title"
              />
            </label>
            <label className="field">
              {t.author}
              <input value={author} onChange={(e) => setAuthor(e.target.value)} maxLength={300} />
            </label>
          </div>

          <h3 className="subhead">{t.sections}</h3>
          {builderNote && (
            <p className="ok small" role="status">
              ✓ {builderNote}
            </p>
          )}
          {sections.length === 0 && <p className="muted small">{t.noSections}</p>}
          <ol className="sections" data-testid="sections">
            {sections.map((s, i) => (
              <li key={i} className="section-item">
                <div className="section-head">
                  <span className="badge">{t.kind[s.kind]}</span>
                  <input
                    value={s.heading}
                    onChange={(e) => updateSection(i, { heading: e.target.value })}
                    placeholder={s.kind === "run" ? runLabel[s.run_id] : s.kind === "research" ? t.researchHeading : t.heading}
                    aria-label={t.heading}
                    maxLength={300}
                    className="grow"
                  />
                  <button type="button" className="link small" onClick={() => move(i, -1)} disabled={i === 0} aria-label={t.up}>
                    ↑
                  </button>
                  <button
                    type="button"
                    className="link small"
                    onClick={() => move(i, 1)}
                    disabled={i === sections.length - 1}
                    aria-label={t.down}
                  >
                    ↓
                  </button>
                  <button
                    type="button"
                    className="link small danger-link"
                    onClick={() => setSections((xs) => xs.filter((_, j) => j !== i))}
                  >
                    {t.remove}
                  </button>
                </div>
                {s.kind === "text" && (
                  <textarea
                    value={s.body}
                    onChange={(e) => updateSection(i, { body: e.target.value })}
                    aria-label={t.body}
                    rows={4}
                    maxLength={20000}
                  />
                )}
                {s.kind === "run" && (
                  <div className="row">
                    <span className="muted small">{runLabel[s.run_id] ?? `#${s.run_id}`}</span>
                    <label className="check">
                      <input
                        type="checkbox"
                        checked={s.include_interpretation}
                        onChange={(e) => updateSection(i, { include_interpretation: e.target.checked })}
                      />
                      {t.includeInterpretation}
                    </label>
                  </div>
                )}
                {s.kind === "review" && (
                  <p className="muted small review-preview">{s.text.slice(0, 280)}{s.text.length > 280 ? "…" : ""}</p>
                )}
                {s.kind === "research" && deepRuns && (
                  <p className="muted small review-preview" data-testid="research-preview">
                    {deepRuns[s.run_id]
                      ? `${deepRuns[s.run_id].question}${deepRuns[s.run_id].status === "done" ? "" : ` — ${t.researchNotDone}`}`
                      : t.researchUnknown}
                  </p>
                )}
              </li>
            ))}
          </ol>
          <div className="row">
            <button type="button" className="secondary" onClick={() => addSection({ kind: "text", heading: "", body: "" })}>
              + {t.addText}
            </button>
            {runs.length === 0 ? (
              <span className="muted small">{t.noRuns}</span>
            ) : (
              <>
                <select value={runChoice} onChange={(e) => setRunChoice(e.target.value)} aria-label={t.addRun} data-testid="run-select">
                  <option value="">{t.chooseRun}</option>
                  {runs.map((r) => (
                    <option key={r.id} value={r.id}>
                      {runLabel[r.id]}
                    </option>
                  ))}
                </select>
                <button
                  type="button"
                  className="secondary"
                  disabled={!runChoice}
                  data-testid="run-add"
                  onClick={() => {
                    addSection({ kind: "run", run_id: Number(runChoice), heading: "", include_interpretation: true });
                    setRunChoice("");
                  }}
                >
                  + {t.addRun}
                </button>
              </>
            )}
          </div>

          <p className="muted small">{t.references(chosen.length)}</p>
          <label className="check">
            <input type="checkbox" checked={includeSoftware} onChange={(e) => setIncludeSoftware(e.target.checked)} />
            {t.includeSoftware}
          </label>
          <div className="row">
            <button
              type="button"
              onClick={() => void download()}
              disabled={downloading || !title.trim() || sections.length === 0}
              data-testid="download"
            >
              {downloading ? t.downloading : `${t.download} (${t.styles[style]})`}
            </button>
            {(!title.trim() || sections.length === 0) && <span className="muted small">{t.needTitle}</span>}
          </div>
          {reportError && (
            <p className="error" role="alert">
              {reportError}
            </p>
          )}
        </section>
      </main>
    </>
  );
}
