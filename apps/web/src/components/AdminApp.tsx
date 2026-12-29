"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState, useSyncExternalStore, type FormEvent, type KeyboardEvent } from "react";

import { AuditTab } from "@/components/admin/AuditTab";
import { JobsTab } from "@/components/admin/JobsTab";
import { OverviewTab } from "@/components/admin/OverviewTab";
import { when } from "@/components/admin/useAdminData";
import { PageState, useRequireUser } from "@/components/AppShell";
import { LlmStatusPanel } from "@/components/LlmStatusPanel";
import { StatusPanel } from "@/components/StatusPanel";
import { IconMore, IconPlus } from "@/components/ui/icons";
import { Menu } from "@/components/ui/Menu";
import { WorkerCheck } from "@/components/WorkerCheck";
import { uz } from "@/i18n/uz";
import { api, ApiError, type AdminPasswordResult, type AdminUserRow } from "@/lib/api";
import { copyText } from "@/lib/clipboard";
import { getHash, getServerHash, setHash, subscribeHash } from "@/lib/hash";
import { MAX_PASSWORD, optionalPasswordProblem } from "@/lib/passwordForm";

const t = uz.admin;

// The URL hash names the open tab (/admin#tizim), so a tab can be linked to and survives a reload.
const TABS = [
  { id: "overview", hash: "umumiy", label: t.tabs.overview },
  { id: "users", hash: "foydalanuvchilar", label: t.tabs.users },
  { id: "jobs", hash: "vazifalar", label: t.tabs.jobs },
  { id: "audit", hash: "tarix", label: t.tabs.audit },
  { id: "system", hash: "tizim", label: t.tabs.system },
] as const;
type TabId = (typeof TABS)[number]["id"];

/** A server-generated temporary password: shown once, never fetched again (the server does not keep it). */
interface Secret {
  email: string;
  password: string;
}

/**
 * Admin panel (P1 roles): usage overview, user management, background jobs, the audit log, and the system
 * status with the worker check and the LLM set-up.
 * The API enforces the role; ordinary users are sent to the home page.
 * Creating a user and resetting a password show the server-generated temporary password once.
 */
export function AdminApp() {
  const { user, failed } = useRequireUser();
  const router = useRouter();
  const hash = useSyncExternalStore(subscribeHash, getHash, getServerHash);
  const tab: TabId = TABS.find((x) => `#${x.hash}` === hash)?.id ?? "overview";
  /** Bumped after an account change, so the audit tab reloads. */
  const [auditVersion, setAuditVersion] = useState(0);
  const tabRefs = useRef<Record<string, HTMLButtonElement | null>>({});
  const [rows, setRows] = useState<AdminUserRow[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [forbidden, setForbidden] = useState(false);
  const [busy, setBusy] = useState<number | null>(null);
  const [formOpen, setFormOpen] = useState(false);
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

  // Ordinary users never see this page: they are sent to the home page (the API refuses them anyway).
  const denied = forbidden || (user !== null && user.role !== "admin");
  useEffect(() => {
    if (denied) router.replace("/chat");
  }, [denied, router]);

  useEffect(() => {
    if (!user || user.role !== "admin") return;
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
      setAuditVersion((v) => v + 1);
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
      setAuditVersion((v) => v + 1);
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
      setAuditVersion((v) => v + 1);
      setError(null);
      showResult(result, t.resetDone(row.email));
    } catch (e) {
      setError(e instanceof Error ? e.message : t.loadError);
    } finally {
      setBusy(null);
    }
  }

  function select(id: TabId, focus = false) {
    const next = TABS.find((x) => x.id === id)?.hash;
    if (next) setHash(next);
    if (focus) tabRefs.current[id]?.focus();
  }

  function onKey(e: KeyboardEvent<HTMLDivElement>) {
    const i = TABS.findIndex((x) => x.id === tab);
    let j: number | null = null;
    if (e.key === "ArrowRight") j = (i + 1) % TABS.length;
    else if (e.key === "ArrowLeft") j = (i - 1 + TABS.length) % TABS.length;
    else if (e.key === "Home") j = 0;
    else if (e.key === "End") j = TABS.length - 1;
    if (j === null) return;
    e.preventDefault();
    select(TABS[j].id, true);
  }

  // A narrow screen shows only some of the tabs: bring the open one into view.
  const ready = user !== null && !denied;
  useEffect(() => {
    if (ready) tabRefs.current[tab]?.scrollIntoView({ block: "nearest", inline: "nearest" });
  }, [tab, ready]);

  if (!user || denied) return <PageState failed={failed} />;

  return (
    <>
      <main id="main" className="admin-page">
        <h1>{t.title}</h1>

        <div className="admin-tabs" role="tablist" aria-label={t.tabsLabel} onKeyDown={onKey}>
          {TABS.map((x) => (
            <button
              key={x.id}
              ref={(el) => {
                tabRefs.current[x.id] = el;
              }}
              type="button"
              role="tab"
              id={`tab-${x.id}`}
              aria-selected={tab === x.id}
              aria-controls={`panel-${x.id}`}
              tabIndex={tab === x.id ? 0 : -1}
              onClick={() => select(x.id)}
              data-testid={`admin-tab-${x.id}`}
            >
              {x.label}
            </button>
          ))}
        </div>

        {/* Panels stay mounted, so a one-time password or a running worker check survives a tab switch. */}
        <div role="tabpanel" id="panel-overview" aria-labelledby="tab-overview" hidden={tab !== "overview"}>
          <OverviewTab active={tab === "overview"} />
        </div>
        <div role="tabpanel" id="panel-jobs" aria-labelledby="tab-jobs" hidden={tab !== "jobs"}>
          <JobsTab active={tab === "jobs"} />
        </div>
        <div role="tabpanel" id="panel-audit" aria-labelledby="tab-audit" hidden={tab !== "audit"}>
          <AuditTab active={tab === "audit"} version={auditVersion} />
        </div>
        <div role="tabpanel" id="panel-system" aria-labelledby="tab-system" hidden={tab !== "system"}>
          <div className="tab-body">
            <StatusPanel />
            <WorkerCheck />
            <LlmStatusPanel isAdmin />
          </div>
        </div>
        <div role="tabpanel" id="panel-users" aria-labelledby="tab-users" hidden={tab !== "users"}>
          <div className="tab-body">
            <div className="admin-head">
              <p>{t.usersIntro}</p>
              <button
                type="button"
                className="pill"
                aria-expanded={formOpen}
                aria-controls="admin-create"
                onClick={() => setFormOpen(!formOpen)}
                data-testid="admin-create-open"
              >
                <IconPlus size={16} />
                {t.create.title}
              </button>
            </div>
            <section id="admin-create" aria-label={t.create.title} hidden={!formOpen}>
              <form className="admin-create soft-fields" onSubmit={create} data-testid="admin-create">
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
                  <button type="submit" className="pill" disabled={creating}>
                    {creating ? t.create.working : t.create.submit}
                  </button>
                </div>
              </form>
            </section>

            <div aria-live="polite" data-testid="admin-notice">
              {notice && <p className="notice">{notice}</p>}
            </div>
            {secret && (
              <section className="temp-password" aria-labelledby="temp-password-title" data-testid="temp-password">
                <h2 id="temp-password-title" ref={secretRef} tabIndex={-1}>
                  {t.temp.title}
                </h2>
                <p>{t.temp.forUser(secret.email)}</p>
                <div className="row">
                  <code data-testid="temp-password-value">
                    {secret.password}
                  </code>
                  <button type="button" className="secondary pill" onClick={async () => setCopy((await copyText(secret.password)) ? "copied" : "failed")}>
                    {copy === "copied" ? t.temp.copied : t.temp.copy}
                  </button>
                  <button type="button" className="secondary pill" onClick={() => setSecret(null)}>
                    {t.temp.close}
                  </button>
                </div>
                <p className="warning">{t.temp.note}</p>
                <p className="muted small" role="status">
                  {copy === "copied" ? t.temp.copied : copy === "failed" ? t.temp.copyFailed : ""}
                </p>
              </section>
            )}

            <section aria-label={t.tableCaption}>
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
                <div>
                  <table className="admin-table" data-testid="admin-users">
                    <caption className="sr-only">{t.tableCaption}</caption>
                    <thead>
                      <tr>
                        <th scope="col">{t.columns.user}</th>
                        <th scope="col">{t.columns.role}</th>
                        <th scope="col">{t.columns.status}</th>
                        <th scope="col" className="num">
                          {t.columns.sessions}
                        </th>
                        <th scope="col">{t.columns.lastLogin}</th>
                        <th scope="col">
                          <span className="sr-only">{t.columns.actions}</span>
                        </th>
                      </tr>
                    </thead>
                    <tbody>
                      {rows.map((r) => {
                        const self = r.id === user.id;
                        return (
                          <tr key={r.id} data-testid={`admin-row-${r.email}`}>
                            <td>
                              <strong>{r.full_name || r.email}</strong>
                              {self && <span className="self-badge">({t.you})</span>}
                              {r.full_name && <div className="admin-sub">{r.email}</div>}
                            </td>
                            <td data-label={t.columns.role}>{t.roles[r.role] ?? r.role}</td>
                            <td data-label={t.columns.status}>
                              <span className={r.is_active ? undefined : "admin-problem"}>
                                {r.is_active ? t.active : t.inactive}
                              </span>
                              {r.locked && <div className="admin-problem">{t.locked}</div>}
                            </td>
                            <td className="num" data-label={t.columns.sessions}>
                              {r.active_sessions}
                            </td>
                            <td data-label={t.columns.lastLogin}>{when(r.last_login_at, t.never)}</td>
                            <td className="admin-actions">
                              {self ? (
                                <Link href="/account">{uz.account.title}</Link>
                              ) : (
                                <Menu label={t.actionsFor(r.full_name || r.email)} trigger={<IconMore size={18} />} testId="user-actions">
                                  <button
                                    type="button"
                                    className={r.is_active ? "danger" : undefined}
                                    disabled={busy === r.id}
                                    onClick={() => void change(r, { is_active: !r.is_active })}
                                  >
                                    {r.is_active ? t.deactivate : t.activate}
                                  </button>
                                  <button
                                    type="button"
                                    disabled={busy === r.id}
                                    onClick={() => void change(r, { role: r.role === "admin" ? "user" : "admin" })}
                                  >
                                    {r.role === "admin" ? t.makeUser : t.makeAdmin}
                                  </button>
                                  <button
                                    type="button"
                                    disabled={busy === r.id}
                                    onClick={() => void resetPassword(r)}
                                  >
                                    {t.resetPassword}
                                  </button>
                                </Menu>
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
          </div>
        </div>
      </main>
    </>
  );
}
