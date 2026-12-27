"use client";

import { useEffect } from "react";

import { useAdminData, when } from "@/components/admin/useAdminData";
import { uz } from "@/i18n/uz";
import { api, type AdminAuditEntry } from "@/lib/api";

const t = uz.admin;
const a = t.audit;

function detail(e: AdminAuditEntry): string {
  const d = e.detail;
  const parts: string[] = [];
  if (e.action === "role_changed" && typeof d.old === "string" && typeof d.new === "string") {
    parts.push(a.roleChange(t.roles[d.old] ?? d.old, t.roles[d.new] ?? d.new));
  }
  if (e.action === "user_created" && typeof d.role === "string") parts.push(t.roles[d.role] ?? d.role);
  if (d.temporary_password === true) parts.push(a.temporary);
  if (d.own === true) parts.push(a.ownPassword);
  return parts.join(" · ");
}

/** What admins did to accounts (newest first). `version` changes after an account change on the users tab. */
export function AuditTab({ active, version }: { active: boolean; version: number }) {
  const { data, error, busy, reload } = useAdminData(active, () => api.adminAudit());

  useEffect(() => {
    if (active && version > 0) void reload();
  }, [active, version, reload]);

  return (
    <div className="tab-body">
      <section className="card" aria-labelledby="admin-audit-title">
        <header className="card-header">
          <h2 id="admin-audit-title">{a.title}</h2>
          <button type="button" className="secondary small-button" onClick={() => void reload()} disabled={busy}>
            {busy ? t.loading : t.refresh}
          </button>
        </header>
        <p className="muted small">{a.intro}</p>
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
        {data && data.length === 0 && <p className="muted">{a.empty}</p>}
        {data && data.length > 0 && (
          <div className="table-wrap">
            <table className="data-table" data-testid="admin-audit">
              <caption className="sr-only">{a.caption}</caption>
              <thead>
                <tr>
                  <th scope="col">{a.cols.when}</th>
                  <th scope="col">{a.cols.actor}</th>
                  <th scope="col">{a.cols.action}</th>
                  <th scope="col">{a.cols.target}</th>
                  <th scope="col">{a.cols.detail}</th>
                </tr>
              </thead>
              <tbody>
                {data.map((e) => (
                  <tr key={e.id}>
                    <td>{when(e.created_at, "")}</td>
                    <td>{e.actor_email}</td>
                    <td>{a.actions[e.action] ?? e.action}</td>
                    <td>{e.target_email}</td>
                    <td className="muted">{detail(e)}</td>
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
