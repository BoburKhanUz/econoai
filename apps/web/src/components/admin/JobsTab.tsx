"use client";

import { useRef, useState } from "react";

import { useAdminData, when } from "@/components/admin/useAdminData";
import { IconChevronDown, IconRefresh } from "@/components/ui/icons";
import { uz } from "@/i18n/uz";
import { api, type JobStatus } from "@/lib/api";

const t = uz.admin;
const j = t.jobs;
const STATUSES: JobStatus[] = ["failed", "queued", "running", "succeeded"];

/** Background jobs with their errors (latest 50). Payloads are never shown. */
export function JobsTab({ active }: { active: boolean }) {
  const [status, setStatus] = useState<JobStatus | "">("");
  const statusRef = useRef<JobStatus | "">("");
  const { data, error, busy, reload } = useAdminData(active, () => api.adminJobs(statusRef.current || undefined));

  return (
    <div className="tab-body">
      <section aria-label={j.title}>
        <header className="admin-head">
          <p>{j.intro}</p>
          <button type="button" className="ghost" onClick={() => void reload()} disabled={busy}>
            <IconRefresh size={16} />
            {busy ? t.loading : t.refresh}
          </button>
        </header>
        <label className="admin-filter picker">
          {j.filter}:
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
          <IconChevronDown size={14} />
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
          <div className="admin-scroll">
            <table className="admin-table" data-testid="admin-jobs">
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
                    <td className="num" data-label={j.cols.id}>
                      {row.id}
                    </td>
                    <td className="admin-key">{j.types[row.type] ?? row.type}</td>
                    <td data-label={j.cols.status} data-testid="job-status">
                      <span className={row.status === "failed" ? "admin-problem" : undefined}>{j.statuses[row.status] ?? row.status}</span>
                    </td>
                    <td className="num" data-label={j.cols.attempts}>
                      {row.attempts}/{row.max_attempts}
                    </td>
                    <td data-label={j.cols.owner}>{row.owner_email ?? j.noOwner}</td>
                    <td data-label={j.cols.created} className="admin-when">{when(row.created_at, "")}</td>
                    <td className="job-error" data-label={row.error && j.cols.error}>
                      {row.error}
                    </td>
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
