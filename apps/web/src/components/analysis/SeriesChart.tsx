"use client";

import { useLayoutEffect, useRef, useState } from "react";

import { uz } from "@/i18n/uz";
import { formatNumber } from "@/lib/formatNumber";
import { axisTicks, scaledUnit, scaleOf, shortNumber, shownTicks, xPositions, type ChartLine, type ChartPanel } from "@/lib/seriesChart";

const t = uz.analysis.chart;
const TOP = 22;
const BOTTOM = 28;
/** about the width of one digit at the 12px label size, to leave room for labels before they are drawn */
const DIGIT = 7;

type XY = [number, number];
const path = (pts: XY[]) => pts.map(([x, y], i) => `${i ? "L" : "M"}${x.toFixed(1)} ${y.toFixed(1)}`).join("");

/** Runs of neighbouring values: a missing period leaves a gap instead of a line across it. */
function segments(y: (number | null)[], at: (i: number, v: number) => XY): XY[][] {
  const out: XY[][] = [];
  let open: XY[] | null = null;
  y.forEach((v, i) => {
    if (v === null) {
      open = null;
      return;
    }
    if (!open) out.push((open = []));
    open.push(at(i, v));
  });
  return out;
}

const lastIndex = (y: (number | null)[]) => y.reduce<number>((last, v, i) => (v === null ? last : i), -1);

/** One plot: one scale, up to three lines, the exact values under the pointer (or the arrow keys). */
function Panel({ panel, first }: { panel: ChartPanel; first: boolean }) {
  const box = useRef<HTMLDivElement | null>(null);
  const [width, setWidth] = useState(0);
  const [active, setActive] = useState<number | null>(null);

  useLayoutEffect(() => {
    const el = box.current;
    if (!el) return;
    const measure = () => setWidth(el.clientWidth);
    measure();
    const seen = new ResizeObserver(measure);
    seen.observe(el);
    return () => seen.disconnect();
  }, []);

  const { labels, lines } = panel;
  const values = lines.flatMap((l) => [...l.y, ...(l.lower ?? []), ...(l.upper ?? [])]).filter((v): v is number => v !== null);
  const scale = scaleOf(Math.max(...values.map(Math.abs)), panel.unit);
  const short = (v: number) => shortNumber(v, scale.size);
  const ticks = axisTicks(Math.min(...values) / scale.size, Math.max(...values) / scale.size).map((v) => v * scale.size);
  const ends = lines.map((l) => {
    const i = lastIndex(l.y);
    return { i, v: l.y[i] ?? 0 };
  });

  const height = Math.round(Math.min(320, Math.max(220, width * 0.42)));
  const left = Math.max(...ticks.map((v) => short(v).length)) * DIGIT + 12;
  const right = Math.max(...ends.map((e) => short(e.v).length)) * DIGIT + 16;
  const xs = xPositions(labels);
  const span = xs[xs.length - 1] - xs[0] || 1;
  const x = (i: number) => left + ((xs[i] - xs[0]) / span) * Math.max(0, width - left - right);
  const lo = ticks[0];
  const hi = ticks[ticks.length - 1];
  const y = (v: number) => TOP + (1 - (v - lo) / (hi - lo)) * (height - TOP - BOTTOM);
  const at = (i: number, v: number): XY => [x(i), y(v)];

  /** A forecast starts at the last actual point, so the line reads as one. */
  const joined = (l: ChartLine) => {
    if (l.join === undefined) return l;
    const from = lines[0].y[l.join];
    const put = (ys: (number | null)[]) => ys.map((v, i) => (i === l.join ? from : v));
    return { ...l, y: put(l.y), lower: l.lower && put(l.lower), upper: l.upper && put(l.upper) };
  };

  // Labels at the line ends, unless two would touch: the legend and the values under the pointer say the rest.
  const placed: number[] = [];
  const endLabels = ends.map((e, k) => {
    if (e.i < 0) return null;
    const py = y(e.v);
    // The last actual value stands above its point, clear of the forecast that goes on from there.
    const inner = e.i < labels.length - 1;
    if (!inner && placed.some((p) => Math.abs(p - py) < 15)) return null;
    if (!inner) placed.push(py);
    return { k, x: x(e.i) + (inner ? -6 : 9), y: inner ? py - 9 : py + 4, inner, text: short(e.v) };
  });

  const maxLabel = Math.max(...labels.map((l) => String(l).length)) * DIGIT + 18;
  const xTicks = shownTicks(labels, Math.max(2, Math.floor((width - left - right) / maxLabel)));

  const nearest = (clientX: number) => {
    const px = clientX - (box.current?.getBoundingClientRect().left ?? 0);
    let best = 0;
    for (let i = 1; i < labels.length; i++) if (Math.abs(x(i) - px) < Math.abs(x(best) - px)) best = i;
    setActive(best);
  };
  const shown =
    active === null
      ? []
      : lines
          .map((l, k) => ({ l, k, v: l.y[active], lower: l.lower?.[active], upper: l.upper?.[active] }))
          .filter((p): p is typeof p & { v: number } => p.v !== null);
  const unit = scaledUnit(scale.unit, panel.unit);
  const name = [panel.title || lines.map((l) => l.name).join(", "), `${labels[0]}–${labels[labels.length - 1]}`].join(", ");

  return (
    <figure className="plot">
      {(panel.title || unit) && (
        <figcaption>
          {panel.title && <strong>{panel.title}</strong>}
          {unit && <span>{unit}</span>}
        </figcaption>
      )}
      {lines.length > 1 && (
        <ul className="plot-legend">
          {lines.map((l, k) => (
            <li key={l.name}>
              <i className={`plot-key plot-c${l.dashed ? 0 : k}`} data-dashed={l.dashed} aria-hidden="true" />
              {l.name}
            </li>
          ))}
          {panel.band && lines.some((l) => l.lower) && (
            <li>
              <i className="plot-key-band" aria-hidden="true" />
              {panel.band}
            </li>
          )}
        </ul>
      )}
      <div ref={box} className="plot-box" style={{ height }}>
        <div
          role="img"
          aria-label={t.label(name)}
          tabIndex={0}
          onPointerMove={(e) => nearest(e.clientX)}
          onPointerDown={(e) => nearest(e.clientX)}
          onPointerLeave={() => setActive(null)}
          onBlur={() => setActive(null)}
          onKeyDown={(e) => {
            const step = e.key === "ArrowLeft" ? -1 : e.key === "ArrowRight" ? 1 : 0;
            if (!step) return;
            e.preventDefault();
            setActive((i) => Math.min(labels.length - 1, Math.max(0, i === null ? (step > 0 ? 0 : labels.length - 1) : i + step)));
          }}
          data-testid={first ? "chart" : undefined}
        >
          {width > 0 && (
            <svg width={width} height={height} aria-hidden="true">
              {ticks.map((v) => (
                <g key={v}>
                  <line x1={left} x2={width - right} y1={y(v)} y2={y(v)} className={v === 0 ? "plot-zero" : "plot-grid"} />
                  <text x={left - 8} y={y(v) + 4} textAnchor="end" className="plot-tick">
                    {short(v)}
                  </text>
                </g>
              ))}
              {xTicks.map((i) => (
                <text key={i} x={x(i)} y={height - 8} textAnchor="middle" className="plot-tick">
                  {labels[i]}
                </text>
              ))}
              {active !== null && <line x1={x(active)} x2={x(active)} y1={TOP} y2={height - BOTTOM} className="plot-cross" />}
              {lines.map((line, k) => {
                const l = joined(line);
                const upper = l.upper && segments(l.upper, at)[0];
                const lower = l.lower && segments(l.lower, at)[0];
                return (
                  <g key={line.name} className={`plot-c${line.dashed ? 0 : k}`}>
                    {upper && lower && <path d={`${path(upper)}${path([...lower].reverse()).replace("M", "L")}Z`} className="plot-band" />}
                    {segments(l.y, at).map((pts, i) =>
                      pts.length > 1 ? (
                        <path key={i} d={path(pts)} className="plot-line" data-dashed={line.dashed} />
                      ) : (
                        <circle key={i} cx={pts[0][0]} cy={pts[0][1]} r={3} className="plot-dot" />
                      ),
                    )}
                  </g>
                );
              })}
              {ends.map(
                (e, k) =>
                  e.i >= 0 && (
                    <circle key={k} cx={x(e.i)} cy={y(e.v)} r={4.5} className={`plot-dot plot-c${lines[k].dashed ? 0 : k}`} />
                  ),
              )}
              {endLabels.map(
                (l) =>
                  l && (
                    <text key={l.k} x={l.x} y={l.y} textAnchor={l.inner ? "end" : "start"} className="plot-end">
                      {l.text}
                    </text>
                  ),
              )}
              {active !== null &&
                shown.map((p) => <circle key={p.k} cx={x(active)} cy={y(p.v)} r={4.5} className={`plot-dot plot-c${p.l.dashed ? 0 : p.k}`} />)}
            </svg>
          )}
        </div>
        {active !== null && shown.length > 0 && (
          <div
            className="plot-tip"
            data-side={x(active) > width / 2 ? "left" : "right"}
            style={{ left: x(active) }}
            role="status"
            data-testid="chart-tip"
          >
            <span className="plot-tip-x">{labels[active]}</span>
            {shown.map((p) => (
              <span key={p.k}>
                <i className={`plot-key plot-c${p.l.dashed ? 0 : p.k}`} data-dashed={p.l.dashed} aria-hidden="true" />
                <b>{formatNumber(p.v)}</b> {lines.length > 1 && p.l.name}
                {typeof p.lower === "number" && typeof p.upper === "number" && (
                  <small>{t.range(formatNumber(p.lower), formatNumber(p.upper))}</small>
                )}
              </span>
            ))}
          </div>
        )}
      </div>
    </figure>
  );
}

/** Line charts of a stored result, drawn from its own numbers: readable on a phone and in dark mode. */
export function SeriesChart({ panels }: { panels: ChartPanel[] }) {
  return (
    <div className="plots" data-many={panels.length > 1}>
      {panels.map((p, i) => (
        <Panel key={i} panel={p} first={i === 0} />
      ))}
    </div>
  );
}
