"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useRef, useState, type MouseEvent } from "react";

import { AiMark } from "@/components/ui/ai";
import {
  IconClose,
  IconEdit,
  IconGrid,
  IconLibrary,
  IconLock,
  IconLogout,
  IconMore,
  IconSearch,
  IconServer,
} from "@/components/ui/icons";
import { Menu } from "@/components/ui/Menu";
import { uz } from "@/i18n/uz";
import { api, type Conversation, type User } from "@/lib/api";
import { byPeriod, loadConversations, matching, useConversations } from "@/lib/conversations";
import { setHash } from "@/lib/hash";
import { TOOL_PATHS } from "@/lib/tools";

const s = uz.shell;
const t = uz.chat;

function initials(user: User): string {
  const name = user.full_name.trim() || user.email;
  const parts = name.split(/[\s@._-]+/).filter(Boolean);
  return ((parts[0]?.[0] ?? "?") + (parts[1]?.[0] ?? "")).toUpperCase();
}

function UserMenu({ user, path }: { user: User; path: string }) {
  return (
    <Menu
      className="sidebar-user"
      testId="user-menu"
      trigger={
        <>
          <span className="avatar" aria-hidden="true">
            {initials(user)}
          </span>
          <span className="user-name">{user.full_name || user.email}</span>
          <IconMore size={18} />
          <span className="sr-only">{s.userMenu}</span>
        </>
      }
    >
      <p className="menu-note">{user.email}</p>
      {user.role === "admin" && (
        <Link href="/admin" aria-current={path === "/admin" ? "page" : undefined}>
          <IconServer size={17} />
          {s.admin}
        </Link>
      )}
      <Link href="/account" aria-current={path === "/account" ? "page" : undefined}>
        <IconLock size={17} />
        {uz.account.navLink}
      </Link>
      <button
        type="button"
        onClick={async () => {
          await api.logout().catch(() => undefined);
          // A full load: nothing of this user's pages and conversations stays in memory for the next one.
          // eslint-disable-next-line @next/next/no-location-assign-relative-destination
          window.location.assign("/login");
        }}
      >
        <IconLogout size={17} />
        {uz.nav.logout}
      </button>
    </Menu>
  );
}

/** New chat, search in the titles, library, tools; then the conversations by day; the user's menu at the bottom. */
export function Sidebar({ user, open, onClose }: { user: User; open: boolean; onClose: () => void }) {
  const path = usePathname();
  const { list, loaded, failed, busy, open: openId } = useConversations();
  const [query, setQuery] = useState<string | null>(null);
  const closeRef = useRef<HTMLButtonElement | null>(null);
  const activeId = path === "/chat" ? openId : null;
  const found = query ? matching(list, query) : list;

  useEffect(() => {
    if (open) closeRef.current?.focus();
  }, [open]);

  /** Within the chat only the hash changes, so the page (and what is typed there) stays. */
  function openChat(e: MouseEvent, id: string) {
    if (busy !== null && busy !== id) {
      e.preventDefault();
      return;
    }
    onClose();
    if (path !== "/chat") return;
    e.preventDefault();
    setHash(id);
  }

  const conversation = (c: Conversation) => {
    const current = c.id === activeId;
    return (
      <li key={c.id}>
        <Link
          href={`/chat#${c.id}`}
          className="nav-link conv"
          aria-current={current ? "page" : undefined}
          aria-disabled={busy !== null && busy !== c.id}
          onClick={(e) => openChat(e, c.id)}
          title={c.title || t.untitled}
        >
          <span className="conv-title">{c.title || t.untitled}</span>
          {busy === c.id ? (
            <span className="conv-busy" role="img" aria-label={t.thinking} />
          ) : (
            c.local_only && <IconLock size={14} title={t.confidentialBadge} />
          )}
        </Link>
      </li>
    );
  };

  return (
    <div id="app-sidebar" className={open ? "app-sidebar open" : "app-sidebar"}>
      <div className="sidebar-brand">
        <Link href="/chat" className="brand" onClick={(e) => openChat(e, "")}>
          <AiMark size="md" label={false} />
          <span className="brand-name">{uz.appName}</span>
        </Link>
        <button ref={closeRef} type="button" className="icon-button drawer-close" onClick={onClose}>
          <IconClose size={20} />
          <span className="sr-only">{s.closeMenu}</span>
        </button>
      </div>
      <nav className="side-nav" aria-label={s.navLabel}>
        <ul>
          <li>
            <Link
              href="/chat"
              className="nav-link"
              aria-current={path === "/chat" && !activeId ? "page" : undefined}
              aria-disabled={busy !== null}
              onClick={(e) => openChat(e, "")}
              data-testid="new-chat"
            >
              <IconEdit />
              <span>{t.newChat}</span>
            </Link>
          </li>
          <li>
            <button
              type="button"
              className="nav-link"
              aria-expanded={query !== null}
              onClick={() => setQuery(query === null ? "" : null)}
              data-testid="conv-search-toggle"
            >
              <IconSearch />
              <span>{s.findChat}</span>
            </button>
          </li>
          <li>
            <Link href="/reports" className="nav-link" aria-current={path === "/reports" ? "page" : undefined} onClick={onClose}>
              <IconLibrary />
              <span>{s.reports}</span>
            </Link>
          </li>
          <li>
            <Link
              href="/tools"
              className="nav-link"
              aria-current={path === "/tools" ? "page" : TOOL_PATHS.includes(path) ? "true" : undefined}
              onClick={onClose}
            >
              <IconGrid />
              <span>{s.tools}</span>
            </Link>
          </li>
        </ul>
        {query !== null && (
          <input
            type="search"
            className="conv-search"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            onKeyDown={(e) => {
              if (e.key !== "Escape") return;
              e.stopPropagation();
              setQuery(null);
            }}
            placeholder={s.findChatPlaceholder}
            aria-label={s.findChat}
            autoFocus
            data-testid="conv-search"
          />
        )}
      </nav>
      <div className="conv-lists" aria-label={t.conversations} role="region">
        {failed && !loaded && (
          <p className="conv-empty">
            {t.loadError}{" "}
            <button type="button" className="link" onClick={() => void loadConversations()}>
              {uz.stream.retry}
            </button>
          </p>
        )}
        {loaded && list.length === 0 && <p className="conv-empty">{t.empty}</p>}
        {query && loaded && list.length > 0 && found.length === 0 && <p className="conv-empty">{s.findChatNone}</p>}
        {byPeriod(found).map((g) => (
          <section key={g.period} aria-labelledby={`conv-${g.period}`}>
            <h2 id={`conv-${g.period}`}>{s.periods[g.period]}</h2>
            <ul>{g.items.map(conversation)}</ul>
          </section>
        ))}
      </div>
      <UserMenu user={user} path={path} />
    </div>
  );
}
