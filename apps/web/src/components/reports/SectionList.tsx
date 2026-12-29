"use client";

import Link from "next/link";
import { useState, type ReactNode } from "react";

import { IconArrowDown, IconArrowUp, IconChart, IconEdit, IconLayers, IconLibrary, IconPlus, IconTrash } from "@/components/ui/icons";
import { uz } from "@/i18n/uz";
import type { AnalysisRun, DatasetInfo, ReportSection } from "@/lib/api";
import type { DeepRunSummary } from "@/lib/deepResearch";

const t = uz.reports;

const ICONS: Record<ReportSection["kind"], ReactNode> = {
  text: <IconEdit size={16} />,
  run: <IconChart size={16} />,
  review: <IconLibrary size={16} />,
  research: <IconLayers size={16} />,
};

const toolName = (run: AnalysisRun) => uz.analysis.tools[run.tool] ?? run.tool;

/** The sections of the report: one line each, opened for editing and moving; and the way to add one. */
export function SectionList({
  sections,
  onChange,
  runs,
  datasets,
  deepRuns,
}: {
  sections: ReportSection[];
  onChange: (sections: ReportSection[]) => void;
  runs: AnalysisRun[];
  datasets: Record<string, DatasetInfo>;
  /** null: the list could not be loaded, so nothing is said about the runs */
  deepRuns: Record<string, DeepRunSummary> | null;
}) {
  const [open, setOpen] = useState<number | null>(null);
  const [adding, setAdding] = useState(false);

  const runNote = (r: AnalysisRun) => t.runNote(r.id, r.created_at.slice(0, 10), datasets[r.dataset_id]?.title ?? "");

  function update(i: number, patch: Partial<ReportSection>) {
    onChange(sections.map((s, j) => (j === i ? ({ ...s, ...patch } as ReportSection) : s)));
  }

  function move(i: number, d: -1 | 1) {
    const out = [...sections];
    [out[i], out[i + d]] = [out[i + d], out[i]];
    onChange(out);
    setOpen(i + d);
  }

  function add(s: ReportSection, edit = false) {
    onChange([...sections, s]);
    setAdding(false);
    setOpen(edit ? sections.length : null);
  }

  /** Name, second line and a problem that must be seen without opening the section. */
  function describe(s: ReportSection): { name: string; sub?: string; problem?: string } {
    const own = s.heading.trim();
    if (s.kind === "run") {
      const run = runs.find((r) => r.id === s.run_id);
      return { name: own || (run ? toolName(run) : t.names.run), sub: run ? runNote(run) : `#${s.run_id}` };
    }
    if (s.kind === "research") {
      const run = deepRuns?.[s.run_id];
      const problem = !deepRuns ? undefined : !run ? t.researchUnknown : run.status !== "done" ? t.researchNotDone : undefined;
      return { name: own || t.names.research, sub: run?.question, problem };
    }
    return { name: own || t.names[s.kind] };
  }

  return (
    <>
      {sections.length === 0 && <p className="report-empty">{t.noSections}</p>}
      <ol className="report-sections" aria-label={t.sections} data-testid="sections">
        {sections.map((s, i) => {
          const d = describe(s);
          const isOpen = open === i;
          return (
            <li key={i} data-kind={s.kind}>
              <button type="button" className="report-section" aria-expanded={isOpen} onClick={() => setOpen(isOpen ? null : i)}>
                {ICONS[s.kind]}
                <span className="report-section-name">{d.name}</span>
                <span className="badge">{s.kind === "review" ? t.reviewSources(s.work_ids.length) : t.kind[s.kind]}</span>
                {d.sub && (
                  <span className="report-section-sub" data-testid={s.kind === "research" ? "research-preview" : undefined}>
                    {d.sub}
                  </span>
                )}
              </button>
              {d.problem && (
                <p className="warning" data-testid="section-problem">
                  {d.problem}
                </p>
              )}
              {isOpen && (
                <div className="report-section-edit soft-fields">
                  <input
                    value={s.heading}
                    onChange={(e) => update(i, { heading: e.target.value })}
                    placeholder={s.kind === "research" ? t.researchHeading : t.heading}
                    aria-label={t.heading}
                    maxLength={300}
                  />
                  {s.kind === "text" && (
                    <textarea
                      value={s.body}
                      onChange={(e) => update(i, { body: e.target.value })}
                      placeholder={t.body}
                      aria-label={t.body}
                      rows={5}
                      maxLength={20000}
                    />
                  )}
                  {s.kind === "run" && (
                    <label className="check">
                      <input
                        type="checkbox"
                        checked={s.include_interpretation}
                        onChange={(e) => update(i, { include_interpretation: e.target.checked })}
                      />
                      {t.includeInterpretation}
                    </label>
                  )}
                  {s.kind === "review" && <p className="review-preview">{s.text}</p>}
                  <div className="report-section-actions">
                    <button type="button" className="icon-button" onClick={() => move(i, -1)} disabled={i === 0} aria-label={t.up} title={t.up}>
                      <IconArrowUp size={17} />
                    </button>
                    <button
                      type="button"
                      className="icon-button"
                      onClick={() => move(i, 1)}
                      disabled={i === sections.length - 1}
                      aria-label={t.down}
                      title={t.down}
                    >
                      <IconArrowDown size={17} />
                    </button>
                    <button
                      type="button"
                      className="icon-button"
                      onClick={() => {
                        onChange(sections.filter((_, j) => j !== i));
                        setOpen(null);
                      }}
                      aria-label={t.remove}
                      title={t.remove}
                    >
                      <IconTrash size={17} />
                    </button>
                  </div>
                </div>
              )}
            </li>
          );
        })}
      </ol>
      <button type="button" className="add-section" aria-expanded={adding} onClick={() => setAdding(!adding)} data-testid="section-add">
        <IconPlus size={16} />
        {t.addSection}
      </button>
      {adding && (
        <div className="add-panel" data-testid="section-choices">
          <button type="button" className="add-choice" onClick={() => add({ kind: "text", heading: "", body: "" }, true)}>
            <IconEdit size={16} />
            {t.addText}
          </button>
          <h3>{t.runsTitle}</h3>
          {runs.length === 0 ? (
            <p>
              {t.noRuns} <Link href="/analysis">{t.toAnalysis}</Link>
            </p>
          ) : (
            <ul data-testid="run-choices">
              {runs.map((r) => (
                <li key={r.id}>
                  <button
                    type="button"
                    className="add-choice"
                    onClick={() => add({ kind: "run", run_id: r.id, heading: "", include_interpretation: true })}
                    data-testid={`run-add-${r.id}`}
                  >
                    <IconChart size={16} />
                    <span>
                      {toolName(r)}
                      <small>{runNote(r)}</small>
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          )}
          <p>{t.addReviewHow}</p>
        </div>
      )}
    </>
  );
}
