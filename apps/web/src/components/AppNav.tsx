"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useRef, useState, useSyncExternalStore, type MouseEvent, type ReactNode } from "react";

import { AiMark } from "@/components/ui/ai";
import {
  IconAlert,
  IconBulb,
  IconChart,
  IconChat,
  IconClose,
  IconCompass,
  IconDocument,
  IconFlask,
  IconHome,
  IconLibrary,
  IconLock,
  IconLogout,
  IconMenu,
  IconSearch,
  IconServer,
} from "@/components/ui/icons";
import { uz } from "@/i18n/uz";
import { api, ApiError, currentPath, loginUrl, type User } from "@/lib/api";
import { getHash, getServerHash, setHash, subscribeHash } from "@/lib/hash";

/** Loads the current user; without a session goes to /login?next=<this page> and comes back after logging in. */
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
        if (e instanceof ApiError && e.status === 401) router.replace(loginUrl(currentPath()));
        else setFailed(true);
      });
    return () => {
      ignore = true;
    };
  }, [router]);
  return { user, failed };
}

const s = uz.shell;

interface NavItem {
  href: string;
  /** Tab opened by this item (/research#hash, /admin#hash). */
  hash?: string;
  label: string;
  icon: ReactNode;
}

// Research tabs that belong to module B; every other /research tab counts as the A "research assistant".
const B_HASHES = ["#metodologiya", "#tavsiyalar"];

/** Navigation grouped by the two project modules (CLAUDE.md "Qat’iy doira"); chat is the general assistant. */
export const NAV_GROUPS: { id: string; letter?: string; label: string; items: NavItem[] }[] = [
  {
    id: "general",
    label: s.general,
    items: [
      { href: "/", label: s.home, icon: <IconHome /> },
      { href: "/chat", label: s.chat, icon: <IconChat /> },
    ],
  },
  {
    id: "a",
    letter: "A",
    label: s.moduleA,
    items: [
      { href: "/research", hash: "mavzu", label: s.researchAssistant, icon: <IconCompass /> },
      { href: "/search", label: s.search, icon: <IconSearch /> },
      { href: "/documents", label: s.documents, icon: <IconDocument /> },
      { href: "/reports", label: s.reports, icon: <IconLibrary /> },
    ],
  },
  {
    id: "b",
    letter: "B",
    label: s.moduleB,
    items: [
      { href: "/analysis", label: s.analysis, icon: <IconChart /> },
      { href: "/research", hash: "metodologiya", label: s.hypotheses, icon: <IconFlask /> },
      { href: "/research", hash: "tavsiyalar", label: s.recommendations, icon: <IconBulb /> },
    ],
  },
];

/** Shown only to the admin role (P1 roles); the API checks the role again on every request. */
const ADMIN_GROUP: (typeof NAV_GROUPS)[number] = {
  id: "admin",
  label: s.admin,
  items: [
    { href: "/admin", hash: "umumiy", label: s.adminOverview, icon: <IconChart /> },
    { href: "/admin", hash: "foydalanuvchilar", label: s.users, icon: <IconLock /> },
    { href: "/admin", hash: "vazifalar", label: s.adminJobs, icon: <IconAlert /> },
    { href: "/admin", hash: "tarix", label: s.adminAudit, icon: <IconLibrary /> },
    { href: "/admin", hash: "tizim", label: s.adminSystem, icon: <IconServer /> },
  ],
};
/** Admin tabs other than the default (overview); see AdminApp. */
const ADMIN_HASHES = ["#foydalanuvchilar", "#vazifalar", "#tarix", "#tizim"];

function isCurrent(item: NavItem, path: string, hash: string): boolean {
  if (item.href !== path) return false;
  const others = item.href === "/research" ? B_HASHES : item.href === "/admin" ? ADMIN_HASHES : null;
  if (!others) return true;
  if (others.includes(`#${item.hash}`)) return hash === `#${item.hash}`;
  return !others.includes(hash);
}

function initials(user: User): string {
  const name = user.full_name.trim() || user.email;
  const parts = name.split(/[\s@._-]+/).filter(Boolean);
  return ((parts[0]?.[0] ?? "?") + (parts[1]?.[0] ?? "")).toUpperCase();
}

function focusMain(e: MouseEvent<HTMLAnchorElement>) {
  const main = document.querySelector("main");
  if (!main) return;
  e.preventDefault();
  if (!main.hasAttribute("tabindex")) main.setAttribute("tabindex", "-1");
  main.focus();
}

/**
 * App sidebar (fixed on desktop, a drawer on narrow screens) plus the mobile top bar.
 * Rendered as a sibling before the page's <main>; CSS offsets the content by the sidebar width.
 * `user` is null on public pages (home): the footer then shows the login link instead.
 */
export function AppNav({ user, userLoading = false }: { user: User | null; userLoading?: boolean }) {
  const router = useRouter();
  const path = usePathname();
  const hash = useSyncExternalStore(subscribeHash, getHash, getServerHash);
  const [open, setOpen] = useState(false);
  const menuRef = useRef<HTMLButtonElement | null>(null);
  const closeRef = useRef<HTMLButtonElement | null>(null);
  const wasOpen = useRef(false);

  useEffect(() => {
    if (open) closeRef.current?.focus();
    else if (wasOpen.current) menuRef.current?.focus();
    wasOpen.current = open;
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setOpen(false);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open]);

  function onNavigate(e: MouseEvent<HTMLAnchorElement>, item: NavItem) {
    setOpen(false);
    // Same page, another tab (research, admin): switch the tab without a navigation.
    if (item.hash && item.href === path) {
      e.preventDefault();
      setHash(item.hash);
    }
  }

  return (
    <>
      <a className="skip-link" href="#main" onClick={focusMain}>
        {s.skip}
      </a>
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
        <Link href="/" className="brand">
          <AiMark size="md" label={false} />
          <span className="brand-name">{uz.appName}</span>
        </Link>
      </header>
      <div className={open ? "drawer-backdrop open" : "drawer-backdrop"} onClick={() => setOpen(false)} aria-hidden="true" />
      <div id="app-sidebar" className={open ? "app-sidebar open" : "app-sidebar"}>
        <div className="sidebar-brand">
          <Link href="/" className="brand" onClick={() => setOpen(false)}>
            <AiMark size="md" label={false} />
            <span className="brand-text">
              <span className="brand-name">{uz.appName}</span>
              <span className="brand-sub">{s.brandSub}</span>
            </span>
          </Link>
          <button ref={closeRef} type="button" className="icon-button drawer-close" onClick={() => setOpen(false)}>
            <IconClose size={20} />
            <span className="sr-only">{s.closeMenu}</span>
          </button>
        </div>
        <nav className="side-nav" aria-label={s.navLabel}>
          {(user?.role === "admin" ? [...NAV_GROUPS, ADMIN_GROUP] : NAV_GROUPS).map((g) => (
            <div key={g.id} className={`nav-group nav-group-${g.id}`}>
              <h2 className="nav-group-title" id={`nav-${g.id}`}>
                {g.letter && <span className="module-letter">{g.letter}</span>}
                {g.label}
              </h2>
              <ul aria-labelledby={`nav-${g.id}`}>
                {g.items.map((item) => {
                  const current = isCurrent(item, path, hash);
                  return (
                    <li key={`${item.href}#${item.hash ?? ""}`}>
                      <Link
                        href={item.hash ? `${item.href}#${item.hash}` : item.href}
                        className={current ? "nav-link active" : "nav-link"}
                        aria-current={current ? "page" : undefined}
                        onClick={(e) => onNavigate(e, item)}
                      >
                        {item.icon}
                        <span>{item.label}</span>
                      </Link>
                    </li>
                  );
                })}
              </ul>
            </div>
          ))}
        </nav>
        <div className="sidebar-user">
          {user ? (
            <>
              <span className="avatar" aria-hidden="true">
                {initials(user)}
              </span>
              <span className="user-text">
                <span className="user-name">{user.full_name || user.email}</span>
                {user.full_name && <span className="user-email">{user.email}</span>}
                <Link
                  href="/account"
                  className="user-account-link"
                  aria-current={path === "/account" ? "page" : undefined}
                  onClick={() => setOpen(false)}
                >
                  {uz.account.navLink}
                </Link>
              </span>
              <button
                type="button"
                className="icon-button logout"
                onClick={async () => {
                  await api.logout().catch(() => undefined);
                  router.replace("/login");
                }}
              >
                <IconLogout size={18} />
                <span className="logout-text">{uz.nav.logout}</span>
              </button>
            </>
          ) : (
            !userLoading && (
              <Link href="/login" className="button login-link">
                {s.login}
              </Link>
            )
          )}
        </div>
      </div>
    </>
  );
}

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
