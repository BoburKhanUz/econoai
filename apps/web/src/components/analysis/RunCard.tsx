"use client";

import Link from "next/link";
import { useEffect, useId, useState, type ReactNode } from "react";

import { SeriesChart } from "@/components/analysis/SeriesChart";
import { ClaimWarnings } from "@/components/ClaimWarnings";
import { RewriteNote } from "@/components/research/RewriteNote";
import { Caret, CheckChip, ModelBadge, StreamingDots } from "@/components/ui/ai";
import {
  IconCheck,
  IconClose,
  IconDocument,
  IconLibrary,
  IconMore,
  IconRefresh,
  IconSliders,
  IconSparkle,
  IconTable,
} from "@/components/ui/icons";
import { Menu } from "@/components/ui/Menu";
import { uz } from "@/i18n/uz";
import { api, ApiError, type AnalysisRun, type NumberCheck, type ResultTable } from "@/lib/api";
import { columnLabels, usedColumns } from "@/lib/columnLabels";
import { formatNumber, groupDigits } from "@/lib/formatNumber";
import { plainMath } from "@/lib/plainMath";
import { uzbekLetters } from "@/lib/uzbekLetters";
import { addRunToReport, reportHasRun } from "@/lib/reportStore";
import { splitNotes } from "@/lib/runNotes";
import { saveFile } from "@/lib/saveFile";
import { chartPanels } from "@/lib/seriesChart";

const t = uz.analysis;

/** Live (streaming) interpretation state of a run, kept by the parent page. */
export interface LiveInterpretation {
  text: string;
  check: NumberCheck | null;
  provider: string | null;
  locality: "local" | "cloud" | null;
  error: string | null;
  streaming: boolean;
  /** N-3: the draft failed the check and is being rewritten once */
  rewriting: boolean;
  rewrite: RewriteState | null;
}

export interface RewriteState {
  rewrites: number;
  rewrite_kept: boolean | null;
  rewrite_error: string | null;
}

export function formatValue(v: unknown): string {
  if (v === null || v === undefined) return "—";
  if (typeof v === "boolean") return v ? t.yes : t.no;
  if (typeof v === "number") return formatNumber(v);
  return String(v);
}

function paramsSummary(params: Record<string, unknown>): string {
  return Object.entries(params)
    .filter(([k, v]) => k !== "same_unit" && v !== null && v !== undefined && !(Array.isArray(v) && v.length === 0))
    .map(([k, v]) => `${t.paramNames[k] ?? k}: ${Array.isArray(v) ? v.join(", ") : typeof v === "boolean" ? formatValue(v) : String(v)}`)
    .join(" · ");
}

/** Long step-by-step tables (VAR, IRF, FEVD, DiD period means) are folded (their summary tables stay open). */
const FOLDED_TABLES = new Set(["irf", "var_coefficients", "fevd", "group_means"]);
const FOLD_ROWS = 24;

function DataTable({ table, confidence }: { table: ResultTable; confidence?: number }) {
  // Correlation matrices use dataset column names as headers: translate only the first column.
  const matrix = table.name === "correlation" || table.name === "p_values";
  const label = (c: string) => t.columnNames[c] ?? c;
  // Forecast and impulse-response intervals: show the level the backend computed with, not a fixed 95%.
  const banded = table.name === "forecast" || table.name === "irf";
  const bound = (c: string) =>
    banded && (c === "lower" || c === "upper") && confidence ? t.boundWithLevel(label(c), confidence) : label(c);
  const header = (c: string, i: number) => (matrix && i > 0 ? c : bound(c));
  const grid = (
    <table className="data-table">
      <caption>{t.tableNames[table.name] ?? table.name}</caption>
      <thead>
        <tr>
          {table.columns.map((c, i) => (
            <th key={i} scope="col" className={table.rows.some((r) => typeof r[i] === "number") ? "num" : undefined}>
              {header(c, i)}
            </th>
          ))}
        </tr>
      </thead>
      <tbody>
        {table.rows.map((row, i) => (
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
  );
  if (FOLDED_TABLES.has(table.name) && table.rows.length > FOLD_ROWS)
    return (
      <details className="table-wrap" data-testid={`folded-${table.name}`}>
        <summary>
          {t.tableNames[table.name] ?? table.name} — {uz.analysisVar.showRows(table.rows.length)}
        </summary>
        {grid}
      </details>
    );
  return <div className="table-wrap">{grid}</div>;
}

/** AI text with unverified numbers (or other flagged tokens) highlighted. */
export function Highlighted({
  text: raw,
  unverified,
  title = t.unverified,
}: {
  text: string;
  unverified: string[];
  title?: (token: string) => string;
}) {
  // LaTeX the model wrote is shown as plain text; flagged tokens get the same cleanup so they still match.
  const clean = (s: string) => groupDigits(uzbekLetters(plainMath(s)));
  const text = clean(raw);
  if (!unverified.length) return <>{text}</>;
  const escaped = [...new Set(unverified.map(clean))].map((u) => u.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"));
  const re = new RegExp(`(?<![\\w.,])(${escaped.join("|")})(?![\\w])`, "g");
  const out: React.ReactNode[] = [];
  let last = 0;
  for (const m of text.matchAll(re)) {
    if (m.index > last) out.push(text.slice(last, m.index));
    out.push(
      <mark key={m.index} className="unverified" title={title(m[0])}>
        {m[0]}
      </mark>,
    );
    last = m.index + m[0].length;
  }
  if (last < text.length) out.push(text.slice(last));
  return <>{out}</>;
}

/** Which table answers the question of a tool without a chart, when it is not the first one. */
const MAIN_TABLE: Record<string, string> = { var: "var_coefficients", unit_root: "integration_order" };

/** Server-rendered SVG, for the tools whose picture the page does not draw itself. */
function ServerChart({ run, onFail }: { run: AnalysisRun; onFail: () => void }) {
  const name = t.chartAlt(t.tools[run.tool] ?? run.tool);
  return (
    <div className="chart-scroll" tabIndex={0} role="group" aria-label={name}>
      {/* eslint-disable-next-line @next/next/no-img-element -- server-rendered SVG from our own API */}
      <img className="run-chart" src={api.chartUrl(run.id)} alt={name} onError={onFail} data-testid="chart" />
    </div>
  );
}

/**
 * UX-1: «Hisobotga qo'shish» appends the run as a section of the report builder kept on /reports (localStorage);
 * a run already in the report is never added twice.
 */
function AddToReport({ run }: { run: AnalysisRun }) {
  // Run cards render only on the client (after the session loads), so localStorage can be read here.
  const [state, setState] = useState<"idle" | "added" | "exists">(() => (reportHasRun(run.id) ? "exists" : "idle"));
  if (state === "idle")
    return (
      <button
        type="button"
        className="ghost"
        disabled={!run.result}
        onClick={() => setState(addRunToReport(run.id))}
        data-testid="add-to-report"
      >
        <IconLibrary size={16} />
        {t.addToReport}
      </button>
    );
  return (
    <span className="run-added" role="status" data-testid="report-added">
      <IconCheck size={16} />
      {state === "added" ? t.addedToReport : t.alreadyInReport}
      <Link href="/reports" data-testid="report-link">
        {t.openReport}
      </Link>
    </span>
  );
}

/** What the columns of the run mean. The chat has only the run, so there the card reads the dataset itself. */
function useLabels(run: AnalysisRun, given: Record<string, string> | undefined) {
  const [loaded, setLoaded] = useState<Record<string, string>>({});
  const missing = given === undefined;
  useEffect(() => {
    if (!missing) return;
    let ignore = false;
    api
      .dataset(run.dataset_id)
      .then((ds) => !ignore && setLoaded(columnLabels(ds)))
      // Without the dataset (deleted meanwhile) the columns keep their own names.
      .catch(() => {});
    return () => {
      ignore = true;
    };
  }, [missing, run.dataset_id]);
  return given ?? loaded;
}

/** Names and units of the columns, from the source's own metadata. */
function Meanings({ columns, labels }: { columns: string[]; labels: Record<string, string> }) {
  return (
    <dl className="col-legend small" aria-label={t.columnMeaning} title={t.columnMeaning} data-testid="column-meaning">
      {columns.map((c) => (
        <div key={c}>
          <dt>{c}</dt>
          <dd>{labels[c]}</dd>
        </div>
      ))}
    </dl>
  );
}

/**
 * A computed result as an answer: the chart (or the main table), the text about it, then quiet actions. Every
 * computed table, the parameters and the method notes are behind «Jadval»; a caveat or a failed check is always
 * visible.
 */
export function RunCard({
  run,
  live,
  onInterpret,
  onDelete,
  onEdit,
  busy,
  focused = false,
  labels: given,
  plan,
  inChat = false,
}: {
  run: AnalysisRun;
  /** Shown as an answer in the chat: the question is the user's bubble above; no re-interpret or delete here. */
  inChat?: boolean;
  /** Meaning of the dataset's columns (`columnLabels`); left out where only the run is known. */
  labels?: Record<string, string>;
  /** Opened through a link (e.g. from a hypothesis test): marked. */
  focused?: boolean;
  live?: LiveInterpretation;
  /** how the model was chosen for the question just asked */
  plan?: ReactNode;
  onInterpret?: (run: AnalysisRun) => void;
  onDelete?: (run: AnalysisRun) => void;
  /** opens the form with this run's model and parameters; left out, the action is a link to that page */
  onEdit?: (run: AnalysisRun) => void;
  busy: boolean;
}) {
  const id = useId();
  const labels = useLabels(run, given);
  const [chartFailed, setChartFailed] = useState(false);
  const [open, setOpen] = useState(false);
  const [word, setWord] = useState<"idle" | "busy" | { error: string }>("idle");

  const r = run.result;
  const meta = run.interpretation_meta;
  const text = live ? live.text : (run.interpretation ?? "");
  const check = live ? live.check : (meta?.check ?? null);
  const provider = live ? live.provider : meta && meta.provider ? `${meta.provider} · ${meta.model}` : null;
  const locality = live ? live.locality : (meta?.locality ?? null);
  const rewrite: RewriteState | null = live
    ? live.rewrite
    : meta?.rewrites
      ? { rewrites: meta.rewrites, rewrite_kept: meta.rewrite_kept ?? null, rewrite_error: meta.rewrite_error ?? null }
      : null;
  const summary = r ? Object.entries(r.summary).filter(([, v]) => v !== null && v !== undefined) : [];
  const meanings = usedColumns(run.params).filter((c) => labels[c]);
  const name = t.tools[run.tool] ?? run.tool;
  const byProgram = run.tool === "dynamics";

  const panels = chartPanels(run, labels);
  const serverChart = !panels && run.has_chart && !byProgram && !chartFailed;
  const main = r && !panels && !serverChart ? (r.tables.find((x) => x.name === MAIN_TABLE[run.tool]) ?? r.tables[0]) : undefined;
  const { caveats, method } = splitNotes(r?.notes ?? []);
  const confidence = typeof r?.summary.confidence === "number" ? r.summary.confidence : undefined;
  const again = Boolean(onInterpret && text && !live?.streaming && !live?.error);

  async function saveWord() {
    setWord("busy");
    try {
      saveFile(
        await api.reportDocx({
          title: (run.question ?? name).slice(0, 300),
          author: "",
          style: "apa",
          sections: [{ kind: "run", run_id: run.id, heading: name, include_interpretation: true }],
          references: [],
          include_software: true,
        }),
      );
      setWord("idle");
    } catch (e) {
      setWord({ error: e instanceof ApiError ? e.message : t.loadError });
    }
  }

  const edit = (
    <>
      <IconSliders size={16} />
      {t.changeModel}
    </>
  );

  return (
    <article
      className={["run", focused && "run-focused", inChat && "run-in-chat"].filter(Boolean).join(" ")}
      id={inChat ? undefined : `run-${run.id}`}
      data-testid="run"
    >
      {run.question && !inChat && <p className="asked">{run.question}</p>}

      <section className="run-computed" aria-label={uz.ai.computed}>
        {/* in the chat the folded steps above say what was computed; only rows left out are worth a line here */}
        {!inChat ? (
          <p className="run-line">
            <IconCheck size={16} />
            <span className="run-title">{name}</span>
            <span className="computed-title">{uz.ai.computed}</span>
            {r && r.n_obs !== null && <span>{t.obs(r.n_obs)}</span>}
            {r && r.dropped_rows > 0 && <span>{t.dropped(r.dropped_rows)}</span>}
          </p>
        ) : (
          r && r.dropped_rows > 0 && <p className="run-line">{t.dropped(r.dropped_rows)}</p>
        )}
        {plan}
        {panels && <SeriesChart panels={panels} />}
        {serverChart && <ServerChart run={run} onFail={() => setChartFailed(true)} />}
        {chartFailed && (
          <p className="muted small" data-testid="chart-failed">
            {t.chartFailed}
          </p>
        )}
        {main && <DataTable table={main} confidence={confidence} />}
        {!panels && meanings.length > 0 && <Meanings columns={meanings} labels={labels} />}
      </section>

      {(text || live) && (
        <section className="run-text" aria-live="polite" data-testid="interpretation">
          <h3 className="sr-only">{byProgram ? t.programAnswer : t.interpretation}</h3>
          <div className="msg-body">
            {text && <Highlighted text={text} unverified={check?.unverified ?? []} />}
            {live?.streaming && (text ? <Caret /> : <StreamingDots label={live.rewriting ? uz.research.rewriting : t.working} />)}
          </div>
          {live?.error && (
            <p className="error" role="alert">
              {live.error}
            </p>
          )}
          {check && check.unverified.length > 0 && (
            <CheckChip kind="unverified" role="alert" testId="unverified">
              {t.unverified(check.unverified.join(", "))}
            </CheckChip>
          )}
          <ClaimWarnings claims={check?.claims} />
          {!live?.streaming && <RewriteNote info={rewrite} />}
          {text && (
            <p className="run-meta">
              {check && check.unverified.length === 0 && check.checked > 0 && (
                <span className="ok" data-testid="verified">
                  <IconCheck size={14} />
                  {t.verified(check.checked)}
                </span>
              )}
              <span>{byProgram ? t.programNote : t.aiDisclaimer}</span>
              {locality && <ModelBadge locality={locality} />}
              {provider && <span>{provider}</span>}
            </p>
          )}
        </section>
      )}

      {caveats.length > 0 && (
        <ul className="run-caveats" data-testid="run-caveats">
          {caveats.map((n) => (
            <li key={n}>{n}</li>
          ))}
        </ul>
      )}

      <div className="run-actions">
        {onInterpret && !live?.streaming && !again && (
          <button type="button" className="ghost" disabled={busy || !r} onClick={() => onInterpret(run)} data-testid="interpret">
            {live?.error ? <IconRefresh size={16} /> : <IconSparkle size={16} />}
            {live?.error ? t.reinterpret : t.interpret}
          </button>
        )}
        {onEdit ? (
          <button type="button" className="ghost" onClick={() => onEdit(run)} data-testid="change-model">
            {edit}
          </button>
        ) : (
          <Link className="ghost" href={`/analysis?dataset=${run.dataset_id}&edit=${run.id}`} data-testid="change-model">
            {edit}
          </Link>
        )}
        {r && (
          <>
            <button
              type="button"
              className="ghost"
              aria-expanded={open}
              aria-controls={`${id}-tables`}
              onClick={() => setOpen((v) => !v)}
              data-testid="run-tables"
            >
              <IconTable size={16} />
              {t.tables}
            </button>
            <button
              type="button"
              className="ghost"
              disabled={word === "busy"}
              title={t.wordTitle}
              onClick={() => void saveWord()}
              data-testid="run-word"
            >
              <IconDocument size={16} />
              {word === "busy" ? t.wordBusy : t.word}
            </button>
          </>
        )}
        <AddToReport run={run} />
        {onDelete && (
          <Menu label={t.more} trigger={<IconMore size={18} />} testId="run-more">
            {again && onInterpret && (
              <button type="button" disabled={busy || !r} onClick={() => onInterpret(run)} data-testid="interpret">
                <IconRefresh size={16} />
                {t.reinterpret}
              </button>
            )}
            <button type="button" className="danger" disabled={busy} onClick={() => onDelete(run)}>
              <IconClose size={16} />
              {t.deleteRun}
            </button>
          </Menu>
        )}
      </div>
      {typeof word === "object" && (
        <p className="error" role="alert">
          {word.error}
        </p>
      )}

      {r && (
        <section id={`${id}-tables`} className="run-details" aria-label={t.tables} hidden={!open} data-testid="run-details">
          {summary.length > 0 && (
            <dl className="run-summary">
              {summary.map(([k, v]) => (
                <div key={k}>
                  <dt>{t.summaryNames[k] ?? k}</dt>
                  <dd data-testid={`summary-${k}`}>{formatValue(v)}</dd>
                </div>
              ))}
            </dl>
          )}
          {r.tables
            .filter((x) => x !== main)
            .map((x) => (
              <DataTable key={x.name} table={x} confidence={confidence} />
            ))}
          {panels && meanings.length > 0 && <Meanings columns={meanings} labels={labels} />}
          <ul className="notes">
            <li>{[t.origin[run.origin], inChat && r.n_obs !== null && t.obs(r.n_obs), paramsSummary(run.params)].filter(Boolean).join(" · ")}</li>
            {method.map((n) => (
              <li key={n}>{n}</li>
            ))}
          </ul>
        </section>
      )}
    </article>
  );
}
