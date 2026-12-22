"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState, useSyncExternalStore, type FormEvent } from "react";

import { AiMark } from "@/components/ui/ai";
import { uz } from "@/i18n/uz";
import { api, ApiError, safeNext } from "@/lib/api";

const t = uz.auth;

const noSubscribe = () => () => {};
const readNext = () => new URLSearchParams(window.location.search).get("next");
const readExpired = () => new URLSearchParams(window.location.search).get("expired") === "1";

export function AuthForm({ mode }: { mode: "login" | "register" }) {
  const router = useRouter();
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [registrationOpen, setRegistrationOpen] = useState<boolean | null>(null);
  // /login?next=/analysis: a protected page opened without a session (useRequireUser in AppNav.tsx);
  // &expired=1: the session ended while the page was open (src/lib/api.ts). Both come back after logging in.
  const nextParam = useSyncExternalStore(noSubscribe, readNext, () => null);
  const expiredParam = useSyncExternalStore(noSubscribe, readExpired, () => false);
  const next = mode === "login" ? nextParam : null;
  const expired = mode === "login" && expiredParam;

  useEffect(() => {
    let ignore = false;
    api
      .authConfig()
      .then((c) => !ignore && setRegistrationOpen(c.registration_open))
      .catch(() => !ignore && setRegistrationOpen(false));
    return () => {
      ignore = true;
    };
  }, []);

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    const field = (k: string) => String(f.get(k) ?? "");
    setBusy(true);
    setError(null);
    try {
      if (mode === "login") {
        await api.login(field("email"), field("password"));
      } else {
        await api.register({
          email: field("email"),
          password: field("password"),
          full_name: field("full_name"),
          invite_code: field("invite_code"),
        });
      }
      router.push(safeNext(next));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t.networkError);
      setBusy(false);
    }
  }

  const closed = mode === "register" && registrationOpen === false;

  return (
    <main className="auth-page">
      <div className="auth-panel">
        <header className="auth-brand">
          <AiMark size="lg" label={false} />
          <h1>
            <Link href="/">{uz.appName}</Link>
          </h1>
          <p>{uz.tagline}</p>
        </header>
        <section className="card" aria-labelledby="auth-title">
          <h2 id="auth-title">{mode === "login" ? t.loginTitle : t.registerTitle}</h2>
          {expired && !error && (
            <p className="warning" role="status" data-testid="session-expired">
              {t.sessionExpired}
            </p>
          )}
          {next && !expired && !error && (
            <p className="muted" role="status" data-testid="login-required">
              {t.loginRequired}
            </p>
          )}
          {closed ? (
            <p className="error" role="alert">
              {t.registrationClosed}
            </p>
          ) : (
            <form className="form" onSubmit={onSubmit}>
              {mode === "register" && (
                <label>
                  {t.fullName}
                  <input name="full_name" autoComplete="name" maxLength={200} />
                </label>
              )}
              <label>
                {t.email}
                <input name="email" type="email" autoComplete="email" required maxLength={254} />
              </label>
              <label>
                {t.password}
                <input
                  name="password"
                  type="password"
                  autoComplete={mode === "login" ? "current-password" : "new-password"}
                  required
                  minLength={mode === "register" ? 8 : undefined}
                  maxLength={256}
                />
                {mode === "register" && <small className="muted">{t.passwordHint}</small>}
              </label>
              {mode === "register" && (
                <label>
                  {t.inviteCode}
                  <input name="invite_code" required autoComplete="off" maxLength={200} />
                  <small className="muted">{t.inviteHint}</small>
                </label>
              )}
              {error && (
                <p className="error" role="alert">
                  {error}
                </p>
              )}
              <button type="submit" disabled={busy}>
                {busy ? t.working : mode === "login" ? t.submitLogin : t.submitRegister}
              </button>
            </form>
          )}
          <p className="muted">
            {mode === "login" ? (
              registrationOpen && (
                <>
                  {t.noAccount} <Link href="/register">{uz.nav.register}</Link>
                </>
              )
            ) : (
              <>
                {t.haveAccount} <Link href="/login">{uz.nav.login}</Link>
              </>
            )}
          </p>
        </section>
      </div>
    </main>
  );
}
