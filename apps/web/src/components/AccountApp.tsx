"use client";

import { useState, type FormEvent } from "react";

import { AppNav, PageState, useRequireUser } from "@/components/AppNav";
import { uz } from "@/i18n/uz";
import { api, ApiError } from "@/lib/api";
import { MAX_PASSWORD, MIN_PASSWORD, newPasswordProblem } from "@/lib/passwordForm";

const t = uz.account;

/**
 * Self-service password change (POST /api/auth/password). The server checks the current password (wrong
 * guesses count towards the login lockout), keeps this session and ends the user's other sessions.
 */
export function AccountApp() {
  const { user, failed } = useRequireUser();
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
      setError(err instanceof ApiError ? err.message : uz.auth.networkError);
    } finally {
      setBusy(false);
    }
  }

  if (!user) return <PageState failed={failed} />;

  return (
    <>
      <AppNav user={user} />
      <main className="container narrow">
        <header className="page-header">
          <p className="eyebrow">{t.eyebrow}</p>
          <h1>{t.title}</h1>
          <p className="muted">{t.intro}</p>
        </header>
        <section className="card">
          <form className="form" onSubmit={onSubmit} data-testid="password-form">
            {/* Lets password managers attach the new password to the right account. */}
            <input type="email" name="username" autoComplete="username" value={user.email} readOnly hidden />
            <label>
              {t.current}
              <input
                name="current_password"
                type="password"
                autoComplete="current-password"
                required
                maxLength={MAX_PASSWORD}
              />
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
            <p className="ok" role="status" aria-live="polite" data-testid="password-done">
              {done}
            </p>
            <button type="submit" disabled={busy}>
              {busy ? t.working : t.submit}
            </button>
          </form>
        </section>
      </main>
    </>
  );
}
