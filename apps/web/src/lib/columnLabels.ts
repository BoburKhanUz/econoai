// What a dataset column means (SIAT imports name columns `siat_<id>`, ADR-019). The name and unit come only from
// the dataset's stored source metadata (`provenance.indicator_meta`), as in the backend's
// `app/datasets/column_labels.py`: nothing is guessed, a column without metadata gets no label.
import type { DatasetInfo } from "@/lib/api";

const MAX_LABEL_CHARS = 200;

const squash = (s: string) => s.split(/\s+/).filter(Boolean).join(" ");

/** {column: "indicator name, unit"} for the dataset's columns that carry source metadata. */
export function columnLabels(
  ds: Pick<DatasetInfo, "columns" | "provenance"> | null,
): Record<string, string> {
  const meta = ds?.provenance?.indicator_meta;
  if (!meta || typeof meta !== "object" || Array.isArray(meta)) return {};
  const names = new Set(ds.columns.map((c) => c.name));
  const out: Record<string, string> = {};
  for (const m of Object.values(meta as Record<string, unknown>)) {
    if (!m || typeof m !== "object") continue;
    const raw = m as Record<string, unknown>;
    // An indicator the program chose has an Uzbek name next to the source's own (World Bank: English only).
    const column = raw.column;
    const name = raw.label_uz || raw.name;
    const unit = raw.unit_uz || raw.unit;
    if (raw.columns && typeof raw.columns === "object") {
      // One indicator of several countries: a column for each.
      for (const [c, text] of Object.entries(raw.columns))
        if (names.has(c) && typeof text === "string")
          out[c] = `${text}${typeof unit === "string" && unit ? `, ${unit}` : ""}`.slice(0, MAX_LABEL_CHARS);
      continue;
    }
    if (
      typeof column !== "string" ||
      !names.has(column) ||
      typeof name !== "string" ||
      !name.trim()
    )
      continue;
    let label = squash(name);
    if (typeof unit === "string" && unit.trim()) label += `, ${squash(unit)}`;
    out[column] = label.slice(0, MAX_LABEL_CHARS);
  }
  return out;
}

/** Option text for a column picker: "Indicator, unit (siat_1299)"; the bare name when it has no label. */
export function columnOption(
  column: string,
  labels: Record<string, string>,
): string {
  const label = labels[column];
  return label ? `${label} (${column})` : column;
}

/** Columns a run's parameters refer to, in order, without repeats. */
export function usedColumns(params: Record<string, unknown>): string[] {
  const out: string[] = [];
  for (const key of ["y", "x", "columns", "value", "entity", "time"]) {
    const v = params[key];
    for (const c of Array.isArray(v) ? v : [v])
      if (typeof c === "string" && c && !out.includes(c)) out.push(c);
  }
  return out;
}
