// The report builder on /reports is kept in localStorage (key and shape unchanged since it was added there);
// other pages (e.g. «Hisobotga qo'shish» on an analysis run card) add sections through these helpers.
import type { CitationStyle, ReportSection } from "@/lib/api";

export const REPORT_STORAGE_KEY = "econoai.report.v1";

export type SavedReport = {
  title: string;
  author: string;
  style: CitationStyle;
  sections: ReportSection[];
  includeSoftware: boolean;
  selected: string[];
};

export const EMPTY_REPORT: SavedReport = { title: "", author: "", style: "apa", sections: [], includeSoftware: true, selected: [] };

export function loadReport(): SavedReport | null {
  try {
    const raw = localStorage.getItem(REPORT_STORAGE_KEY);
    return raw ? (JSON.parse(raw) as SavedReport) : null;
  } catch {
    return null;
  }
}

export function saveReport(report: SavedReport): void {
  localStorage.setItem(REPORT_STORAGE_KEY, JSON.stringify(report));
}

/** Pure: the report with an analysis-run section appended, or `null` if that run is already a section. */
export function withRunSection(report: SavedReport | null, runId: number): SavedReport | null {
  const base = report ?? EMPTY_REPORT;
  const sections = Array.isArray(base.sections) ? base.sections : [];
  if (sections.some((s) => s.kind === "run" && s.run_id === runId)) return null;
  return {
    ...base,
    sections: [...sections, { kind: "run", run_id: runId, heading: "", include_interpretation: true }],
  };
}

export function reportHasRun(runId: number): boolean {
  const s = loadReport();
  return Array.isArray(s?.sections) && s.sections.some((x) => x.kind === "run" && x.run_id === runId);
}

/** Appends the run to the stored report; "exists" if it is already there (never duplicated). */
export function addRunToReport(runId: number): "added" | "exists" {
  const next = withRunSection(loadReport(), runId);
  if (!next) return "exists";
  saveReport(next);
  return "added";
}
