"use client";

import { useState } from "react";

import { uz } from "@/i18n/uz";
import type { AdminActivityDay } from "@/lib/api";

const t = uz.admin.overview;

const total = (d: AdminActivityDay) => d.analysis + d.chat + d.documents + d.datasets + d.research;
const dayLabel = (iso: string) => `${iso.slice(8, 10)}.${iso.slice(5, 7)}`;

/** Actions per day, each bar with its number; the table view gives the breakdown by kind. */
export function ActivityChart({ days, note }: { days: AdminActivityDay[]; note: string }) {
  const [table, setTable] = useState(false);
  if (days.length === 0) return null;
  const max = Math.max(1, ...days.map(total));

  return (
    <div data-testid="admin-activity">
      <div className="activity-note">
        <p>{note}</p>
        <button type="button" className="link" aria-pressed={table} onClick={() => setTable(!table)}>
          {table ? t.showChart : t.showTable}
        </button>
      </div>
      {table ? (
        <div className="admin-scroll">
          <table className="admin-table" data-testid="admin-activity-table">
            <caption className="sr-only">{t.activityTitle}</caption>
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
                  {(["chat", "analysis", "documents", "datasets", "research"] as const).map((k) => (
                    <td key={k} className={d[k] === 0 ? "num zero" : "num"} data-label={t.cols[k]}>
                      {d[k]}
                    </td>
                  ))}
                  <td className="num" data-label={t.cols.total}>
                    {total(d)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <ol className="activity-bars" aria-label={t.chartLabel}>
          {days.map((d) => {
            const n = total(d);
            return (
              <li key={d.day}>
                <span className="sr-only">{t.barLabel(dayLabel(d.day), n)}</span>
                <span className="activity-plot" aria-hidden="true">
                  {n > 0 && <b>{n}</b>}
                  <i style={{ height: `${(n / max) * 100}%` }} />
                </span>
                <span className="activity-day" aria-hidden="true">
                  {dayLabel(d.day)}
                </span>
              </li>
            );
          })}
        </ol>
      )}
    </div>
  );
}
