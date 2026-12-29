"use client";

import type { ReactNode } from "react";

import { ActivityChart } from "@/components/admin/ActivityChart";
import { useAdminData, when } from "@/components/admin/useAdminData";
import { IconRefresh } from "@/components/ui/icons";
import { uz } from "@/i18n/uz";
import { api } from "@/lib/api";

const t = uz.admin;
const o = t.overview;

function Tile({ label, value, sub, alert = false, testId }: { label: string; value: number; sub?: ReactNode; alert?: boolean; testId: string }) {
  return (
    <div data-testid={testId}>
      <p className="stat-value">{value.toLocaleString("uz")}</p>
      <p className="stat-label">{label}</p>
      {sub && <p className={alert ? "stat-sub admin-problem" : "stat-sub"}>{sub}</p>}
    </div>
  );
}

/** Zeros are quieter, so the table shows at a glance who does what. */
function Count({ label, n }: { label: string; n: number }) {
  return (
    <td className={n === 0 ? "num zero" : "num"} data-label={label}>
      {n}
    </td>
  );
}

/** First tab: how the platform is used. Counts only; no user content is fetched. */
export function OverviewTab({ active }: { active: boolean }) {
  const { data, error, busy, reload } = useAdminData(active, async () => {
    const [overview, usage] = await Promise.all([api.adminOverview(), api.adminUsage()]);
    return { overview, usage };
  });

  return (
    <div className="tab-body">
      <div className="admin-head">
        <p>{t.countsOnly}</p>
        <button type="button" className="ghost" onClick={() => void reload()} disabled={busy}>
          <IconRefresh size={16} />
          {busy ? t.loading : t.refresh}
        </button>
      </div>
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      {!data && !error && (
        <p className="muted" role="status">
          {t.loading}
        </p>
      )}
      {data && <OverviewBody {...data} />}
    </div>
  );
}

function OverviewBody({ overview: v, usage }: { overview: import("@/lib/api").AdminOverview; usage: import("@/lib/api").AdminUsageRow[] }) {
  const docs = v.documents;
  const runs = v.research_runs;
  const docTotal = Object.values(docs).reduce((a, b) => a + b, 0);
  const runTotal = Object.values(runs).reduce((a, b) => a + b, 0);
  const failedJobs = v.jobs.failed ?? 0;
  const problems = failedJobs + v.content.answer_errors;
  const tl = o.tiles;
  return (
    <>
      <div className="stat-grid" data-testid="admin-tiles">
        <Tile testId="tile-users" label={tl.users} value={v.users.total} sub={tl.usersSub(v.users.active, v.users.admins)} />
        <Tile testId="tile-week" label={tl.week} value={v.users.logged_in_7d} />
        <Tile testId="tile-questions" label={tl.questions} value={v.content.questions} sub={tl.questionsSub(v.content.conversations)} />
        <Tile testId="tile-analysis" label={tl.analysis} value={v.content.analysis_runs} sub={tl.analysisSub(v.content.analysis_runs_7d)} />
        <Tile testId="tile-documents" label={tl.documents} value={docTotal} sub={tl.documentsSub(docs.ready ?? 0, docs.failed ?? 0)} />
        <Tile testId="tile-datasets" label={tl.datasets} value={v.content.datasets} />
        <Tile testId="tile-saved" label={tl.saved} value={v.content.saved_works} />
        <Tile testId="tile-problems" label={tl.problems} value={problems} sub={tl.problemsSub(failedJobs, v.content.answer_errors)} alert={problems > 0} />
        <Tile testId="tile-online" label={tl.online} value={v.sessions.users} sub={tl.onlineSub(v.sessions.sessions)} />
        <Tile testId="tile-research" label={tl.research} value={runTotal} sub={tl.researchSub(runs.done ?? 0, runs.failed ?? 0)} />
      </div>

      <section aria-labelledby="admin-activity-title">
        <h2 id="admin-activity-title">{o.activityTitle}</h2>
        <ActivityChart days={v.activity} note={o.activityNote(v.activity_time_zone)} />
      </section>

      <section aria-labelledby="admin-usage-title">
        <h2 id="admin-usage-title">{o.usageTitle}</h2>
        <div className="admin-scroll">
          <table className="admin-table" data-testid="admin-usage">
            <caption className="sr-only">{o.usageCaption}</caption>
            <thead>
              <tr>
                <th scope="col">{o.usageCols.user}</th>
                <th scope="col" className="num">{o.usageCols.questions}</th>
                <th scope="col" className="num">{o.usageCols.analysis}</th>
                <th scope="col" className="num">{o.usageCols.datasets}</th>
                <th scope="col" className="num">{o.usageCols.documents}</th>
                <th scope="col" className="num">{o.usageCols.research}</th>
                <th scope="col" className="num">{o.usageCols.saved}</th>
                <th scope="col">{o.usageCols.lastActivity}</th>
              </tr>
            </thead>
            <tbody>
              {usage.map((u) => (
                <tr key={u.id} data-testid={`usage-row-${u.email}`}>
                  <td>
                    <strong>{u.full_name || u.email}</strong>
                    <div className="admin-sub">
                      {[u.full_name && u.email, u.role === "admin" && t.roles.admin, !u.is_active && o.inactiveUser]
                        .filter(Boolean)
                        .join(" · ")}
                    </div>
                  </td>
                  <Count label={o.usageCols.questions} n={u.questions} />
                  <Count label={o.usageCols.analysis} n={u.analysis_runs} />
                  <Count label={o.usageCols.datasets} n={u.datasets} />
                  <Count label={o.usageCols.documents} n={u.documents} />
                  <Count label={o.usageCols.research} n={u.research_runs} />
                  <Count label={o.usageCols.saved} n={u.saved_works} />
                  <td data-label={o.usageCols.lastActivity}>{when(u.last_activity_at, o.noActivity)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </>
  );
}
