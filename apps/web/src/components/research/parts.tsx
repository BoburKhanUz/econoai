"use client";

// Pieces shared by the four research tools: choices in the text field, steps, checks, sources, copying.
import Link from "next/link";
import { useState, type ReactNode } from "react";

import type { SavedWorks } from "@/components/useSavedWorks";
import { ModelBadge } from "@/components/ui/ai";
import { IconAlert, IconCheck, IconChevronDown, IconCopy, IconDocument, IconLock } from "@/components/ui/icons";
import { uz } from "@/i18n/uz";
import type { Locality, Work } from "@/lib/api";
import { EMPTY_REPORT, loadReport, saveReport } from "@/lib/reportStore";

const r = uz.research;
const s = r.sources;
/** Longest text section the report builder accepts (services/api/app/reports/spec.py). */
const MAX_SECTION = 20_000;

/* The text field ------------------------------------------------------------- */

/** A select inside the text field: an icon, the chosen value and a small arrow. */
export function Picker({ icon, children }: { icon: ReactNode; children: ReactNode }) {
  return (
    <span className="picker rs-picker">
      <span className="rs-picker-lead">{icon}</span>
      {children}
      <IconChevronDown size={14} />
    </span>
  );
}

/** A button inside the text field that opens a block under it. */
export function PanelToggle({
  icon,
  open,
  controls,
  onToggle,
  children,
  testId,
}: {
  icon: ReactNode;
  open: boolean;
  controls: string;
  onToggle: () => void;
  children: ReactNode;
  testId?: string;
}) {
  return (
    <button
      type="button"
      className="ghost rs-panel-toggle"
      aria-expanded={open}
      aria-controls={open ? controls : undefined}
      onClick={onToggle}
      data-testid={testId}
    >
      {icon}
      <span>{children}</span>
      <IconChevronDown size={14} />
    </button>
  );
}

/** Example texts: a click only fills the field, sending stays a separate step. */
export function Examples({
  items,
  onPick,
  testId,
}: {
  items: readonly string[];
  onPick: (text: string) => void;
  testId: string;
}) {
  return (
    <div className="chips" role="group" aria-label={uz.forms.examplesLabel} data-testid={testId}>
      {items.map((x) => (
        <button key={x} type="button" className="chip-start" onClick={() => onPick(x)}>
          {x}
        </button>
      ))}
    </div>
  );
}

/* Progress ------------------------------------------------------------------- */

export type StepState = "done" | "active" | "pending" | "skipped" | "failed" | "not_run";

export interface Step {
  id: string;
  state: StepState;
  text: string;
}

function StepMark({ state }: { state: StepState }) {
  if (state === "active") return <span className="rs-spinner" aria-hidden="true" />;
  if (state === "done") return <IconCheck size={18} />;
  if (state === "failed") return <IconAlert size={18} />;
  return <span className="rs-step-dot" aria-hidden="true" />;
}

/** The steps so far: what is still to come is not listed. */
export function Steps({ steps, label, testId }: { steps: Step[]; label: string; testId: string }) {
  return (
    <ol className="rs-steps" aria-label={label} data-testid={testId}>
      {steps
        .filter((x) => x.state !== "pending" && x.state !== "not_run")
        .map(({ id, state, text }) => (
          <li key={id} data-step={id} data-state={state} aria-current={state === "active" ? "step" : undefined}>
            <span className="rs-step-mark">
              <StepMark state={state} />
            </span>
            <span>
              {text}
              <span className={state === "failed" || state === "skipped" ? "muted" : "sr-only"}> — {r.stepStates[state]}</span>
            </span>
          </li>
        ))}
    </ol>
  );
}

/** What was done, in one line; a click shows how. `ok` false: the check found a problem (shown below the text). */
export function How({ ok, summary, children }: { ok: boolean; summary: string; children: ReactNode }) {
  return (
    <details className="rs-how" data-ok={ok} data-testid="how">
      <summary data-testid="how-toggle">
        {ok ? <IconCheck size={18} /> : <IconAlert size={18} />}
        <span>{summary}</span>
        <IconChevronDown size={14} />
      </summary>
      <div className="rs-how-body">{children}</div>
    </details>
  );
}

/** Confidential data: the answer was made by the local model only. */
export function LocalOnly({ children }: { children: ReactNode }) {
  return (
    <p className="rs-quiet-line" role="note">
      <IconLock size={15} />
      <span>{children}</span>
    </p>
  );
}

export interface ModelInfo {
  provider: string;
  model: string;
  locality: Locality;
}

export function ModelNote({ model, latencyMs, children }: { model: ModelInfo; latencyMs?: number | null; children?: ReactNode }) {
  return (
    <p className="rs-model-note">
      <ModelBadge locality={model.locality} />
      <span>{r.modelUsed(model.provider, model.model)}</span>
      {children}
      {typeof latencyMs === "number" && <span>{r.latency((latencyMs / 1000).toFixed(1))}</span>}
    </p>
  );
}

/* Under a result ------------------------------------------------------------- */

/** Markdown marks the models use, removed for a copied text ([n] stays: the sources are copied with it). */
export const plainText = (text: string) =>
  text
    .replace(/^\s*#{1,6}\s+/gm, "")
    .replace(/\*\*([^*\n]+?)\*\*/g, "$1")
    .trim();

export function CopyButton({ text, label = r.copy }: { text: string; label?: string }) {
  const [copied, setCopied] = useState(false);
  return (
    <button
      type="button"
      className="ghost"
      onClick={() => {
        void navigator.clipboard
          ?.writeText(text)
          .then(() => {
            setCopied(true);
            setTimeout(() => setCopied(false), 2500);
          })
          .catch(() => undefined);
      }}
      data-testid="copy"
    >
      {copied ? <IconCheck size={16} /> : <IconCopy size={16} />}
      <span aria-live="polite">{copied ? r.copied : label}</span>
    </button>
  );
}

/** Adds an AI text to the report builder as an ordinary text section (its own page loads the stored report). */
export function AddTextToReport({ heading, body }: { heading: string; body: string }) {
  const [added, setAdded] = useState(false);
  if (added) {
    return (
      <Link href="/reports" className="ghost" data-testid="report-added">
        <IconCheck size={16} />
        <span role="status">{r.addedToReport}</span>
      </Link>
    );
  }
  return (
    <button
      type="button"
      className="ghost"
      onClick={() => {
        const base = loadReport() ?? EMPTY_REPORT;
        const sections = Array.isArray(base.sections) ? base.sections : [];
        const text = body.slice(0, MAX_SECTION);
        if (!sections.some((x) => x.kind === "text" && x.body === text)) {
          saveReport({ ...base, sections: [...sections, { kind: "text", heading, body: text }] });
        }
        setAdded(true);
      }}
      data-testid="add-to-report"
    >
      <IconDocument size={16} />
      {r.addToReport}
    </button>
  );
}

/* Sources -------------------------------------------------------------------- */

export interface Source {
  n: number;
  work: Work;
  /** e.g. which part of the question it was found for */
  note?: string;
}

const CARDS = 3;

const linkOf = (w: Work) => (w.doi ? `https://doi.org/${w.doi}` : w.url);
const authorsOf = (w: Work) =>
  w.authors
    .slice(0, 3)
    .map((a) => a.name)
    .join(", ") + (w.authors.length > 3 ? ` ${s.etAl}` : "");

/** The sources as plain lines, for a copied text. */
export const sourceLines = (sources: Source[]) =>
  sources
    .map(({ n, work: w }) => `[${n}] ${[authorsOf(w), w.year, w.title, w.venue, linkOf(w)].filter(Boolean).join(". ")}`)
    .join("\n");

/** Cited ones first; without a finished check the given order. */
function ordered(sources: Source[], cited: number[] | null) {
  if (!cited) return sources;
  return [...sources].sort((a, b) => Number(cited.includes(b.n)) - Number(cited.includes(a.n)) || a.n - b.n);
}

/** Whether [n] is only in the full list, not among the first cards. */
export const isBeyondCards = (sources: Source[], cited: number[] | null, n: number) =>
  ordered(sources, cited).findIndex((x) => x.n === n) >= CARDS;

function Title({ n, work }: { n: number; work: Work }) {
  const link = linkOf(work);
  return (
    <span className="rs-source-title" title={work.title}>
      <span className="rs-src-n">{n}</span>{" "}
      {link ? (
        <a href={link} target="_blank" rel="noreferrer noopener">
          {work.title}
        </a>
      ) : (
        work.title
      )}
    </span>
  );
}

function SaveButton({ work, saveState, saveError, onSave }: { work: Work } & ReturnType<SavedWorks["cardProps"]>) {
  if (saveState === "saved") {
    return (
      <span className="rs-source-saved" data-testid="saved">
        <IconCheck size={14} />
        {s.saved}
      </span>
    );
  }
  return (
    <button
      type="button"
      className="link small"
      onClick={onSave}
      disabled={saveState === "saving"}
      aria-label={s.saveLabel(work.title)}
      title={saveState === "failed" ? saveError : undefined}
      data-testid="save-work"
    >
      {saveState === "saving" ? s.saving : saveState === "failed" ? s.saveFailed : s.save}
    </button>
  );
}

/** Three sources as cards; «Barcha manbalar» turns them into the full list with authors, DOI and citation counts. */
export function Sources({
  sources,
  cited,
  prefix,
  saved,
  all,
  onAll,
  id,
  testId,
  itemTestId,
}: {
  sources: Source[];
  cited: number[] | null;
  /** element ids the [n] marks lead to: `${prefix}${n}` */
  prefix: string;
  saved: SavedWorks;
  all: boolean;
  onAll: (all: boolean) => void;
  /** id of the heading */
  id: string;
  testId: string;
  itemTestId: string;
}) {
  if (sources.length === 0) return null;
  const list = ordered(sources, cited);
  const item = ({ n }: Source) => ({ id: `${prefix}${n}`, tabIndex: -1, "data-testid": itemTestId });
  return (
    <section className="rs-sources-block" aria-labelledby={id} data-testid={testId}>
      <h2 className="block-title" id={id} tabIndex={-1}>
        {s.title}
      </h2>
      {all ? (
        <ol className="rs-source-rows">
          {list.map((x) => {
            const { n, work, note } = x;
            return (
              <li key={n} {...item(x)}>
                <Title n={n} work={work} />
                <span className="rs-source-sub">{[authorsOf(work), work.year, work.venue].filter(Boolean).join(" · ")}</span>
                <span className="rs-source-sub rs-source-facts">
                  {work.doi ? (
                    <a href={`https://doi.org/${work.doi}`} target="_blank" rel="noreferrer noopener">
                      doi:{work.doi}
                    </a>
                  ) : (
                    <span>{s.noDoi}</span>
                  )}
                  {work.cited_by !== null && <span>{s.citedBy(work.cited_by)}</span>}
                  <span>{s.via(uz.search.sourceNames[work.provenance.source] ?? work.provenance.source)}</span>
                  {note && <span>{note}</span>}
                  {cited && !cited.includes(n) && <span>{s.notCited}</span>}
                  <SaveButton work={work} {...saved.cardProps(work)} />
                </span>
              </li>
            );
          })}
        </ol>
      ) : (
        <ol className="rs-source-cards">
          {list.slice(0, CARDS).map((x) => (
            <li key={x.n} {...item(x)}>
              <Title n={x.n} work={x.work} />
              <span className="rs-source-sub">{[x.work.year, x.work.venue].filter(Boolean).join(" · ")}</span>
              <SaveButton work={x.work} {...saved.cardProps(x.work)} />
            </li>
          ))}
        </ol>
      )}
      {(all || sources.length > 0) && (
        <button
          type="button"
          className="ghost rs-sources-more"
          aria-expanded={all}
          onClick={() => onAll(!all)}
          data-testid="sources-more"
        >
          {all ? s.fewer : s.all(sources.length)}
          <IconChevronDown size={14} />
        </button>
      )}
    </section>
  );
}
