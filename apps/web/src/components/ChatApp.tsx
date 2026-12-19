"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState, type KeyboardEvent } from "react";

import { uz } from "@/i18n/uz";
import { api, ApiError, type ChatMessage, type Conversation, type LlmStatus, type User } from "@/lib/api";
import { streamChat, type ChatEvent } from "@/lib/chatStream";

const t = uz.chat;

type UIMessage = ChatMessage & { streaming?: boolean; errorMessage?: string };

let tempId = -1;

function draft(role: UIMessage["role"], content: string): UIMessage {
  return {
    id: tempId--,
    role,
    content,
    status: "complete",
    provider: null,
    model: null,
    locality: null,
    route_reason: null,
    error_code: null,
    privacy_flags: [],
    latency_ms: null,
    created_at: new Date().toISOString(),
  };
}

type Initial = { user: User; conversations: Conversation[]; llm: LlmStatus | null };

async function loadInitial(): Promise<Initial | "unauthorized" | "error"> {
  try {
    const user = await api.me();
    const [conversations, llm] = await Promise.all([api.conversations(), api.llmStatus().catch(() => null)]);
    return { user, conversations, llm };
  } catch (e) {
    return e instanceof ApiError && e.status === 401 ? "unauthorized" : "error";
  }
}

export function ChatApp() {
  const router = useRouter();
  const [user, setUser] = useState<User | null>(null);
  const [loadFailed, setLoadFailed] = useState(false);
  const [llm, setLlm] = useState<LlmStatus | null>(null);
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [activeId, setActiveId] = useState<string | null>(null);
  const [messages, setMessages] = useState<UIMessage[]>([]);
  const [notices, setNotices] = useState<string[]>([]);
  const [input, setInput] = useState("");
  const [newConfidential, setNewConfidential] = useState(false);
  const [streaming, setStreaming] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const abortRef = useRef<AbortController | null>(null);
  const bottomRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    let ignore = false;
    loadInitial().then((r) => {
      if (ignore) return;
      if (r === "unauthorized") router.replace("/login");
      else if (r === "error") setLoadFailed(true);
      else {
        setUser(r.user);
        setConversations(r.conversations);
        setLlm(r.llm);
      }
    });
    return () => {
      ignore = true;
    };
  }, [router]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ block: "end" });
  }, [messages]);

  const active = conversations.find((c) => c.id === activeId) ?? null;
  const noProvider = llm !== null && !llm.providers.some((p) => p.status === "ok");

  function upsertConversation(c: Conversation) {
    setConversations((list) => [c, ...list.filter((x) => x.id !== c.id)]);
  }

  async function openConversation(id: string) {
    if (streaming) return;
    setError(null);
    setNotices([]);
    setActiveId(id);
    try {
      const full = await api.conversation(id);
      setMessages(full.messages);
    } catch (e) {
      setMessages([]);
      setError(e instanceof ApiError ? e.message : t.loadError);
    }
  }

  function startNew() {
    if (streaming) return;
    setActiveId(null);
    setMessages([]);
    setNotices([]);
    setError(null);
  }

  function patchLast(update: (m: UIMessage) => UIMessage) {
    setMessages((list) => list.map((m, i) => (i === list.length - 1 ? update(m) : m)));
  }

  function onEvent(e: ChatEvent) {
    switch (e.type) {
      case "meta":
        upsertConversation(e.conversation);
        if (e.privacy_findings.length) setNotices((n) => [...n, t.privacyNotice(e.privacy_findings.join(", "))]);
        break;
      case "start":
        patchLast((m) => ({ ...m, provider: e.provider, model: e.model, locality: e.locality }));
        if (e.skipped.length)
          setNotices((n) => [...n, t.fallbackNotice(e.skipped.map((s) => s.provider).join(", "))]);
        break;
      case "delta":
        patchLast((m) => ({ ...m, content: m.content + e.text }));
        break;
      case "done":
        patchLast((m) => ({ ...m, id: e.message_id, streaming: false, latency_ms: e.latency_ms }));
        break;
      case "error":
        patchLast((m) => ({
          ...m,
          id: e.message_id ?? m.id,
          streaming: false,
          status: m.content ? "partial" : "error",
          error_code: e.code,
          errorMessage: e.message,
        }));
        break;
    }
  }

  async function send() {
    const content = input.trim();
    if (!content || streaming) return;
    setError(null);
    setStreaming(true);
    let convId = activeId;
    try {
      if (!convId) {
        const c = await api.createConversation(newConfidential);
        upsertConversation(c);
        setActiveId(c.id);
        convId = c.id;
      }
      setInput("");
      setMessages((list) => [...list, draft("user", content), { ...draft("assistant", ""), streaming: true }]);
      const controller = new AbortController();
      abortRef.current = controller;
      await streamChat(convId, content, onEvent, controller.signal);
    } catch (e) {
      if (e instanceof DOMException && e.name === "AbortError") {
        patchLast((m) => ({ ...m, streaming: false, status: "partial", errorMessage: t.stopped }));
      } else {
        const msg = e instanceof ApiError ? e.message : uz.auth.networkError;
        patchLast((m) => (m.streaming ? { ...m, streaming: false, status: "error", errorMessage: msg } : m));
        setError(msg);
      }
    } finally {
      abortRef.current = null;
      setStreaming(false);
    }
  }

  function onKeyDown(e: KeyboardEvent<HTMLTextAreaElement>) {
    if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
      e.preventDefault();
      void send();
    }
  }

  async function markConfidential() {
    if (!active || !window.confirm(t.confirmConfidential)) return;
    try {
      upsertConversation(await api.updateConversation(active.id, { local_only: true }));
    } catch (e) {
      setError(e instanceof ApiError ? e.message : t.loadError);
    }
  }

  async function remove() {
    if (!active || !window.confirm(t.confirmDelete)) return;
    try {
      await api.deleteConversation(active.id);
      setConversations((list) => list.filter((c) => c.id !== active.id));
      startNew();
    } catch (e) {
      setError(e instanceof ApiError ? e.message : t.loadError);
    }
  }

  async function logout() {
    await api.logout().catch(() => undefined);
    router.replace("/login");
  }

  if (loadFailed) {
    return (
      <main className="container">
        <p className="error" role="alert">
          {uz.status.unreachable}
        </p>
      </main>
    );
  }
  if (!user) {
    return (
      <main className="container">
        <p className="muted">{uz.status.loading}</p>
      </main>
    );
  }

  return (
    <div className="chat-layout">
      <aside className="sidebar">
        <div className="sidebar-head">
          <Link href="/" className="brand">
            {uz.appName}
          </Link>
          <nav className="side-links">
            <Link href="/search">{uz.nav.search}</Link>
            <Link href="/documents">{uz.nav.documents}</Link>
          </nav>
          <button type="button" onClick={startNew} disabled={streaming} data-testid="new-chat">
            {t.newChat}
          </button>
          <label className="check">
            <input
              type="checkbox"
              checked={newConfidential}
              onChange={(e) => setNewConfidential(e.target.checked)}
              data-testid="new-confidential"
            />
            {t.newConfidential}
          </label>
        </div>
        <h2 className="sidebar-title">{t.title}</h2>
        {conversations.length === 0 && <p className="muted small">{t.empty}</p>}
        <ul className="conv-list">
          {conversations.map((c) => (
            <li key={c.id}>
              <button
                type="button"
                className={`conv ${c.id === activeId ? "active" : ""}`}
                onClick={() => openConversation(c.id)}
                disabled={streaming}
              >
                {c.local_only && <span aria-label={t.confidentialBadge}>🔒 </span>}
                {c.title || t.untitled}
              </button>
            </li>
          ))}
        </ul>
        <div className="sidebar-foot">
          <span className="muted small">{user.full_name || user.email}</span>
          <button type="button" className="link" onClick={logout}>
            {uz.nav.logout}
          </button>
        </div>
      </aside>

      <main className="chat-main">
        <header className="chat-head">
          <h1>{active?.title || t.newChat}</h1>
          {active && (
            <div className="chat-actions">
              {active.local_only ? (
                <span className="badge badge-local" data-testid="confidential-badge">
                  🔒 {t.confidentialBadge}
                  {active.local_only_reason && ` (${t.confidentialReasons[active.local_only_reason]})`}
                </span>
              ) : (
                <button type="button" className="secondary" onClick={markConfidential} disabled={streaming}>
                  {t.markConfidential}
                </button>
              )}
              <button type="button" className="secondary danger" onClick={remove} disabled={streaming}>
                {t.delete}
              </button>
            </div>
          )}
        </header>

        {noProvider && (
          <p className="warning" role="status">
            {t.noProvider}
          </p>
        )}

        <div className="messages" aria-live="polite">
          {messages.map((m) => (
            <article key={m.id} className={`msg msg-${m.role}`} data-testid={`msg-${m.role}`}>
              <div className="msg-who">{m.role === "user" ? t.you : t.assistant}</div>
              <div className="msg-body">
                {m.content || (m.streaming ? <span className="muted">{t.thinking}</span> : null)}
              </div>
              {m.role === "assistant" && (m.provider || m.status !== "complete") && (
                <div className="msg-meta">
                  {m.locality && (
                    <span className={`badge badge-${m.locality}`} data-testid="msg-locality">
                      {m.locality === "local" ? uz.llm.local : uz.llm.cloudLabel}
                    </span>
                  )}
                  {m.provider && (
                    <span>
                      {m.provider} · {m.model}
                    </span>
                  )}
                  {m.latency_ms !== null && <span>{(m.latency_ms / 1000).toFixed(1)} s</span>}
                  {m.status !== "complete" && !m.streaming && (
                    <span className="error" role="alert">
                      {t.status[m.status]}
                      {": "}
                      {m.errorMessage ?? (m.error_code && t.errorCodes[m.error_code]) ?? ""}
                    </span>
                  )}
                </div>
              )}
            </article>
          ))}
          {notices.map((n, i) => (
            <p key={i} className="notice" role="status">
              {n}
            </p>
          ))}
          <div ref={bottomRef} />
        </div>

        {error && (
          <p className="error" role="alert">
            {error}
          </p>
        )}

        <form
          className="composer"
          onSubmit={(e) => {
            e.preventDefault();
            void send();
          }}
        >
          <textarea
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={onKeyDown}
            placeholder={t.placeholder}
            rows={3}
            maxLength={8000}
            aria-label={t.placeholder}
            data-testid="composer"
          />
          {streaming ? (
            <button type="button" onClick={() => abortRef.current?.abort()}>
              {t.stop}
            </button>
          ) : (
            <button type="submit" disabled={!input.trim()} data-testid="send">
              {t.send}
            </button>
          )}
        </form>
        <p className="muted small">{t.disclaimer}</p>
      </main>
    </div>
  );
}
