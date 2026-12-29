"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";

import { PageState, useRequireUser } from "@/components/AppShell";
import { uz } from "@/i18n/uz";
import { api, ApiError, type User } from "@/lib/api";
import { initials } from "@/lib/initials";
import { MAX_PASSWORD, MIN_PASSWORD, newPasswordProblem } from "@/lib/passwordForm";

const t = uz.account;

const messageOf = (err: unknown) => (err instanceof ApiError ? err.message : uz.auth.networkError);

/** The name, edited in its own row (PATCH /api/auth/me). */
function NameRow({ user, onChange }: { user: User; onChange: (user: User) => void }) {
  const [editing, setEditing] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);
  const editRef = useRef<HTMLButtonElement | null>(null);
  const wasEditing = useRef(false);

  useEffect(() => {
    if (!editing && wasEditing.current) editRef.current?.focus();
    wasEditing.current = editing;
  }, [editing]);

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const name = String(new FormData(e.currentTarget).get("full_name") ?? "");
    setBusy(true);
    setError(null);
    try {
      onChange(await api.updateMe(name));
      setSaved(true);
      setEditing(false);
    } catch (err) {
      setError(messageOf(err));
    } finally {
      setBusy(false);
    }
  }

  function close() {
    setError(null);
    setEditing(false);
  }

  return (
    <div className="profile-row">
      <dt>{t.name}</dt>
      <dd>
        {editing ? (
          <form
            className="name-form soft-fields"
            onSubmit={onSubmit}
            onKeyDown={(e) => {
              if (e.key === "Escape") close();
            }}
            data-testid="name-form"
          >
            <input
              name="full_name"
              defaultValue={user.full_name}
              aria-label={t.name}
              autoComplete="name"
              maxLength={200}
              autoFocus
            />
            <button type="submit" className="pill" disabled={busy}>
              {busy ? t.working : t.save}
            </button>
            <button type="button" className="ghost" onClick={close}>
              {t.cancel}
            </button>
            {error && (
              <p className="error" role="alert" data-testid="name-error">
                {error}
              </p>
            )}
          </form>
        ) : (
          <div className="profile-line">
            <span className={user.full_name ? "profile-value" : "profile-value profile-none"} data-testid="profile-name">
              {user.full_name || t.noName}
            </span>
            <button
              ref={editRef}
              type="button"
              className="secondary pill"
              aria-label={t.editName}
              onClick={() => {
                setSaved(false);
                setEditing(true);
              }}
            >
              {t.edit}
            </button>
          </div>
        )}
        <p className="ok" role="status">
          {saved && !editing ? t.nameSaved : ""}
        </p>
      </dd>
    </div>
  );
}

/**
 * Password change (POST /api/auth/password). The server checks the current password (wrong guesses count
 * towards the login lockout), keeps this session and ends the user's other sessions.
 */
function PasswordForm({ email }: { email: string }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState<string | null>(null);

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = e.currentTarget;
    const f = new FormData(form);
    const field = (k: string) => String(f.get(k) ?? "");
    const current = field("current_password");
    const next = field("new_password");
    setDone(null);
    const problem = newPasswordProblem(current, next, field("repeat_password"));
    if (problem) {
      setError(problem);
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const r = await api.changePassword(current, next);
      form.reset();
      setDone(t.done(r.ended_sessions));
    } catch (err) {
      setError(messageOf(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <form className="form soft-fields" onSubmit={onSubmit} data-testid="password-form">
      {/* Lets password managers attach the new password to the right account. */}
      <input type="email" name="username" autoComplete="username" value={email} readOnly hidden />
      <label>
        {t.current}
        <input name="current_password" type="password" autoComplete="current-password" required maxLength={MAX_PASSWORD} />
      </label>
      <label>
        {t.next}
        <input
          name="new_password"
          type="password"
          autoComplete="new-password"
          required
          minLength={MIN_PASSWORD}
          maxLength={MAX_PASSWORD}
          aria-describedby="new-password-hint"
        />
      </label>
      {/* Outside the label: the field's name stays «Yangi parol», the hint is its description. */}
      <small className="muted account-hint" id="new-password-hint">
        {t.hint}
      </small>
      <label>
        {t.repeat}
        <input
          name="repeat_password"
          type="password"
          autoComplete="new-password"
          required
          minLength={MIN_PASSWORD}
          maxLength={MAX_PASSWORD}
        />
      </label>
      {error && (
        <p className="error" role="alert" data-testid="password-error">
          {error}
        </p>
      )}
      <div className="password-save">
        <button type="submit" className="pill" disabled={busy}>
          {busy ? t.working : t.submit}
        </button>
        <p className="muted">{t.othersEnd}</p>
      </div>
      <p className="ok" role="status" aria-live="polite" data-testid="password-done">
        {done}
      </p>
    </form>
  );
}

/** «Profil»: who is logged in, the own name and the password. */
export function AccountApp() {
  const { user, failed, setUser } = useRequireUser();

  if (!user) return <PageState failed={failed} />;

  return (
    <main id="main" className="account-page">
      <h1>{t.title}</h1>
      <div className="profile-who">
        <span className="avatar avatar-lg" aria-hidden="true">
          {initials(user)}
        </span>
        <div>
          <strong>{user.full_name || user.email}</strong>
          {user.full_name && <span>{user.email}</span>}
        </div>
      </div>
      <dl className="profile-rows">
        <NameRow user={user} onChange={setUser} />
        <div className="profile-row">
          <dt>{t.email}</dt>
          <dd className="profile-value">{user.email}</dd>
        </div>
        <div className="profile-row">
          <dt>{t.role}</dt>
          <dd>{uz.admin.roles[user.role] ?? user.role}</dd>
        </div>
        <div className="profile-row profile-row-top">
          <dt>{t.password}</dt>
          <dd>
            <PasswordForm email={user.email} />
          </dd>
        </div>
      </dl>
    </main>
  );
}
