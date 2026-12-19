"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { uz } from "@/i18n/uz";
import { api, ApiError, type User } from "@/lib/api";

/** Loads the current user; redirects to /login when the session is missing. */
export function useRequireUser(): { user: User | null; failed: boolean } {
  const router = useRouter();
  const [user, setUser] = useState<User | null>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    let ignore = false;
    api
      .me()
      .then((u) => !ignore && setUser(u))
      .catch((e) => {
        if (ignore) return;
        if (e instanceof ApiError && e.status === 401) router.replace("/login");
        else setFailed(true);
      });
    return () => {
      ignore = true;
    };
  }, [router]);
  return { user, failed };
}

const LINKS = [
  { href: "/chat", label: uz.nav.chatShort },
  { href: "/search", label: uz.nav.search },
  { href: "/research", label: uz.nav.research },
  { href: "/documents", label: uz.nav.documents },
  { href: "/analysis", label: uz.nav.analysis },
  { href: "/reports", label: uz.nav.reports },
] as const;

export function AppNav({ user }: { user: User }) {
  const router = useRouter();
  const path = usePathname();
  return (
    <header className="app-nav">
      <Link href="/" className="brand">
        {uz.appName}
      </Link>
      <nav>
        {LINKS.map((l) => (
          <Link key={l.href} href={l.href} className={path === l.href ? "active" : undefined}>
            {l.label}
          </Link>
        ))}
      </nav>
      <span className="muted small">{user.full_name || user.email}</span>
      <button
        type="button"
        className="link"
        onClick={async () => {
          await api.logout().catch(() => undefined);
          router.replace("/login");
        }}
      >
        {uz.nav.logout}
      </button>
    </header>
  );
}

export function PageState({ failed }: { failed: boolean }) {
  return (
    <main className="container">
      {failed ? (
        <p className="error" role="alert">
          {uz.status.unreachable}
        </p>
      ) : (
        <p className="muted">{uz.status.loading}</p>
      )}
    </main>
  );
}
