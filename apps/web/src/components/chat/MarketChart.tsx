"use client";

import { useLayoutEffect, useRef, useState } from "react";

import { uz } from "@/i18n/uz";
import type { MarketToolData } from "@/lib/api";
import { formatNumber } from "@/lib/formatNumber";
import { marketView } from "@/lib/marketChart";
import { shortNumber } from "@/lib/seriesChart";

const t = uz.chat.market;
const TOP = 26;
const BOTTOM = 46;
const DIGIT = 7;

/**
 * Supply and demand as textbooks draw them: quantity across, price up. Every point is computed by the server; the
 * pointer (or the arrow keys) moves along the price and reads both quantities.
 */
export function MarketChart({ data, curves }: { data: MarketToolData; curves: NonNullable<MarketToolData["curves"]> }) {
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

  const { qTicks, pTicks, rows, ends } = marketView(curves);
  const height = Math.round(Math.min(340, Math.max(240, width * 0.48)));
  const left = Math.max(...pTicks.map((v) => shortNumber(v).length)) * DIGIT + 12;
  const right = 58; // room for «Taklif» at the end of its line
  const qMax = qTicks[qTicks.length - 1];
  const pMax = pTicks[pTicks.length - 1];
  const x = (q: number) => left + (q / qMax) * Math.max(0, width - left - right);
  const y = (p: number) => TOP + (1 - p / pMax) * (height - TOP - BOTTOM);
  const path = (pts: [number, number][]) => pts.map(([q, p], i) => `${i ? "L" : "M"}${x(q).toFixed(1)} ${y(p).toFixed(1)}`).join("");

  const nearest = (clientY: number) => {
    const py = clientY - (box.current?.getBoundingClientRect().top ?? 0);
    let best = 0;
    rows.forEach((r, i) => {
      if (Math.abs(y(r.price) - py) < Math.abs(y(rows[best].price) - py)) best = i;
    });
    setActive(best);
  };
  const row = active === null ? null : rows[active];
  const balance = data.equilibrium ?? [];
  const gaps = (data.prices ?? []).filter((p) => p.state !== "balance");

  return (
    <figure className="plot market-plot" data-testid="market-chart">
      <figcaption>
        <strong>{t.price}</strong>
      </figcaption>
      <div ref={box} className="plot-box" style={{ height }}>
        <div
          role="img"
          aria-label={t.label(data.demand ?? "", data.supply ?? "")}
          tabIndex={0}
          onPointerMove={(e) => nearest(e.clientY)}
          onPointerDown={(e) => nearest(e.clientY)}
          onPointerLeave={() => setActive(null)}
          onBlur={() => setActive(null)}
          onKeyDown={(e) => {
            const step = e.key === "ArrowDown" ? -1 : e.key === "ArrowUp" ? 1 : 0;
            if (!step) return;
            e.preventDefault();
            setActive((i) => Math.min(rows.length - 1, Math.max(0, (i ?? Math.floor(rows.length / 2)) + step)));
          }}
        >
          {width > 0 && (
            <svg width={width} height={height} aria-hidden="true">
              {pTicks.map((v) => (
                <g key={v}>
                  <line x1={left} x2={width - right} y1={y(v)} y2={y(v)} className={v === 0 ? "plot-zero" : "plot-grid"} />
                  <text x={left - 8} y={y(v) + 4} textAnchor="end" className="plot-tick">
                    {shortNumber(v)}
                  </text>
                </g>
              ))}
              {qTicks.map((v) => (
                <text key={v} x={x(v)} y={height - BOTTOM + 18} textAnchor="middle" className="plot-tick">
                  {shortNumber(v)}
                </text>
              ))}
              <text x={width - right} y={height - 6} textAnchor="end" className="plot-tick">
                {t.quantity}
              </text>
              {balance.map((b) => (
                <path
                  key={b.price}
                  d={`M${left} ${y(b.price)}H${x(b.quantity)}V${y(0)}`}
                  className="market-guide"
                />
              ))}
              {(["demand", "supply"] as const).map((k, i) => (
                <g key={k} className={`plot-c${i}`}>
                  <path d={path(curves[k])} className="plot-line" />
                </g>
              ))}
              {(["demand", "supply"] as const).map((k) => (
                <text key={k} x={x(ends[k][0]) + 8} y={y(ends[k][1]) + (k === "demand" ? -6 : 4)} className="plot-end">
                  {t[k]}
                </text>
              ))}
              {gaps.map((g) => (
                <g key={g.price}>
                  <line x1={x(g.demand)} x2={x(g.supply)} y1={y(g.price)} y2={y(g.price)} className="market-gap" />
                  <circle cx={x(g.demand)} cy={y(g.price)} r={4} className="plot-dot plot-c0" />
                  <circle cx={x(g.supply)} cy={y(g.price)} r={4} className="plot-dot plot-c1" />
                  <text x={x((g.demand + g.supply) / 2)} y={y(g.price) - 9} textAnchor="middle" className="plot-end market-halo">
                    {`${t[g.state === "surplus" ? "surplus" : "shortage"]} ${formatNumber(g.gap)}`}
                  </text>
                </g>
              ))}
              {balance.map((b) => (
                <g key={b.price}>
                  <circle cx={x(b.quantity)} cy={y(b.price)} r={5.5} className="market-point" />
                  <text x={x(b.quantity) + 12} y={y(b.price) + 4} className="plot-end market-halo">
                    {`P = ${formatNumber(b.price)}, Q = ${formatNumber(b.quantity)}`}
                  </text>
                </g>
              ))}
              {row && (
                <>
                  <line x1={left} x2={width - right} y1={y(row.price)} y2={y(row.price)} className="plot-cross" />
                  {row.demand !== null && <circle cx={x(row.demand)} cy={y(row.price)} r={4.5} className="plot-dot plot-c0" />}
                  {row.supply !== null && <circle cx={x(row.supply)} cy={y(row.price)} r={4.5} className="plot-dot plot-c1" />}
                </>
              )}
            </svg>
          )}
        </div>
        {row && (
          <div className="plot-tip market-tip" role="status">
            <span className="plot-tip-x">P = {formatNumber(row.price)}</span>
            {(["demand", "supply"] as const).map(
              (k, i) =>
                row[k] !== null && (
                  <span key={k}>
                    <i className={`plot-key plot-c${i}`} aria-hidden="true" />
                    <b>{formatNumber(row[k])}</b> {t[k]}
                  </span>
                ),
            )}
          </div>
        )}
      </div>
    </figure>
  );
}
