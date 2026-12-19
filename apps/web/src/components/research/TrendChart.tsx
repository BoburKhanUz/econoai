"use client";

import { useId, useState } from "react";

import { uz } from "@/i18n/uz";
import type { TrendYear } from "@/lib/api";

const t = uz.research.topics;

const W = 640;
const H = 220;
const PAD = { top: 22, right: 8, bottom: 26, left: 48 };

/** Round the axis maximum up to 1, 2, 2.5 or 5 × 10^k so the four gridlines get even labels. */
function niceMax(v: number): number {
  if (v <= 4) return 4;
  const step = v / 4;
  const mag = 10 ** Math.floor(Math.log10(step));
  const nice = [1, 2, 2.5, 5, 10].find((m) => m * mag >= step) ?? 10;
  return nice * mag * 4;
}

/** Bar path with 4px rounded top corners, anchored flat on the baseline. */
function barPath(x: number, y: number, w: number, h: number): string {
  const r = Math.min(4, w / 2, h);
  return `M${x},${y + h}V${y + r}Q${x},${y} ${x + r},${y}H${x + w - r}Q${x + w},${y} ${x + w},${y + r}V${y + h}Z`;
}

/** Diagonal hatch for the unfinished year (texture, so "partial" is not carried by color alone). */
function Hatch({ id }: { id: string }) {
  return (
    <defs>
      <pattern id={id} width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
        <rect width="6" height="6" className="trend-partial-bg" />
        <line x1="0" y1="0" x2="0" y2="6" className="trend-hatch" strokeWidth="2.5" />
      </pattern>
    </defs>
  );
}

const fmt = (n: number) => n.toLocaleString("uz");

/** Yearly publication counts (OpenAlex) as a single-series bar chart; the unfinished year is hatched. */
export function TrendChart({ years }: { years: TrendYear[] }) {
  const id = useId().replace(/:/g, "");
  const [active, setActive] = useState<number | null>(null);
  const [table, setTable] = useState(false);
  if (years.length === 0) return null;

  const max = niceMax(Math.max(...years.map((y) => y.count)));
  const plotW = W - PAD.left - PAD.right;
  const plotH = H - PAD.top - PAD.bottom;
  const slot = plotW / years.length;
  const barW = Math.max(4, Math.min(36, slot - 2));
  const labelEvery = years.length > 24 ? 5 : years.length > 14 ? 2 : 1;
  const yOf = (v: number) => PAD.top + plotH - (v / max) * plotH;
  const partial = years.find((y) => y.partial);
  const first = years[0].year;
  const last = years[years.length - 1].year;

  return (
    <div className="trend" data-testid="trend">
      <div className="trend-tools">
        <button type="button" className="link small" aria-pressed={table} onClick={() => setTable(!table)} data-testid="trend-table-toggle">
          {table ? t.showChart : t.showTable}
        </button>
      </div>
      {table ? (
        <div className="table-wrap">
          <table className="data-table" data-testid="trend-table">
            <caption>{t.trendTitle}</caption>
            <thead>
              <tr>
                <th scope="col">{t.colYear}</th>
                <th scope="col" className="num">
                  {t.colCount}
                </th>
                <th scope="col">{t.colNote}</th>
              </tr>
            </thead>
            <tbody>
              {years.map((y) => (
                <tr key={y.year}>
                  <td>{y.year}</td>
                  <td className="num">{fmt(y.count)}</td>
                  <td>{y.partial ? t.partial : ""}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <svg
          className="trend-chart"
          viewBox={`0 0 ${W} ${H}`}
          role="group"
          aria-label={t.chartLabel(first, last)}
          onMouseLeave={() => setActive(null)}
        >
          <Hatch id={`hatch-${id}`} />
          {[0, 1, 2, 3, 4].map((i) => {
            const v = (max / 4) * i;
            const y = yOf(v);
            return (
              <g key={i} aria-hidden="true">
                <line x1={PAD.left} x2={W - PAD.right} y1={y} y2={y} className={i === 0 ? "trend-axis" : "trend-grid"} />
                <text x={PAD.left - 6} y={y + 4} textAnchor="end" className="trend-label">
                  {fmt(v)}
                </text>
              </g>
            );
          })}
          {years.map((y, i) => {
            const cx = PAD.left + slot * i + slot / 2;
            const top = yOf(y.count);
            const h = PAD.top + plotH - top;
            const on = active === i;
            const label = t.barLabel(y.year, y.count, y.partial);
            return (
              <g
                key={y.year}
                role="img"
                aria-label={label}
                tabIndex={0}
                className="trend-bar"
                onMouseEnter={() => setActive(i)}
                onFocus={() => setActive(i)}
                onBlur={() => setActive(null)}
                data-testid="trend-bar"
              >
                <title>{label}</title>
                {/* hit target: the whole column, larger than the bar */}
                <rect x={cx - slot / 2} y={PAD.top} width={slot} height={plotH} className="trend-hit" />
                {h > 0 && (
                  <path
                    d={barPath(cx - barW / 2, top, barW, h)}
                    className={y.partial ? "trend-fill-partial" : on ? "trend-fill trend-fill-on" : "trend-fill"}
                    fill={y.partial ? `url(#hatch-${id})` : undefined}
                  />
                )}
                {(i % labelEvery === 0 || i === years.length - 1) && (
                  <text x={cx} y={H - 8} textAnchor="middle" className="trend-label" aria-hidden="true">
                    {labelEvery > 1 ? `’${String(y.year).slice(2)}` : y.year}
                  </text>
                )}
                {on && (
                  <text x={cx} y={Math.max(12, top - 6)} textAnchor="middle" className="trend-value" aria-hidden="true">
                    {fmt(y.count)}
                    {y.partial ? "*" : ""}
                  </text>
                )}
              </g>
            );
          })}
        </svg>
      )}
      {partial && (
        <p className="trend-legend small">
          <svg width="14" height="14" aria-hidden="true" className="trend-swatch">
            <Hatch id={`hatch-legend-${id}`} />
            <rect x="1" y="1" width="12" height="12" rx="3" fill={`url(#hatch-legend-${id})`} className="trend-fill-partial" />
          </svg>
          {t.partialLegend(partial.year)}
        </p>
      )}
    </div>
  );
}
