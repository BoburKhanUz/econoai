// Example questions for the analysis AI assistant, built from the open dataset's own columns (UX-1).
// Only column names are used; no value is invented. Clicking an example only fills the input.
import { uz } from "@/i18n/uz";
import type { DatasetColumn } from "@/lib/api";

const TIME_NAME = /yil|year|sana|date|davr|period/i;

/** Same guesses as the manual tool form: numeric columns and a time-like column (integer/date named like a year). */
function columnRoles(columns: DatasetColumn[]) {
  const timeLike = columns.filter((c) => c.type !== "text" && c.type !== "numeric").map((c) => c.name);
  const time = timeLike.find((c) => TIME_NAME.test(c)) ?? null;
  const numeric = columns
    .filter((c) => (c.type === "integer" || c.type === "numeric") && c.name !== time)
    .map((c) => c.name);
  return { time, numeric };
}

/** Up to three questions: descriptive statistics, a forecast (needs a time column), a correlation (needs two columns). */
export function analysisExamples(columns: DatasetColumn[]): string[] {
  const ex = uz.analysis.examples;
  const { time, numeric } = columnRoles(columns);
  if (numeric.length === 0) return [];
  const out = [ex.describe(numeric.slice(0, 3).join(", "))];
  if (time) out.push(ex.forecast(numeric[0]));
  if (numeric.length >= 2) out.push(ex.correlation(numeric[0], numeric[1]));
  return out;
}
