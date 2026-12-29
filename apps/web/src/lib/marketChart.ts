// Numbers behind the supply and demand chart (components/chat/MarketChart.tsx): pure, no drawing.
import type { MarketToolData } from "@/lib/api";
import { axisTicks } from "@/lib/seriesChart";

type Curves = NonNullable<MarketToolData["curves"]>;

export interface MarketRow {
  price: number;
  demand: number | null;
  supply: number | null;
}

/** The points of both curves by price, the axes from zero, and where each curve's name goes (its upper end). */
export function marketView({ demand, supply }: Curves) {
  const rows = new Map<number, MarketRow>();
  const add = (key: "demand" | "supply") => ([q, p]: [number, number]) =>
    rows.set(p, { ...(rows.get(p) ?? { price: p, demand: null, supply: null }), [key]: q });
  demand.forEach(add("demand"));
  supply.forEach(add("supply"));
  const all = [...demand, ...supply];
  const top = (pts: [number, number][]) => pts.reduce((a, b) => (b[1] > a[1] ? b : a));
  const low = (pts: [number, number][]) => pts.reduce((a, b) => (b[1] < a[1] ? b : a));
  return {
    qTicks: axisTicks(0, Math.max(...all.map(([q]) => q))),
    pTicks: axisTicks(0, Math.max(...all.map(([, p]) => p))),
    rows: [...rows.values()].sort((a, b) => a.price - b.price),
    // the ends on the right: demand falls to it, supply rises to it
    ends: { demand: low(demand), supply: top(supply) },
  };
}
