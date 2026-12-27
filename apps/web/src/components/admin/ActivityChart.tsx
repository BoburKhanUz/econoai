"use client";

import { useState } from "react";

import { uz } from "@/i18n/uz";
import type { AdminActivityDay } from "@/lib/api";

const t = uz.admin.overview;
const W = 640;
const H = 200;
const PAD = { top: 22, right: 8, bottom: 26, left: 36 };

const total = (d: AdminActivityDay) => d.analysis + d.chat + d.documents + d.datasets + d.research;
const dayLabel = (iso: string) => `${iso.slice(8, 10)}.${iso.slice(5, 7)}`;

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

/** Actions per day (single series); the table view gives the breakdown by kind. */
export function ActivityChart({ days }: { days: AdminActivityDay[] }) {
  const [active, setActive] = useState<number | null>(null);
  const [table, setTable] = useState(false);
  if (days.length === 0) return null;
  const max = niceMax(Math.max(...days.map(total)));
  const plotW = W - PAD.left - PAD.right;
  const plotH = H - PAD.top - PAD.bottom;
  const slot = plotW / days.length;
  const barW = Math.max(4, Math.min(28, slot - 2));
  const yOf = (v: number) => PAD.top + plotH - (v / max) * plotH;

  return (
    <div className="trend" data-testid="admin-activity">
      <div className="trend-tools">
        <button type="button" className="link small" aria-pressed={table} onClick={() => setTable(!table)}>
          {table ? t.showChart : t.showTable}
        </button>
      </div>
      {table ? (
        <div className="table-wrap">
          <table className="data-table" data-testid="admin-activity-table">
            <caption>{t.activityTitle}</caption>
            <thead>
              <tr>
                <th scope="col">{t.cols.day}</th>
                {(["chat", "analysis", "documents", "datasets", "research", "total"] as const).map((k) => (
                  <th key={k} scope="col" className="num">
                    {t.cols[k]}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {days.map((d) => (
                <tr key={d.day}>
                  <td>{dayLabel(d.day)}</td>
                  <td className="num">{d.chat}</td>
                  <td className="num">{d.analysis}</td>
                  <td className="num">{d.documents}</td>
                  <td className="num">{d.datasets}</td>
                  <td className="num">{d.research}</td>
                  <td className="num">{total(d)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <svg className="trend-chart" viewBox={`0 0 ${W} ${H}`} role="group" aria-label={t.chartLabel} onMouseLeave={() => setActive(null)}>
          {[0, 1, 2, 3, 4].map((i) => {
            const v = (max / 4) * i;
            const y = yOf(v);
            return (
              <g key={i} aria-hidden="true">
                <line x1={PAD.left} x2={W - PAD.right} y1={y} y2={y} className={i === 0 ? "trend-axis" : "trend-grid"} />
                <text x={PAD.left - 6} y={y + 4} textAnchor="end" className="trend-label">
                  {v}
                </text>
              </g>
            );
          })}
          {days.map((d, i) => {
            const n = total(d);
            const cx = PAD.left + slot * i + slot / 2;
            const top = yOf(n);
            const h = PAD.top + plotH - top;
            const on = active === i;
            const label = t.barLabel(dayLabel(d.day), n);
            return (
              <g
                key={d.day}
                role="img"
                aria-label={label}
                tabIndex={0}
                className="trend-bar"
                onMouseEnter={() => setActive(i)}
                onFocus={() => setActive(i)}
                onBlur={() => setActive(null)}
              >
                <title>{label}</title>
                <rect x={cx - slot / 2} y={PAD.top} width={slot} height={plotH} className="trend-hit" />
                {h > 0 && <path d={barPath(cx - barW / 2, top, barW, h)} className={on ? "trend-fill trend-fill-on" : "trend-fill"} />}
                {(i % 2 === 1 || i === days.length - 1) && (
                  <text x={cx} y={H - 8} textAnchor="middle" className="trend-label" aria-hidden="true">
                    {dayLabel(d.day)}
                  </text>
                )}
                {on && (
                  <text x={cx} y={Math.max(12, top - 6)} textAnchor="middle" className="trend-value" aria-hidden="true">
                    {n}
                  </text>
                )}
              </g>
            );
          })}
        </svg>
      )}
    </div>
  );
}
