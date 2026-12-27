"use client";

import { useRef, useState } from "react";

import { useAdminData, when } from "@/components/admin/useAdminData";
import { uz } from "@/i18n/uz";
import { api, type JobStatus } from "@/lib/api";

const t = uz.admin;
const j = t.jobs;
const STATUSES: JobStatus[] = ["failed", "queued", "running", "succeeded"];
const BADGE: Record<string, string> = {
  failed: "badge doc-failed",
  queued: "badge badge-muted",
  running: "badge badge-cloud",
  succeeded: "badge badge-ok",
};

/** Background jobs with their errors (latest 50). Payloads are never shown. */
export function JobsTab({ active }: { active: boolean }) {
  const [status, setStatus] = useState<JobStatus | "">("");
  const statusRef = useRef<JobStatus | "">("");
  const { data, error, busy, reload } = useAdminData(active, () => api.adminJobs(statusRef.current || undefined));

  return (
    <div className="tab-body">
      <section className="card" aria-labelledby="admin-jobs-title">
        <header className="card-header">
          <h2 id="admin-jobs-title">{j.title}</h2>
          <button type="button" className="secondary small-button" onClick={() => void reload()} disabled={busy}>
            {busy ? t.loading : t.refresh}
          </button>
        </header>
        <p className="muted small">{j.intro}</p>
        <label className="field admin-filter">
          {j.filter}
          <select
            value={status}
            data-testid="admin-jobs-filter"
            onChange={(e) => {
              const next = e.target.value as JobStatus | "";
              setStatus(next);
              statusRef.current = next;
              void reload();
            }}
          >
            <option value="">{j.all}</option>
            {STATUSES.map((s) => (
              <option key={s} value={s}>
                {j.statuses[s]}
              </option>
            ))}
          </select>
        </label>
        {error && (
          <p className="error" role="alert">
            {error}
          </p>
        )}
        {data === null && !error && (
          <p className="muted" role="status">
            {t.loading}
          </p>
        )}
        {data && data.length === 0 && <p className="muted">{j.empty}</p>}
        {data && data.length > 0 && (
          <div className="table-wrap">
            <table className="data-table" data-testid="admin-jobs">
              <caption className="sr-only">{j.caption}</caption>
              <thead>
                <tr>
                  <th scope="col" className="num">{j.cols.id}</th>
                  <th scope="col">{j.cols.type}</th>
                  <th scope="col">{j.cols.status}</th>
                  <th scope="col" className="num">{j.cols.attempts}</th>
                  <th scope="col">{j.cols.owner}</th>
                  <th scope="col">{j.cols.created}</th>
                  <th scope="col">{j.cols.error}</th>
                </tr>
              </thead>
              <tbody>
                {data.map((row) => (
                  <tr key={row.id} data-testid={`job-row-${row.id}`}>
                    <td className="num">{row.id}</td>
                    <td>{j.types[row.type] ?? row.type}</td>
                    <td>
                      <span className={BADGE[row.status] ?? "badge badge-muted"}>{j.statuses[row.status] ?? row.status}</span>
                    </td>
                    <td className="num">
                      {row.attempts}/{row.max_attempts}
                    </td>
                    <td>{row.owner_email ?? j.noOwner}</td>
                    <td>{when(row.created_at, "")}</td>
                    <td className="job-error">{row.error ?? ""}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
