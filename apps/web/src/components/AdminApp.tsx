"use client";

import { useEffect, useState } from "react";

import { AppNav, PageState, useRequireUser } from "@/components/AppNav";
import { uz } from "@/i18n/uz";
import { api, ApiError, type AdminUserRow } from "@/lib/api";

const t = uz.admin;

function when(iso: string | null): string {
  return iso ? new Date(iso).toLocaleString("uz") : t.never;
}

/** Admin-only user management (P1 roles). The API enforces the role; this page only reflects it. */
export function AdminApp() {
  const { user, failed } = useRequireUser();
  const [rows, setRows] = useState<AdminUserRow[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [forbidden, setForbidden] = useState(false);
  const [busy, setBusy] = useState<number | null>(null);

  useEffect(() => {
    if (!user) return;
    let alive = true;
    api
      .adminUsers()
      .then((list) => {
        if (alive) setRows(list);
      })
      .catch((e: unknown) => {
        if (!alive) return;
        if (e instanceof ApiError && e.status === 403) setForbidden(true);
        else setError(e instanceof Error ? e.message : t.loadError);
      });
    return () => {
      alive = false;
    };
  }, [user]);

  async function change(row: AdminUserRow, patch: { is_active?: boolean; role?: "user" | "admin" }) {
    if (patch.is_active === false && !window.confirm(t.confirmDeactivate(row.email))) return;
    setBusy(row.id);
    try {
      const updated = await api.updateAdminUser(row.id, patch);
      setRows((prev) => prev?.map((r) => (r.id === updated.id ? updated : r)) ?? null);
      setError(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : t.loadError);
    } finally {
      setBusy(null);
    }
  }

  if (!user) return <PageState failed={failed} />;
  const denied = forbidden || user.role !== "admin";

  return (
    <>
      <AppNav user={user} />
      <main className="container wide">
        <header className="page-header">
          <p className="eyebrow">{t.eyebrow}</p>
          <h1>{t.title}</h1>
          {!denied && <p className="muted">{t.intro}</p>}
        </header>

        {denied ? (
          <p className="error" role="alert" data-testid="admin-forbidden">
            {t.forbidden}
          </p>
        ) : (
          <section className="card">
            {error && (
              <p className="error" role="alert">
                {error}
              </p>
            )}
            {rows === null ? (
              <p className="muted" role="status">
                {uz.status.loading}
              </p>
            ) : (
              <div className="table-wrap">
                <table className="data-table" data-testid="admin-users">
                  <caption>{t.tableCaption}</caption>
                  <thead>
                    <tr>
                      <th scope="col">{t.columns.user}</th>
                      <th scope="col">{t.columns.role}</th>
                      <th scope="col">{t.columns.status}</th>
                      <th scope="col" className="num">
                        {t.columns.sessions}
                      </th>
                      <th scope="col">{t.columns.lastLogin}</th>
                      <th scope="col">{t.columns.actions}</th>
                    </tr>
                  </thead>
                  <tbody>
                    {rows.map((r) => {
                      const self = r.id === user.id;
                      return (
                        <tr key={r.id} data-testid={`admin-row-${r.email}`}>
                          <td>
                            <strong>{r.full_name || r.email}</strong>
                            {self && <span className="badge badge-muted self-badge">{t.you}</span>}
                            {r.full_name && <div className="muted">{r.email}</div>}
                          </td>
                          <td>
                            <span className={r.role === "admin" ? "badge badge-cloud" : "badge badge-muted"}>
                              {t.roles[r.role] ?? r.role}
                            </span>
                          </td>
                          <td>
                            <span className={r.is_active ? "badge badge-ok" : "badge doc-failed"}>
                              {r.is_active ? t.active : t.inactive}
                            </span>
                            {r.locked && <span className="badge doc-failed">{t.locked}</span>}
                          </td>
                          <td className="num">{r.active_sessions}</td>
                          <td>{when(r.last_login_at)}</td>
                          <td>
                            {!self && (
                              <div className="row-actions">
                                <button
                                  type="button"
                                  className={r.is_active ? "secondary danger small-button" : "secondary small-button"}
                                  disabled={busy === r.id}
                                  onClick={() => void change(r, { is_active: !r.is_active })}
                                >
                                  {r.is_active ? t.deactivate : t.activate}
                                </button>
                                <button
                                  type="button"
                                  className="secondary small-button"
                                  disabled={busy === r.id}
                                  onClick={() => void change(r, { role: r.role === "admin" ? "user" : "admin" })}
                                >
                                  {r.role === "admin" ? t.makeUser : t.makeAdmin}
                                </button>
                              </div>
                            )}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        )}
      </main>
    </>
  );
}
