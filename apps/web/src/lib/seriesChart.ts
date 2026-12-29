// Numbers behind the line chart of a run (components/analysis/SeriesChart.tsx): pure, no drawing.
// Every point comes from the stored result (`result.series`); only axis ticks are made here.
import { uz } from "@/i18n/uz";
import type { AnalysisRun, ResultSeries } from "@/lib/api";

const t = uz.analysis.chart;
const UNITS: [number, string][] = [
  [1e12, t.trillion],
  [1e9, t.billion],
  [1e6, t.million],
];
/** The unit already counts in thousands or millions («mlrd so‘m»): scaling again would read «mln mlrd so‘m». */
const SCALED = /ming|mln|mlrd|trln|million|milliard|billion|thousand/i;

/** Large values are drawn as «150» with «mlrd» in the caption, as in the charts of the Word report. */
export function scaleOf(max: number, unit = ""): { size: number; unit: string | null } {
  const u = SCALED.test(unit) ? undefined : UNITS.find(([size]) => max >= size);
  return u ? { size: u[0], unit: u[1] } : { size: 1, unit: null };
}

/** Short text of a value on the chart (tables and the tooltip show the full number). */
export function shortNumber(v: number, size = 1): string {
  const n = v / size;
  const a = Math.abs(n);
  const s = String(Number(n.toFixed(a >= 100 ? 0 : a >= 10 ? 1 : 2)));
  return a >= 10_000 ? s.replace(/\B(?=(\d{3})+$)/g, "\u00a0") : s;
}

/** Round axis ticks covering [lo, hi]. A series of positive values that at least doubles starts from zero. */
export function axisTicks(lo: number, hi: number, count = 4): number[] {
  if (lo >= 0 && lo <= hi / 2) lo = 0;
  if (lo === hi) {
    const pad = Math.abs(lo) / 10 || 1;
    lo -= pad;
    hi += pad;
  }
  const raw = (hi - lo) / count;
  const power = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 2.5, 5, 10].map((m) => m * power).find((s) => s >= raw * 0.999) ?? 10 * power;
  const out: number[] = [];
  for (let i = Math.floor(lo / step + 1e-9); ; i++) {
    out.push(Number((i * step).toPrecision(12)));
    if (i * step >= hi - step * 1e-9) return out;
  }
}

/** Positions on the time axis: real distances for years (a missing year leaves a gap), equal steps otherwise. */
export function xPositions(labels: (string | number)[]): number[] {
  const years = labels.map((l) => (/^\d{4}$/.test(String(l)) ? Number(l) : NaN));
  const rising = years.every((y, i) => Number.isFinite(y) && (i === 0 || y > years[i - 1]));
  return rising ? years : labels.map((_, i) => i);
}

/** Labels to write under the axis, at most `max`: round years (2015, 2020), else evenly spread with the last one. */
export function shownTicks(labels: (string | number)[], max: number): number[] {
  const n = labels.length;
  const years = xPositions(labels);
  if (years[0] > 1000) {
    const span = years[n - 1] - years[0];
    const step = [1, 2, 5, 10, 20, 50].find((s) => span / s < max) ?? 100;
    const round = labels.flatMap((_, i) => (years[i] % step === 0 ? [i] : []));
    if (round.length > 1) return round;
  }
  const step = Math.max(1, Math.ceil((n - 1) / Math.max(1, max - 1)));
  const out: number[] = [];
  for (let i = n - 1; i >= 0; i -= step) out.unshift(i);
  return out;
}

/** «joriy narxlarda, AQSh dollari» drawn in billions → «joriy narxlarda, mlrd AQSh dollari». */
export function scaledUnit(scale: string | null, unit: string): string {
  if (!scale) return unit;
  const at = unit.lastIndexOf(", ");
  return at < 0 ? [scale, unit].filter(Boolean).join(" ") : `${unit.slice(0, at)}, ${scale} ${unit.slice(at + 2)}`;
}

/**
 * Column labels («Yalpi ichki mahsulot — O‘zbekiston, AQSh dollari») split into what all lines share (the caption
 * and the unit) and what tells them apart (the legend).
 */
export function captionOf(labels: string[]): { title: string; unit: string; names: string[] } {
  const comma = (s: string) => {
    const i = s.indexOf(", ");
    return i < 0 ? [s, ""] : [s.slice(0, i), s.slice(i + 2)];
  };
  const parts = labels.map(comma);
  const unit = parts.every((p) => p[1] === parts[0][1]) ? parts[0][1] : "";
  const names = parts.map((p, i) => (unit ? p[0] : labels[i]));
  if (names.length === 1) return { title: names[0], unit, names };
  const heads = names.map((s) => s.split(" — ")[0]);
  const shared = names.every((s, i) => s.includes(" — ") && heads[i] === heads[0]);
  return shared ? { title: heads[0], unit, names: names.map((s) => s.slice(heads[0].length + 3)) } : { title: "", unit, names };
}

export interface ChartLine {
  name: string;
  y: (number | null)[];
  lower?: (number | null)[];
  upper?: (number | null)[];
  /** a forecast: dashed, drawn on from the last actual point `join` */
  dashed?: boolean;
  join?: number;
}

/** One plot with one scale. Columns in different units get a plot each, never a second axis. */
export interface ChartPanel {
  title: string;
  unit: string;
  labels: (string | number)[];
  lines: ChartLine[];
  /** name of the shaded area */
  band?: string;
}

const MAX_TOGETHER = 3;
const drawable = (l: ChartLine) => l.y.filter((v) => v !== null).length > 1;

function forecastPanel(run: AnalysisRun, series: ResultSeries[], names: Record<string, string>): ChartPanel[] {
  const history = series.find((s) => s.name === "history");
  const ahead = series.find((s) => s.name === "forecast");
  if (!history?.y.length || !ahead?.y.length) return [];
  const before = history.x.map(() => null);
  const column = String(run.params.value ?? "");
  const { title, unit } = captionOf([names[column] ?? column]);
  const level = run.result?.summary.confidence;
  return [
    {
      title,
      unit,
      labels: [...history.x, ...ahead.x],
      band: t.band(typeof level === "number" ? level : null),
      lines: [
        { name: t.actual, y: [...history.y, ...ahead.x.map(() => null)] },
        {
          name: t.forecast,
          y: [...before, ...ahead.y],
          lower: ahead.lower ? [...before, ...ahead.lower] : undefined,
          upper: ahead.upper ? [...before, ...ahead.upper] : undefined,
          dashed: true,
          join: history.x.length - 1,
        },
      ],
    },
  ];
}

/** The line charts of a run the page draws itself (a forecast, a change over time); null: another picture is used. */
export function chartPanels(run: AnalysisRun, names: Record<string, string>): ChartPanel[] | null {
  const series = run.result?.series ?? [];
  if (series.length === 0) return null;
  if (run.tool === "forecast") {
    const panels = forecastPanel(run, series, names);
    return panels.length ? panels : null;
  }
  if (run.tool !== "dynamics") return null;
  const shown = series.map((s) => ({ s, label: names[s.name] ?? s.name }));
  const together = series.length === 1 || (series.length <= MAX_TOGETHER && run.params.same_unit === true);
  const panels = (together ? [shown] : shown.map((x) => [x])).map((group): ChartPanel => {
    const labels = [...new Set(group.flatMap(({ s }) => s.x))].sort((a, b) =>
      typeof a === "number" && typeof b === "number" ? a - b : String(a).localeCompare(String(b)),
    );
    const caption = captionOf(group.map((x) => x.label));
    return {
      title: caption.title,
      unit: caption.unit,
      labels,
      lines: group.map(({ s }, i) => {
        const at = new Map(s.x.map((x, j) => [x, s.y[j]]));
        return { name: caption.names[i], y: labels.map((x) => at.get(x) ?? null) };
      }),
    };
  });
  // A single value is a sentence and a table row, not a line.
  const lines = panels.filter((p) => p.lines.some(drawable));
  return lines.length ? lines : null;
}
