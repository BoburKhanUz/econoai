"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { createContext, useContext, useEffect, useRef, useState, type MouseEvent, type ReactNode } from "react";

import { Sidebar } from "@/components/Sidebar";
import { AiMark } from "@/components/ui/ai";
import { IconMenu } from "@/components/ui/icons";
import { uz } from "@/i18n/uz";
import { api, ApiError, currentPath, loginUrl, type User } from "@/lib/api";
import { loadConversations } from "@/lib/conversations";

const s = uz.shell;

const Session = createContext<{ user: User | null; failed: boolean; setUser: (user: User) => void }>({
  user: null,
  failed: false,
  setUser: () => {},
});

/** The current user; null until the shell has loaded it (the page shows <PageState> meanwhile).
 * `setUser`: the changed user as the server returned it, so the sidebar shows the new name at once. */
export const useRequireUser = () => useContext(Session);

export function PageState({ failed }: { failed: boolean }) {
  return (
    <main className="container page-state">
      {failed ? (
        <p className="error" role="alert">
          {uz.status.unreachable}
        </p>
      ) : (
        <p className="muted loading-state" role="status">
          <AiMark size="md" label={false} />
          {uz.status.loading}
        </p>
      )}
    </main>
  );
}

function focusMain(e: MouseEvent<HTMLAnchorElement>) {
  const main = document.querySelector("main");
  if (!main) return;
  e.preventDefault();
  if (!main.hasAttribute("tabindex")) main.setAttribute("tabindex", "-1");
  main.focus();
}

/**
 * The frame of every page behind the login: the sidebar (a drawer on narrow screens) and the page. Checks the session
 * on every page change; without one goes to /login?next=<this page> and comes back after logging in.
 */
export function AppShell({ children }: { children: ReactNode }) {
  const router = useRouter();
  const path = usePathname();
  const [user, setUser] = useState<User | null>(null);
  const [failed, setFailed] = useState(false);
  const [open, setOpen] = useState(false);
  const menuRef = useRef<HTMLButtonElement | null>(null);
  const wasOpen = useRef(false);

  useEffect(() => {
    let ignore = false;
    api
      .me()
      .then((u) => {
        if (ignore) return;
        setUser(u);
        setFailed(false);
      })
      .catch((e) => {
        if (ignore) return;
        if (e instanceof ApiError && e.status === 401) router.replace(loginUrl(currentPath()));
        else setFailed(true);
      });
    return () => {
      ignore = true;
    };
  }, [router, path]);

  const userId = user?.id;
  useEffect(() => {
    if (userId) void loadConversations();
  }, [userId]);

  useEffect(() => {
    if (!open && wasOpen.current) menuRef.current?.focus();
    wasOpen.current = open;
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setOpen(false);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open]);

  return (
    <Session.Provider value={{ user, failed, setUser }}>
      <a className="skip-link" href="#main" onClick={focusMain}>
        {s.skip}
      </a>
      {user && (
        <>
          <header className="topbar">
            <button
              ref={menuRef}
              type="button"
              className="icon-button"
              aria-expanded={open}
              aria-controls="app-sidebar"
              onClick={() => setOpen(true)}
            >
              <IconMenu size={20} />
              <span className="sr-only">{s.menu}</span>
            </button>
            <Link href="/chat" className="brand">
              <AiMark size="md" label={false} />
              <span className="brand-name">{uz.appName}</span>
            </Link>
          </header>
          <div className={open ? "drawer-backdrop open" : "drawer-backdrop"} onClick={() => setOpen(false)} aria-hidden="true" />
          <Sidebar user={user} open={open} onClose={() => setOpen(false)} />
        </>
      )}
      {children}
    </Session.Provider>
  );
}
