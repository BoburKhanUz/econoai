"use client";

import { useEffect, useRef, useState, useSyncExternalStore } from "react";

import { PageState, useRequireUser } from "@/components/AppShell";
import { AttachData, AttachmentChips, attachedPlaceholder, type AttachGroup } from "@/components/chat/AttachData";
import { Message } from "@/components/chat/Message";
import { useAttachments } from "@/components/chat/useAttachments";
import { IconChart, IconChevronDown, IconDocument, IconLibrary, IconLock, IconMore, IconSearch, IconTrend, IconClose } from "@/components/ui/icons";
import { Menu } from "@/components/ui/Menu";
import { PromptBox } from "@/components/ui/PromptBox";
import { RetryError } from "@/components/ui/RetryError";
import { useSavedWorks } from "@/components/useSavedWorks";
import { uz } from "@/i18n/uz";
import {
  api,
  ApiError,
  type ChatMessage,
  type ChatTool,
  type Conversation,
  type LlmStatus,
} from "@/lib/api";
import { analysisExamples } from "@/lib/analysisExamples";
import { streamChatAnalysis } from "@/lib/analysisStream";
import { attachmentOf, docAttachment, docsBlock, type Attachment, type DocAttachment } from "@/lib/attachments";
import {
  dropConversation,
  setConversationBusy,
  setOpenConversation,
  upsertConversation,
  useConversations,
} from "@/lib/conversations";
import { getHash, getServerHash, setHash, subscribeHash } from "@/lib/hash";
import { saveFile } from "@/lib/saveFile";
import { failureFromError, failureFromEvent, type StreamFailure } from "@/lib/streamFailure";
import { streamChatTurn, type TurnEvent } from "@/lib/turnStream";
import {
  applyEvent,
  applyFailure,
  keepsOld,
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
  /** The question's bubble is already in the list: a new attempt changes only the answer below it. */
  userShown: boolean;
  /** The server has the question: a new answer to it replaces the old one instead of asking it twice. */
  stored: boolean;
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

export function ChatApp() {
  const { user, failed } = useRequireUser();
  return user ? <Chat /> : <PageState failed={failed} />;
}

function Chat() {
  const hash = useSyncExternalStore(subscribeHash, getHash, getServerHash);
  const { list: conversations } = useConversations();
  const [reporting, setReporting] = useState(false);
  const [llm, setLlm] = useState<LlmStatus | null>(null);
  /** The conversation on the page; the URL hash follows it and, when changed by the sidebar or «back», leads it. */
  const [active, setActive] = useState<Conversation | null>(null);
  const [messages, setMessages] = useState<UIMessage[]>([]);
  const [notices, setNotices] = useState<string[]>([]);
  const [input, setInput] = useState("");
  const attachments = useAttachments();
  const { dataset, docs, attachDataset, attachDocs } = attachments;
  const [mode, setMode] = useState<Mode>("auto");
  const [newConfidential, setNewConfidential] = useState(false);
  /** What the panel of files shows; null: closed. */
  const [attachOpen, setAttachOpen] = useState<AttachGroup | null>(null);
  const [streaming, setStreaming] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  /** The conversation in the URL does not exist (any more), or could not be read. */
  const [notOpened, setNotOpened] = useState<"missing" | "failed" | null>(null);
  /** Failure of the last send (stream cut, server `error` event, request error); not set after «To‘xtatish». */
  const [failure, setFailure] = useState<StreamFailure | null>(null);
  const lastSend = useRef<LastSend | null>(null);
  /** Id the page shows or is loading; undefined until the first look at the URL. */
  const shownId = useRef<string | null | undefined>(undefined);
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
    api
      .llmStatus()
      .then((x) => !ignore && setLlm(x))
      .catch(() => undefined);
    return () => {
      ignore = true;
    };
  }, []);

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
  // After the effect above: effects run in this order, and before it the ref is still empty.
  useEffect(() => void fromHomeRef.current(), []);

  // The list has the newest state (title, confidentiality); an old conversation may be missing from it.
  const current = conversations.find((c) => c.id === active?.id) ?? active;
  const confidentialContext = current ? current.local_only : newConfidential;
  // A confidential conversation never sends search words to outside databases.
  const usedMode: Mode = confidentialContext && mode === "search" ? "auto" : mode;
  const noProvider = llm !== null && !llm.providers.some((p) => p.status === "ok");

  /** Opens the conversation (null: a new one) unless the page already shows it. */
  async function show(id: string | null) {
    if (streaming || shownId.current === id) return;
    const first = shownId.current === undefined;
    shownId.current = id;
    setOpenConversation(id);
    // A new conversation on a freshly opened page: keep what /chat?q=…&d=… put there.
    if (first && id === null) return;
    const seq = ++openRef.current;
    scrolled.current.count = 0;
    setError(null);
    setNotOpened(null);
    setFailure(null);
    setNotices([]);
    setMode("auto");
    setAttachOpen(null);
    attachDataset(null);
    setActive(null);
    setMessages([]);
    if (id === null) return;
    setLoading(true);
    try {
      const full = await api.conversation(id);
      if (seq !== openRef.current) return;
      setActive(full);
      setMessages(full.messages.map(storedMessage));
      restoreAttachment(full.messages);
    } catch (e) {
      if (seq !== openRef.current) return;
      // 422: the address holds something that is not even an id
      setNotOpened(e instanceof ApiError && (e.status === 404 || e.status === 422) ? "missing" : "failed");
    } finally {
      if (seq === openRef.current) setLoading(false);
    }
  }

  const showRef = useRef(show);
  useEffect(() => {
    showRef.current = show;
  });
  // The URL is read here, not taken from the render: right after a page change the rendered hash is the old page's.
  useEffect(() => {
    if (window.location.pathname === "/chat") void showRef.current(getHash().slice(1) || null);
  }, [hash, streaming]);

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

  function patchLast(update: (m: UIMessage) => UIMessage) {
    setMessages((list) => list.map((m, i) => (i === list.length - 1 ? update(m) : m)));
  }

  function addNotice(text: string) {
    setNotices((n) => (n.includes(text) ? n : [...n, text]));
  }

  /** What an event means for the page around the answer. */
  function onEvent(e: TurnEvent) {
    if (e.type === "turn") upsertConversation(e.conversation);
    if ((e.type === "turn" || e.type === "meta") && e.privacy_findings?.length)
      addNotice(t.privacyNotice(e.privacy_findings.join(", ")));
    if (e.type === "start" && e.skipped?.length)
      addNotice(t.fallbackNotice(e.skipped.map((s) => s.provider).join(", ")));
  }

  /** Sends the composer's text (or `content`: an example, an option) as a new question. */
  async function send(opts: { content?: string; dataset?: Attachment | null; docs?: DocAttachment[] } = {}) {
    const content = (opts.content ?? input).trim();
    if (!content || streaming) return;
    const files = opts.docs ?? docs;
    if (docsBlock(files)) return; // a document is still being read; the note above the text field says so
    await ask(
      {
        content,
        convId: active?.id ?? null,
        confidential: newConfidential,
        userShown: false,
        stored: false,
        dataset: opts.dataset !== undefined ? opts.dataset : dataset,
        docs: files,
        mode: usedMode,
      },
      opts.content === undefined,
    );
  }

  /** «Qayta yozish»: the last question again, with its files; the way of answering is the chosen one or the old one. */
  function rewrite() {
    const question = messages.findLast((m) => m.role === "user");
    const old = messages.at(-1);
    if (!active || !question || !old || streaming) return;
    const searched = toolOf(old) === "search" && !confidentialContext;
    void ask({
      content: question.content,
      convId: active.id,
      confidential: active.local_only,
      userShown: true,
      stored: question.id > 0,
      dataset: question.dataset ?? null,
      docs: (question.documents ?? []).map((d) => docAttachment({ ...d, status: "ready", error: null }, Date.now())),
      mode: usedMode === "auto" && searched ? "search" : usedMode,
    });
  }

  /**
   * Asks a question and shows its answer. When the question is on the page already (a retry, «Qayta yozish») the new
   * answer takes the place of the old one, which comes back if the new one is not finished (keepsOld).
   */
  async function ask(req: LastSend, clearInput = false) {
    if (streaming) return;
    setError(null);
    setNotOpened(null);
    setFailure(null);
    setNotices((n) => n.filter((x) => x !== t.rewriteStopped));
    setStreaming(true);
    setConversationBusy(req.convId ?? "");
    openRef.current++;
    const data = req.dataset;
    lastSend.current = req;
    const controller = new AbortController();
    const last = messages.at(-1);
    const old = req.userShown && last?.role === "assistant" ? last : null;
    // The answer as it stands; the page shows it as the last message.
    let answer: UIMessage = {
      ...draft("assistant", ""),
      streaming: true,
      ...(data ? { analysis: startedAnalysis } : { route: null }),
    };
    const update = (m: UIMessage) => {
      answer = m;
      patchLast(() => m);
    };
    let shown = false;
    let gotText = false;
    let serverError: string | null = null;
    try {
      if (!req.convId) {
        const c = await api.createConversation(req.confidential);
        upsertConversation(c);
        setActive(c);
        shownId.current = c.id;
        setOpenConversation(c.id);
        setConversationBusy(c.id);
        // The answer may be waited for on another page: its URL is not ours to change.
        if (window.location.pathname === "/chat") setHash(c.id);
        req.convId = c.id;
      }
      if (clearInput) setInput("");
      const question: UIMessage = {
        ...draft("user", req.content),
        ...(data ? { dataset_id: data.id, dataset: { id: data.id, title: data.title } } : {}),
        ...(req.docs.length ? { documents: req.docs.map(({ id, title }) => ({ id, title })) } : {}),
      };
      const showUser = !req.userShown;
      setMessages((list) => (showUser ? [...list, question, answer] : [...(old ? list.slice(0, -1) : list), answer]));
      req.userShown = shown = true;
      abortRef.current = controller;
      const receive = (e: TurnEvent) => {
        if (e.type === "delta" && e.text) gotText = true;
        if (e.type === "error") serverError = e.message;
        if (e.type === "turn") {
          req.stored = true;
          // the stored id: «Qayta yozish» is about a question the server knows
          setMessages((list) => list.map((m, i) => (i === list.length - 2 ? { ...m, id: e.user_message_id } : m)));
        }
        onEvent(e);
        update(applyEvent(answer, e));
      };
      const replace = req.stored ? { replace: true } : {};
      if (data)
        await streamChatAnalysis(
          req.convId,
          { dataset_id: data.id, question: req.content, ...replace },
          receive,
          controller.signal,
        );
      else {
        // What is attached decides; without files the user's choice, else the server chooses.
        const tool: ChatTool | null = req.docs.length || req.mode === "auto" ? null : req.mode;
        await streamChatTurn(
          req.convId,
          {
            content: req.content,
            ...(req.docs.length ? { document_ids: req.docs.map((x) => x.id) } : {}),
            ...(tool ? { tool } : {}),
            ...replace,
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
      if (shown) update(applyFailure(answer, f));
      if (f.retryable) setFailure(f);
    } finally {
      abortRef.current = null;
      setStreaming(false);
      setConversationBusy(null);
      if (shown) {
        const now = settle(answer);
        const back = old !== null && keepsOld(old, now);
        update(back ? old : now);
        if (back) {
          // what was written is gone from the page: the error says so, without its note about an incomplete text
          if (controller.signal.aborted) addNotice(t.rewriteStopped);
          else setFailure((f) => f && { ...f, message: `${f.message} ${t.rewriteFailed}`, partial: false });
          requestAnimationFrame(() => listRef.current?.scrollTo({ top: listRef.current.scrollHeight }));
        }
      }
    }
  }

  const dataExamples = dataset?.columns ? analysisExamples(dataset.columns) : [];
  const placeholder = attachedPlaceholder(attachments) ?? (messages.length ? t.placeholderNext : t.placeholder);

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
    if (!current || !window.confirm(t.confirmConfidential)) return;
    try {
      const c = await api.updateConversation(current.id, { local_only: true });
      setActive(c);
      upsertConversation(c);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : t.loadError);
    }
  }

  async function remove() {
    if (!current || !window.confirm(t.confirmDelete)) return;
    try {
      await api.deleteConversation(current.id);
      dropConversation(current.id);
      setHash("");
    } catch (e) {
      setError(e instanceof ApiError ? e.message : t.loadError);
    }
  }

  async function downloadReport() {
    if (!current) return;
    setReporting(true);
    setError(null);
    try {
      saveFile(await api.conversationDocx(current.id));
    } catch (e) {
      setError(e instanceof ApiError ? e.message : t.loadError);
    } finally {
      setReporting(false);
    }
  }

  const empty = messages.length === 0;
  const starting = empty && !loading && !current;

  function fill(text: string) {
    // Fills the text field only; sending stays the user's click or Enter.
    setInput(text);
    composerRef.current?.focus();
  }

  const starters = [
    {
      id: "search",
      icon: <IconSearch size={16} />,
      disabled: confidentialContext,
      run: () => {
        setMode("search");
        composerRef.current?.focus();
      },
    },
    { id: "data", icon: <IconChart size={16} />, run: () => setAttachOpen("data") },
    { id: "forecast", icon: <IconTrend size={16} />, run: () => fill(t.forecastExample) },
    { id: "book", icon: <IconLibrary size={16} />, run: () => setAttachOpen("docs") },
  ] as const;

  return (
    <main id="main" className="chat" data-empty={starting}>
      <header className="chat-top">
        {current ? (
          <>
            <h1 className="sr-only">{current.title || t.untitled}</h1>
            {current.local_only && (
              <span className="badge badge-local" data-testid="confidential-badge">
                <IconLock size={12} />
                {t.confidentialBadge}
                {current.local_only_reason && ` (${t.confidentialReasons[current.local_only_reason]})`}
              </span>
            )}
            {messages.some((m) => m.role === "assistant" && !m.streaming) && (
              <button
                type="button"
                className="ghost"
                onClick={downloadReport}
                disabled={streaming || reporting}
                title={t.wordReportHint}
                data-testid="conversation-report"
              >
                <IconDocument size={16} />
                {reporting ? t.wordReportWorking : t.wordReport}
              </button>
            )}
            <Menu label={t.actions} trigger={<IconMore size={18} />} testId="chat-menu">
              {!current.local_only && (
                <button type="button" onClick={markConfidential} disabled={streaming}>
                  <IconLock size={17} />
                  {t.markConfidential}
                </button>
              )}
              <button type="button" className="danger" onClick={remove} disabled={streaming}>
                <IconClose size={17} />
                {t.delete}
              </button>
            </Menu>
          </>
        ) : (
          !loading && (
            <label className="ghost toggle" title={t.newConfidentialHint}>
              <input
                type="checkbox"
                className="sr-only"
                checked={newConfidential}
                onChange={(e) => setNewConfidential(e.target.checked)}
                data-testid="new-confidential"
              />
              <IconLock size={16} />
              {t.newConfidential}
            </label>
          )
        )}
      </header>

      {!starting && (
        <div className="messages" aria-live="polite" ref={listRef}>
          <div className="messages-inner">
            {loading && (
              <p className="muted" role="status">
                {uz.admin.loading}
              </p>
            )}
            {messages.map((m, i) => (
              <Message
                key={m.key ?? m.id}
                m={m}
                saved={saved}
                // an already answered clarifying question keeps no buttons
                onOption={i === messages.length - 1 && !streaming ? chooseOption : undefined}
                conversationId={active?.id ?? null}
                // a failure below has its own «Qayta urinish»
                onRewrite={i === messages.length - 1 && !streaming && !failure ? rewrite : undefined}
              />
            ))}
            {notices.map((n) => (
              <p key={n} className="notice" role="status">
                {n}
              </p>
            ))}
          </div>
        </div>
      )}

      <div className="chat-dock">
        {starting && (
          <h1 className="chat-title">{notOpened === "missing" ? t.missingTitle : notOpened ? t.loadError : t.emptyTitle}</h1>
        )}
        {starting && notOpened && (
          <p className="chat-missing" role="alert" data-testid="chat-missing">
            {notOpened === "missing" ? (
              t.missing
            ) : (
              <button
                type="button"
                className="secondary"
                onClick={() => {
                  shownId.current = undefined;
                  void show(getHash().slice(1) || null);
                }}
              >
                {t.reload}
              </button>
            )}
          </p>
        )}
        {noProvider && (
          <p className="warning" role="status">
            {t.noProvider}
          </p>
        )}
        {error && (
          <p className="error" role="alert">
            {error}
          </p>
        )}
        {failure && (
          <RetryError failure={failure} onRetry={() => lastSend.current && void ask(lastSend.current)} disabled={streaming} testId="chat-error" />
        )}
        <PromptBox
          value={input}
          onChange={setInput}
          onSubmit={() => void send()}
          placeholder={mode === "search" && !confidentialContext && !dataset && docs.length === 0 ? t.placeholderSearch : placeholder}
          busy={streaming}
          onStop={() => abortRef.current?.abort()}
          blocked={attachments.block !== null || loading}
          maxLength={dataset ? 2000 : 8000}
          fieldRef={composerRef}
          above={<AttachmentChips attachments={attachments} disabled={streaming} />}
          tools={
            <>
              <AttachData
                attachments={attachments}
                confidential={confidentialContext}
                disabled={streaming}
                composerRef={composerRef}
                open={attachOpen}
                onOpenChange={setAttachOpen}
              />
              {/* with a file attached there is nothing to choose: the question is about the file */}
              {!dataset && docs.length === 0 && (
                <label className="picker">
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
                  <IconChevronDown size={14} />
                </label>
              )}
            </>
          }
        />
        {starting && !dataset && docs.length === 0 && (
          <ul className="chips" aria-label={t.startersLabel}>
            {starters.map((x) => (
              <li key={x.id}>
                <button
                  type="button"
                  className="chip-start"
                  onClick={x.run}
                  disabled={"disabled" in x && x.disabled}
                  data-testid={`start-${x.id}`}
                >
                  {x.icon}
                  {t.starters[x.id]}
                </button>
              </li>
            ))}
          </ul>
        )}
        {/* only before the first question: afterwards the answers show what to ask next */}
        {dataset && !input.trim() && !streaming && empty && dataExamples.length > 0 && (
          <ul className="chips" aria-label={t.dataExamplesLabel}>
            {dataExamples.map((ex) => (
              <li key={ex}>
                <button type="button" className="chip-start" onClick={() => fill(ex)} data-testid="data-example">
                  {ex}
                </button>
              </li>
            ))}
          </ul>
        )}
        {!starting && <p className="chat-disclaimer">{t.disclaimer}</p>}
      </div>
    </main>
  );
}
