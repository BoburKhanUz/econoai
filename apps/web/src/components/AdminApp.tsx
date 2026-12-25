"use client";

import Link from "next/link";
import { useEffect, useRef, useState, type FormEvent } from "react";

import { AppNav, PageState, useRequireUser } from "@/components/AppNav";
import { uz } from "@/i18n/uz";
import { api, ApiError, type AdminPasswordResult, type AdminUserRow } from "@/lib/api";
import { MAX_PASSWORD, optionalPasswordProblem } from "@/lib/passwordForm";

const t = uz.admin;

function when(iso: string | null): string {
  return iso ? new Date(iso).toLocaleString("uz") : t.never;
}

/** A server-generated temporary password: shown once, never fetched again (the server does not keep it). */
interface Secret {
  email: string;
  password: string;
}

/**
 * Admin-only user management (P1 roles). The API enforces the role; this page only reflects it.
 * Creating a user and resetting a password show the server-generated temporary password once.
 */
export function AdminApp() {
  const { user, failed } = useRequireUser();
  const [rows, setRows] = useState<AdminUserRow[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [forbidden, setForbidden] = useState(false);
  const [busy, setBusy] = useState<number | null>(null);
  const [creating, setCreating] = useState(false);
  const [createError, setCreateError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [secret, setSecret] = useState<Secret | null>(null);
  const [copy, setCopy] = useState<"idle" | "copied" | "failed">("idle");
  const secretRef = useRef<HTMLHeadingElement | null>(null);

  useEffect(() => {
    // Move focus to the one-time password so keyboard and screen-reader users notice it.
    if (secret) secretRef.current?.focus();
  }, [secret]);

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

  function showResult(result: AdminPasswordResult, message: string) {
    setNotice(message);
    setCopy("idle");
    setSecret(result.temporary_password ? { email: result.user.email, password: result.temporary_password } : null);
  }

  async function create(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = e.currentTarget;
    const f = new FormData(form);
    const field = (k: string) => String(f.get(k) ?? "");
    const password = field("password");
    const problem = optionalPasswordProblem(password);
    if (problem) {
      setCreateError(problem);
      return;
    }
    setCreating(true);
    setCreateError(null);
    try {
      const result = await api.createAdminUser({
        email: field("email"),
        full_name: field("full_name"),
        role: field("role") === "admin" ? "admin" : "user",
        ...(password ? { password } : {}),
      });
      form.reset();
      setRows((prev) => (prev ? [...prev, result.user] : [result.user]));
      showResult(result, t.create.created(result.user.email));
    } catch (err) {
      setCreateError(err instanceof Error ? err.message : t.loadError);
    } finally {
      setCreating(false);
    }
  }

  async function resetPassword(row: AdminUserRow) {
    if (!window.confirm(t.confirmReset(row.email))) return;
    setBusy(row.id);
    try {
      const result = await api.resetAdminPassword(row.id);
      setRows((prev) => prev?.map((r) => (r.id === result.user.id ? result.user : r)) ?? null);
      setError(null);
      showResult(result, t.resetDone(row.email));
    } catch (e) {
      setError(e instanceof Error ? e.message : t.loadError);
    } finally {
      setBusy(null);
    }
  }

  async function copySecret(password: string) {
    try {
      if (!navigator.clipboard) throw new Error("clipboard");
      await navigator.clipboard.writeText(password);
      setCopy("copied");
    } catch {
      setCopy("failed");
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

        {!denied && (
          <>
            <section className="card" aria-labelledby="admin-create-title">
              <h2 id="admin-create-title">{t.create.title}</h2>
              <form className="admin-create" onSubmit={create} data-testid="admin-create">
                <label className="field">
                  {t.create.email}
                  <input name="email" type="email" required maxLength={254} autoComplete="off" />
                </label>
                <label className="field">
                  {t.create.fullName}
                  <input name="full_name" maxLength={200} autoComplete="off" />
                </label>
                <label className="field">
                  {t.create.role}
                  <select name="role" defaultValue="user">
                    <option value="user">{t.roles.user}</option>
                    <option value="admin">{t.roles.admin}</option>
                  </select>
                </label>
                <label className="field">
                  {t.create.password}
                  <input
                    name="password"
                    type="password"
                    autoComplete="new-password"
                    maxLength={MAX_PASSWORD}
                    aria-describedby="admin-create-password-hint"
                  />
                  <span className="small" id="admin-create-password-hint">
                    {t.create.passwordHint}
                  </span>
                </label>
                {createError && (
                  <p className="error admin-create-actions" role="alert" data-testid="admin-create-error">
                    {createError}
                  </p>
                )}
                <div className="admin-create-actions">
                  <button type="submit" disabled={creating}>
                    {creating ? t.create.working : t.create.submit}
                  </button>
                </div>
              </form>
            </section>

            <div aria-live="polite" data-testid="admin-notice">
              {notice && <p className="notice">{notice}</p>}
            </div>
            {secret && (
              <section className="card temp-password" aria-labelledby="temp-password-title" data-testid="temp-password">
                <h2 id="temp-password-title" ref={secretRef} tabIndex={-1}>
                  {t.temp.title}
                </h2>
                <p>{t.temp.forUser(secret.email)}</p>
                <div className="row">
                  <code className="query" data-testid="temp-password-value">
                    {secret.password}
                  </code>
                  <button type="button" className="secondary" onClick={() => void copySecret(secret.password)}>
                    {copy === "copied" ? t.temp.copied : t.temp.copy}
                  </button>
                  <button type="button" className="secondary" onClick={() => setSecret(null)}>
                    {t.temp.close}
                  </button>
                </div>
                <p className="warning">{t.temp.note}</p>
                <p className="muted small" role="status">
                  {copy === "copied" ? t.temp.copied : copy === "failed" ? t.temp.copyFailed : ""}
                </p>
              </section>
            )}
          </>
        )}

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
                            {self ? (
                              <Link href="/account" className="small">
                                {uz.account.navLink}
                              </Link>
                            ) : (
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
                                <button
                                  type="button"
                                  className="secondary small-button"
                                  disabled={busy === r.id}
                                  onClick={() => void resetPassword(r)}
                                >
                                  {t.resetPassword}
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
