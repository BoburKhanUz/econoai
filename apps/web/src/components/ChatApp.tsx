"use client";

import { useRouter } from "next/navigation";
import { useEffect, useRef, useState, type KeyboardEvent } from "react";

import { AppNav, PageState } from "@/components/AppNav";
import { AiMark, Caret, ModelBadge, StreamingDots } from "@/components/ui/ai";
import { IconAlert, IconChat, IconLock, IconPlus, IconSend, IconSparkle } from "@/components/ui/icons";
import { RetryError } from "@/components/ui/RetryError";
import { uz } from "@/i18n/uz";
import {
  api,
  ApiError,
  currentPath,
  loginUrl,
  type ChatMessage,
  type Conversation,
  type LlmStatus,
  type User,
} from "@/lib/api";
import { streamChat, type ChatEvent } from "@/lib/chatStream";
import { plainMath } from "@/lib/plainMath";
import { failureFromError, failureFromEvent, type StreamFailure } from "@/lib/streamFailure";

const t = uz.chat;

type UIMessage = ChatMessage & { streaming?: boolean; errorMessage?: string };

/** The last message sent, kept for «Qayta urinish» (FE-4). */
type LastSend = {
  content: string;
  /** null until the conversation is created (creating it may be what failed) */
  convId: string | null;
  confidential: boolean;
  /** The question's bubble is already in the list: a retry adds only a new answer below the failed one. */
  userShown: boolean;
};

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
  /** Failure of the last send (stream cut, server `error` event, request error); not set after «To‘xtatish». */
  const [failure, setFailure] = useState<StreamFailure | null>(null);
  const lastSend = useRef<LastSend | null>(null);
  const abortRef = useRef<AbortController | null>(null);
  const bottomRef = useRef<HTMLDivElement | null>(null);
  const composerRef = useRef<HTMLTextAreaElement | null>(null);

  useEffect(() => {
    let ignore = false;
    loadInitial().then((r) => {
      if (ignore) return;
      if (r === "unauthorized") router.replace(loginUrl(currentPath()));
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
    setFailure(null);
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
    setFailure(null);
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

  /**
   * Sends the composer text, or with `retry` the last message again (same text, same conversation) after a failure.
   * The failed answer stays visible, marked as incomplete; a retry does not repeat the question's bubble.
   */
  async function send(retry = false) {
    const last = retry ? lastSend.current : null;
    if (retry && !last) return;
    const content = last ? last.content : input.trim();
    if (!content || streaming) return;
    setError(null);
    setFailure(null);
    setStreaming(true);
    const req: LastSend = last ?? { content, convId: activeId, confidential: newConfidential, userShown: false };
    lastSend.current = req;
    const controller = new AbortController();
    let gotText = false;
    let serverError: string | null = null;
    try {
      if (!req.convId) {
        const c = await api.createConversation(req.confidential);
        upsertConversation(c);
        setActiveId(c.id);
        req.convId = c.id;
      }
      if (!retry) setInput("");
      const showUser = !req.userShown;
      setMessages((list) => [
        ...list,
        ...(showUser ? [draft("user", content)] : []),
        { ...draft("assistant", ""), streaming: true },
      ]);
      req.userShown = true;
      abortRef.current = controller;
      await streamChat(
        req.convId,
        content,
        (e) => {
          if (e.type === "delta" && e.text) gotText = true;
          if (e.type === "error") serverError = e.message;
          onEvent(e);
        },
        controller.signal,
      );
      if (serverError !== null) setFailure(failureFromEvent(serverError, gotText));
    } catch (e) {
      const f = failureFromError(e, {
        aborted: controller.signal.aborted,
        partial: gotText,
        stopped: t.stopped,
        fallback: uz.auth.networkError,
      });
      // Text received before the failure stays visible, marked as incomplete.
      if (!f.retryable) {
        patchLast((m) => ({ ...m, streaming: false, status: "partial", errorMessage: t.stopped }));
      } else {
        patchLast((m) =>
          m.streaming ? { ...m, streaming: false, status: m.content ? "partial" : "error", errorMessage: f.message } : m,
        );
        setFailure(f);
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

  if (loadFailed || !user) return <PageState failed={loadFailed} />;

  return (
    <>
      <AppNav user={user} />
      <div className="chat-layout">
        <aside className="conv-panel" aria-label={t.conversations}>
          <button type="button" className="new-chat" onClick={startNew} disabled={streaming} data-testid="new-chat">
            <IconPlus size={16} />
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
          <h2 className="sidebar-title">{t.title}</h2>
          {conversations.length === 0 && <p className="muted small">{t.empty}</p>}
          <ul className="conv-list">
            {conversations.map((c) => (
              <li key={c.id}>
                <button
                  type="button"
                  className={`conv ${c.id === activeId ? "active" : ""}`}
                  aria-current={c.id === activeId ? "true" : undefined}
                  onClick={() => openConversation(c.id)}
                  disabled={streaming}
                >
                  {c.local_only ? (
                    <IconLock size={14} title={t.confidentialBadge} />
                  ) : (
                    <IconChat size={14} />
                  )}
                  <span>{c.title || t.untitled}</span>
                </button>
              </li>
            ))}
          </ul>
        </aside>

        <main className="chat-main">
          <header className="chat-head">
            <h1>{active?.title || t.newChat}</h1>
            {active && (
              <div className="chat-actions">
                {active.local_only ? (
                  <span className="badge badge-local" data-testid="confidential-badge">
                    <IconLock size={12} />
                    {t.confidentialBadge}
                    {active.local_only_reason && ` (${t.confidentialReasons[active.local_only_reason]})`}
                  </span>
                ) : (
                  <button type="button" className="secondary small-button" onClick={markConfidential} disabled={streaming}>
                    <IconLock size={14} />
                    {t.markConfidential}
                  </button>
                )}
                <button type="button" className="secondary danger small-button" onClick={remove} disabled={streaming}>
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
            {messages.length === 0 && (
              <div className="chat-empty">
                <AiMark size="lg" label={false} />
                <h2>{t.emptyTitle}</h2>
                <p>{t.emptyIntro}</p>
                <ul className="examples" aria-label={t.examplesLabel}>
                  {t.examples.map((ex) => (
                    <li key={ex}>
                      <button
                        type="button"
                        className="example"
                        onClick={() => {
                          // Fills the composer only; sending stays the user's click or Enter.
                          setInput(ex);
                          composerRef.current?.focus();
                        }}
                        data-testid="chat-example"
                      >
                        <IconSparkle size={15} />
                        <span>{ex}</span>
                      </button>
                    </li>
                  ))}
                </ul>
              </div>
            )}
            {messages.map((m) => (
              <article key={m.id} className={`msg msg-${m.role}`} data-testid={`msg-${m.role}`}>
                {m.role === "assistant" && <AiMark size="md" />}
                <div className="msg-inner">
                  <div className="msg-who">{m.role === "user" ? t.you : t.assistant}</div>
                  <div className="msg-body">
                    {/* display only: LaTeX the model wrote is shown as plain text; the stored message is unchanged */}
                    {m.role === "assistant" ? plainMath(m.content) : m.content}
                    {m.streaming && (m.content ? <Caret /> : <StreamingDots label={t.thinking} />)}
                  </div>
                  {m.role === "assistant" && (m.provider || m.status !== "complete") && (
                    <div className="msg-meta">
                      {m.locality && <ModelBadge locality={m.locality} testId="msg-locality" />}
                      {m.provider && (
                        <span>
                          {m.provider} · {m.model}
                        </span>
                      )}
                      {m.latency_ms !== null && <span>{(m.latency_ms / 1000).toFixed(1)} s</span>}
                      {m.status !== "complete" && !m.streaming && (
                        <span className="error msg-error" role="alert">
                          <IconAlert size={13} />
                          {t.status[m.status]}
                          {": "}
                          {m.errorMessage ?? (m.error_code && t.errorCodes[m.error_code]) ?? ""}
                        </span>
                      )}
                    </div>
                  )}
                </div>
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
          {failure && (
            <RetryError
              failure={failure}
              onRetry={() => void send(true)}
              disabled={streaming}
              testId="chat-error"
            />
          )}

          <form
            className="composer"
            onSubmit={(e) => {
              e.preventDefault();
              void send();
            }}
          >
            <textarea
              ref={composerRef}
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
              <button type="button" className="secondary" onClick={() => abortRef.current?.abort()}>
                {t.stop}
              </button>
            ) : (
              <button type="submit" className="ai-action" disabled={!input.trim()} data-testid="send">
                <IconSend size={16} />
                {t.send}
              </button>
            )}
          </form>
          <p className="muted small chat-disclaimer">{t.disclaimer}</p>
        </main>
      </div>
    </>
  );
}
