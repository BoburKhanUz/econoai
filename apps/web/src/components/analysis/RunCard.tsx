"use client";

import Link from "next/link";
import { useState } from "react";

import { ClaimWarnings } from "@/components/ClaimWarnings";
import { RewriteNote } from "@/components/research/RewriteNote";
import { AiMark, Caret, CheckChip, ComputedLabel, ModelBadge, StreamingDots } from "@/components/ui/ai";
import { IconSparkle } from "@/components/ui/icons";
import { uz } from "@/i18n/uz";
import { api, type AnalysisRun, type NumberCheck, type ResultTable } from "@/lib/api";
import { usedColumns } from "@/lib/columnLabels";
import { formatNumber, groupDigits } from "@/lib/formatNumber";
import { plainMath } from "@/lib/plainMath";
import { addRunToReport, reportHasRun } from "@/lib/reportStore";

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
  const clean = (s: string) => groupDigits(plainMath(s));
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

/** Server-rendered SVG; if it cannot be loaded (404/5xx), an Uzbek note replaces the broken image. */
function Chart({ run }: { run: AnalysisRun }) {
  const [failed, setFailed] = useState(false);
  if (failed)
    return (
      <p className="muted small" data-testid="chart-failed">
        {t.chartFailed}
      </p>
    );
  return (
    // eslint-disable-next-line @next/next/no-img-element -- server-rendered SVG from our own API
    <img
      className="chart"
      src={api.chartUrl(run.id)}
      alt={t.chartAlt(t.tools[run.tool] ?? run.tool)}
      onError={() => setFailed(true)}
      data-testid="chart"
    />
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
        className="secondary small-button"
        disabled={!run.result}
        onClick={() => setState(addRunToReport(run.id))}
        data-testid="add-to-report"
      >
        {t.addToReport}
      </button>
    );
  return (
    <span className="add-report small" role="status" data-testid="report-added">
      <span className="ok">✓ {state === "added" ? t.addedToReport : t.alreadyInReport}</span>
      <Link href="/reports" data-testid="report-link">
        {t.openReport}
      </Link>
    </span>
  );
}

export function RunCard({
  run,
  live,
  onInterpret,
  onDelete,
  busy,
  focused = false,
  labels = {},
  inChat = false,
}: {
  run: AnalysisRun;
  /** Shown as an answer in the chat: the question is the user's bubble above; no re-interpret or delete here. */
  inChat?: boolean;
  /** Meaning of the dataset's columns (`columnLabels`): shown for the columns this run used. */
  labels?: Record<string, string>;
  /** Opened through a link (e.g. from a hypothesis test): outlined. */
  focused?: boolean;
  live?: LiveInterpretation;
  onInterpret?: (run: AnalysisRun) => void;
  onDelete?: (run: AnalysisRun) => void;
  busy: boolean;
}) {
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

  return (
    <article
      className={["run", focused && "run-focused", inChat && "run-in-chat"].filter(Boolean).join(" ")}
      id={inChat ? undefined : `run-${run.id}`}
      data-testid="run"
    >
      <header className="run-head">
        <div>
          <p className="run-title">
            <strong>{t.tools[run.tool] ?? run.tool}</strong> <span className="badge">{t.origin[run.origin]}</span>
          </p>
          {run.question && !inChat && <div className="msg-who">«{run.question}»</div>}
          <div className="muted small">{paramsSummary(run.params)}</div>
          {meanings.length > 0 && (
            <dl className="col-legend small" aria-label={t.columnMeaning} title={t.columnMeaning} data-testid="column-meaning">
              {meanings.map((c) => (
                <div key={c}>
                  <dt>{c}</dt>
                  <dd>{labels[c]}</dd>
                </div>
              ))}
            </dl>
          )}
        </div>
        <div className="chat-actions">
          {onInterpret && (
            <button
              type="button"
              className="ai-action small-button"
              disabled={busy || !r}
              onClick={() => onInterpret(run)}
              data-testid="interpret"
            >
              <IconSparkle size={14} />
              {text ? t.reinterpret : t.interpret}
            </button>
          )}
          <AddToReport run={run} />
          {onDelete && (
            <button type="button" className="secondary danger small-button" disabled={busy} onClick={() => onDelete(run)}>
              {t.deleteRun}
            </button>
          )}
        </div>
      </header>

      {r && (
        <section className="computed" aria-label={uz.ai.computed}>
          <ComputedLabel />
          <p className="muted small">
            {[r.n_obs !== null && t.obs(r.n_obs), r.dropped_rows > 0 && t.dropped(r.dropped_rows)].filter(Boolean).join(" · ")}
          </p>
          {summary.length > 0 && (
            <dl className="summary">
              {summary.map(([k, v]) => (
                <div key={k}>
                  <dt>{t.summaryNames[k] ?? k}</dt>
                  <dd data-testid={`summary-${k}`}>{formatValue(v)}</dd>
                </div>
              ))}
            </dl>
          )}
          {run.has_chart && <Chart run={run} />}
          {r.tables.map((tbl) => (
            <DataTable
              key={tbl.name}
              table={tbl}
              confidence={typeof r.summary.confidence === "number" ? r.summary.confidence : undefined}
            />
          ))}
          {r.notes.length > 0 && (
            <ul className="notes">
              {r.notes.map((n) => (
                <li key={n}>{n}</li>
              ))}
            </ul>
          )}
        </section>
      )}

      {(text || live) && (
        <section className="interpretation" aria-live="polite" data-testid="interpretation">
          <header className="ai-head">
            {run.tool !== "dynamics" && <AiMark />}
            <h3>{run.tool === "dynamics" ? t.programAnswer : t.interpretation}</h3>
          </header>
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
          {check && check.unverified.length === 0 && check.checked > 0 && (
            <CheckChip kind="ok" testId="verified">
              {t.verified(check.checked)}
            </CheckChip>
          )}
          <div className="msg-meta">
            {locality && <ModelBadge locality={locality} />}
            {provider && <span>{provider}</span>}
            <span>{run.tool === "dynamics" ? t.programNote : t.aiDisclaimer}</span>
          </div>
        </section>
      )}
    </article>
  );
}
