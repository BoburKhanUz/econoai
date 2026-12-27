"use client";

import { useRouter } from "next/navigation";
import { useEffect, useRef, useState, type KeyboardEvent } from "react";

import { AppNav, PageState } from "@/components/AppNav";
import { AttachData, AttachmentChips, attachedPlaceholder } from "@/components/chat/AttachData";
import { Message } from "@/components/chat/Message";
import { useAttachments } from "@/components/chat/useAttachments";
import { AiMark } from "@/components/ui/ai";
import { IconChat, IconDocument, IconLock, IconPlus, IconSend, IconSparkle, IconUpload } from "@/components/ui/icons";
import { RetryError } from "@/components/ui/RetryError";
import { useSavedWorks } from "@/components/useSavedWorks";
import { uz } from "@/i18n/uz";
import {
  api,
  ApiError,
  currentPath,
  loginUrl,
  type ChatMessage,
  type ChatTool,
  type Conversation,
  type LlmStatus,
  type User,
} from "@/lib/api";
import { analysisExamples } from "@/lib/analysisExamples";
import { streamChatAnalysis } from "@/lib/analysisStream";
import { attachmentOf, docAttachment, docsBlock, type Attachment, type DocAttachment } from "@/lib/attachments";
import { saveFile } from "@/lib/saveFile";
import { failureFromError, failureFromEvent, type StreamFailure } from "@/lib/streamFailure";
import { streamChatTurn, type TurnEvent } from "@/lib/turnStream";
import {
  applyEvent,
  applyFailure,
  lastAttachment,
  settle,
  startedAnalysis,
  storedMessage,
  toolOf,
  type UIMessage,
} from "@/lib/turnView";

const t = uz.chat;

/** Ways of answering the user can force; the rest is chosen by what is attached or by the AI. */
const MODES = ["auto", "chat", "search"] as const;
type Mode = (typeof MODES)[number];

/** The last message sent, kept for «Qayta urinish» (FE-4). */
type LastSend = {
  content: string;
  /** null until the conversation is created (creating it may be what failed) */
  convId: string | null;
  confidential: boolean;
  /** The question's bubble is already in the list: a retry adds only a new answer below the failed one. */
  userShown: boolean;
  /** Dataset attached to the question: the turn is an analysis (the AI picks a tool, the code computes it). */
  dataset: Attachment | null;
  /** Documents attached to the question: it is answered from their text. */
  docs: DocAttachment[];
  mode: Mode;
};

let tempId = -1;

function draft(role: UIMessage["role"], content: string): UIMessage {
  const id = tempId--;
  return {
    id,
    key: `new${id}`,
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
  const [reporting, setReporting] = useState(false);
  const [llm, setLlm] = useState<LlmStatus | null>(null);
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [activeId, setActiveId] = useState<string | null>(null);
  const [messages, setMessages] = useState<UIMessage[]>([]);
  const [notices, setNotices] = useState<string[]>([]);
  const [input, setInput] = useState("");
  const attachments = useAttachments();
  const { dataset, docs, attachDataset, attachDocs } = attachments;
  const [mode, setMode] = useState<Mode>("auto");
  const [newConfidential, setNewConfidential] = useState(false);
  const [listOpen, setListOpen] = useState(false); // phones only: the list is always open on a wide screen
  const [streaming, setStreaming] = useState(false);
  const [error, setError] = useState<string | null>(null);
  /** Failure of the last send (stream cut, server `error` event, request error); not set after «To‘xtatish». */
  const [failure, setFailure] = useState<StreamFailure | null>(null);
  const lastSend = useRef<LastSend | null>(null);
  /** Counts opened conversations: a slow answer for one that was left is dropped. */
  const openRef = useRef(0);
  const abortRef = useRef<AbortController | null>(null);
  const listRef = useRef<HTMLDivElement | null>(null);
  /** Where the list was last scrolled to by the page, and for how many messages. */
  const scrolled = useRef({ top: 0, count: 0 });
  /** Latest `fromHome` (it reads state), called once after the session loads. */
  const fromHomeRef = useRef<() => Promise<void>>(async () => undefined);
  const composerRef = useRef<HTMLTextAreaElement | null>(null);

  const saved = useSavedWorks(messages.some((m) => toolOf(m) === "search"));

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
        void fromHomeRef.current();
      }
    });
    return () => {
      ignore = true;
    };
  }, [router]);

  useEffect(() => {
    const box = listRef.current;
    const last = messages.at(-1);
    if (!box || !last) return;
    const { top, count } = scrolled.current;
    // The user scrolled away while the answer was being written: leave them where they are.
    if (count === messages.length && Math.abs(box.scrollTop - top) > 40) return;
    const end = box.scrollHeight - box.clientHeight;
    // These answers continue with a list of sources: the text on top stays in view, not the end of the list.
    const tool = toolOf(last);
    const question = [...box.querySelectorAll(".msg-user")].at(-1);
    const start =
      (tool === "search" || tool === "documents") && question
        ? box.scrollTop + question.getBoundingClientRect().top - box.getBoundingClientRect().top - 8
        : end;
    box.scrollTop = Math.min(start, end);
    scrolled.current = { top: box.scrollTop, count: messages.length };
  }, [messages]);

  /** The home page's composer opens /chat?q=…&d=… (or &doc=…&doc=…): the question is sent at once, with the files. */
  async function fromHome() {
    const params = new URLSearchParams(window.location.search);
    const q = params.get("q")?.trim() ?? "";
    const d = params.get("d");
    const docIds = d ? [] : params.getAll("doc");
    if (!q && !d && docIds.length === 0) return;
    window.history.replaceState(null, "", "/chat");
    let data: Attachment | null = null;
    let list: DocAttachment[] = [];
    try {
      if (d) data = attachmentOf(await api.dataset(d));
      list = (await Promise.all(docIds.map((id) => api.document(id)))).map((x) => docAttachment(x, Date.now()));
    } catch {
      setInput(q);
      setError(t.loadError);
      return;
    }
    if (data) attachDataset(data);
    else if (list.length) attachDocs(list);
    if (q && docsBlock(list) === null) {
      void send({ content: q, dataset: data, docs: list });
      return;
    }
    setInput(q);
    composerRef.current?.focus();
  }

  useEffect(() => {
    fromHomeRef.current = fromHome;
  });

  const active = conversations.find((c) => c.id === activeId) ?? null;
  const confidentialContext = active ? active.local_only : newConfidential;
  // A confidential conversation never sends search words to outside databases.
  const usedMode: Mode = confidentialContext && mode === "search" ? "auto" : mode;
  const noProvider = llm !== null && !llm.providers.some((p) => p.status === "ok");

  function upsertConversation(c: Conversation) {
    setConversations((list) => [c, ...list.filter((x) => x.id !== c.id)]);
  }

  async function openConversation(id: string) {
    if (streaming) return;
    setListOpen(false);
    setError(null);
    setFailure(null);
    setNotices([]);
    setActiveId(id);
    setMode("auto");
    const seq = ++openRef.current;
    scrolled.current.count = 0;
    try {
      const full = await api.conversation(id);
      if (seq !== openRef.current) return;
      setMessages(full.messages.map(storedMessage));
      restoreAttachment(full.messages);
    } catch (e) {
      if (seq !== openRef.current) return;
      setMessages([]);
      setError(e instanceof ApiError ? e.message : t.loadError);
    }
  }

  /** A reopened conversation keeps its last file attached (follow-up questions). */
  function restoreAttachment(list: ChatMessage[]) {
    const last = lastAttachment(list);
    if (last?.kind === "documents")
      // stored with an answered question, so they had been parsed
      attachDocs(last.documents.map((x) => docAttachment({ ...x, status: "ready", error: null }, Date.now())));
    // Statistics the program loaded are not attached: the server knows the last table and decides whether the next
    // question is about it («endi prognoz qil») or about something else.
    else attachDataset(last && !last.loaded ? last.dataset : null);
  }

  function startNew() {
    if (streaming) return;
    setListOpen(false);
    openRef.current++;
    setActiveId(null);
    setMessages([]);
    setNotices([]);
    setError(null);
    setFailure(null);
    attachDataset(null);
    setMode("auto");
  }

  function patchLast(update: (m: UIMessage) => UIMessage) {
    setMessages((list) => list.map((m, i) => (i === list.length - 1 ? update(m) : m)));
  }

  function addNotice(text: string) {
    setNotices((n) => (n.includes(text) ? n : [...n, text]));
  }

  function onEvent(e: TurnEvent) {
    if (e.type === "turn") upsertConversation(e.conversation);
    if ((e.type === "turn" || e.type === "meta") && e.privacy_findings?.length)
      addNotice(t.privacyNotice(e.privacy_findings.join(", ")));
    if (e.type === "start" && e.skipped?.length)
      addNotice(t.fallbackNotice(e.skipped.map((s) => s.provider).join(", ")));
    patchLast((m) => applyEvent(m, e));
  }

  /**
   * Sends the composer text, or with `retry` the last message again (same text, same conversation) after a failure.
   * The failed answer stays visible, marked as incomplete; a retry does not repeat the question's bubble.
   */
  async function send(
    opts: { retry?: boolean; content?: string; dataset?: Attachment | null; docs?: DocAttachment[] } = {},
  ) {
    const retry = opts.retry ?? false;
    const last = retry ? lastSend.current : null;
    if (retry && !last) return;
    const content = last ? last.content : (opts.content ?? input).trim();
    if (!content || streaming) return;
    const files = opts.docs ?? docs;
    if (!last && docsBlock(files)) return; // a document is still being read; the note above the text field says so
    setError(null);
    setFailure(null);
    setStreaming(true);
    openRef.current++;
    const req: LastSend = last ?? {
      content,
      convId: activeId,
      confidential: newConfidential,
      userShown: false,
      dataset: opts.dataset !== undefined ? opts.dataset : dataset,
      docs: files,
      mode: usedMode,
    };
    const data = req.dataset;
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
      if (!retry && opts.content === undefined) setInput("");
      const showUser = !req.userShown;
      const question: UIMessage = {
        ...draft("user", content),
        ...(data ? { dataset_id: data.id, dataset: { id: data.id, title: data.title } } : {}),
        ...(req.docs.length ? { documents: req.docs.map(({ id, title }) => ({ id, title })) } : {}),
      };
      const answer: UIMessage = {
        ...draft("assistant", ""),
        streaming: true,
        ...(data ? { analysis: startedAnalysis } : { route: null }),
      };
      setMessages((list) => [...list, ...(showUser ? [question] : []), answer]);
      req.userShown = true;
      abortRef.current = controller;
      const receive = (e: TurnEvent) => {
        if (e.type === "delta" && e.text) gotText = true;
        if (e.type === "error") serverError = e.message;
        onEvent(e);
      };
      if (data)
        await streamChatAnalysis(req.convId, { dataset_id: data.id, question: content }, receive, controller.signal);
      else {
        // What is attached decides; without files the user's choice, else the server chooses.
        const tool: ChatTool | null = req.docs.length || req.mode === "auto" ? null : req.mode;
        await streamChatTurn(
          req.convId,
          {
            content,
            ...(req.docs.length ? { document_ids: req.docs.map((x) => x.id) } : {}),
            ...(tool ? { tool } : {}),
          },
          receive,
          controller.signal,
        );
      }
      if (serverError !== null) setFailure(failureFromEvent(serverError, gotText));
    } catch (e) {
      const f = failureFromError(e, {
        aborted: controller.signal.aborted,
        partial: gotText,
        stopped: t.stopped,
        fallback: uz.auth.networkError,
      });
      patchLast((m) => applyFailure(m, f));
      if (f.retryable) setFailure(f);
    } finally {
      abortRef.current = null;
      setStreaming(false);
      patchLast((m) => (m.role === "assistant" ? settle(m) : m));
    }
  }

  function onKeyDown(e: KeyboardEvent<HTMLTextAreaElement>) {
    if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
      e.preventDefault();
      void send();
    }
  }

  const dataExamples = dataset?.columns ? analysisExamples(dataset.columns) : [];
  const placeholder = attachedPlaceholder(attachments) ?? t.placeholder;

  /**
   * An answer to the AI's clarifying question: asked about the same attached dataset, even if it was detached since.
   * Statistics the program loaded are not attached: the server knows which table it asked about.
   */
  function chooseOption(option: string) {
    const data = messages.findLast((m) => m.role === "user")?.dataset ?? null;
    if (data && data.id !== dataset?.id) attachDataset(data);
    void send({ content: option, dataset: data, docs: data ? [] : docs });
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

  async function downloadReport() {
    if (!active) return;
    setReporting(true);
    setError(null);
    try {
      saveFile(await api.conversationDocx(active.id));
    } catch (e) {
      setError(e instanceof ApiError ? e.message : t.loadError);
    } finally {
      setReporting(false);
    }
  }

  if (loadFailed || !user) return <PageState failed={loadFailed} />;

  return (
    <>
      <AppNav user={user} />
      <div className="chat-layout">
        <aside className="conv-panel" aria-label={t.conversations} data-open={listOpen}>
          <button type="button" className="new-chat" onClick={startNew} disabled={streaming} data-testid="new-chat">
            <IconPlus size={16} />
            {t.newChat}
          </button>
          <button
            type="button"
            className="conv-toggle secondary small-button"
            aria-expanded={listOpen}
            onClick={() => setListOpen((v) => !v)}
            data-testid="conv-toggle"
          >
            {t.title} ({conversations.length})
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
                {messages.some((m) => m.role === "assistant" && !m.streaming) && (
                  <button
                    type="button"
                    className="secondary small-button"
                    onClick={downloadReport}
                    disabled={streaming || reporting}
                    title={t.wordReportHint}
                    data-testid="conversation-report"
                  >
                    <IconDocument size={14} />
                    {reporting ? t.wordReportWorking : t.wordReport}
                  </button>
                )}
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

          <div className="messages" aria-live="polite" ref={listRef}>
            {messages.length === 0 && (
              <div className="chat-empty">
                <AiMark size="lg" label={false} />
                <h2>{t.emptyTitle}</h2>
                <p>{t.emptyIntro}</p>
                <p className="chat-data-hint">
                  <IconUpload size={15} />
                  <span>{t.dataHint}</span>
                </p>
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
            {messages.map((m, i) => (
              <Message
                key={m.key ?? m.id}
                m={m}
                saved={saved}
                // an already answered clarifying question keeps no buttons
                onOption={i === messages.length - 1 && !streaming ? chooseOption : undefined}
              />
            ))}
            {notices.map((n, i) => (
              <p key={i} className="notice" role="status">
                {n}
              </p>
            ))}
          </div>

          {error && (
            <p className="error" role="alert">
              {error}
            </p>
          )}
          {failure && (
            <RetryError
              failure={failure}
              onRetry={() => void send({ retry: true })}
              disabled={streaming}
              testId="chat-error"
            />
          )}

          {/* only before the first question: afterwards the answers show what to ask next */}
          {dataset && !input.trim() && !streaming && messages.length === 0 && dataExamples.length > 0 && (
            <ul className="data-examples" aria-label={t.dataExamplesLabel}>
              {dataExamples.map((ex) => (
                <li key={ex}>
                  <button
                    type="button"
                    className="chip-button"
                    onClick={() => {
                      setInput(ex);
                      composerRef.current?.focus();
                    }}
                    data-testid="data-example"
                  >
                    {ex}
                  </button>
                </li>
              ))}
            </ul>
          )}
          <form
            className="composer composer-rich"
            onSubmit={(e) => {
              e.preventDefault();
              void send();
            }}
          >
            <AttachmentChips attachments={attachments} disabled={streaming} />
            <textarea
              ref={composerRef}
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={onKeyDown}
              placeholder={placeholder}
              rows={2}
              maxLength={dataset ? 2000 : 8000}
              aria-label={placeholder}
              data-testid="composer"
            />
            <div className="composer-bar">
              <AttachData
                attachments={attachments}
                confidential={confidentialContext}
                disabled={streaming}
                composerRef={composerRef}
              />
              {/* with a file attached there is nothing to choose: the question is about the file */}
              {!dataset && docs.length === 0 && (
                <label className="tool-mode">
                  <span className="sr-only">{t.toolMode}</span>
                  <select
                    value={usedMode}
                    onChange={(e) => setMode(e.target.value as Mode)}
                    disabled={streaming}
                    title={t.toolMode}
                    data-testid="tool-mode"
                  >
                    {MODES.map((x) => (
                      <option key={x} value={x} disabled={x === "search" && confidentialContext}>
                        {t.toolModes[x]}
                      </option>
                    ))}
                  </select>
                </label>
              )}
              {streaming ? (
                <button type="button" className="secondary" onClick={() => abortRef.current?.abort()}>
                  {t.stop}
                </button>
              ) : (
                <button type="submit" className="ai-action" disabled={!input.trim() || attachments.block !== null} data-testid="send">
                  <IconSend size={16} />
                  <span className="send-label">{t.send}</span>
                </button>
              )}
            </div>
          </form>
          <p className="muted small chat-disclaimer">{t.disclaimer}</p>
        </main>
      </div>
    </>
  );
}
