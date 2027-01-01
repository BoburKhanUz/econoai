"use client";

import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";

import { PageState, useRequireUser } from "@/components/AppShell";
import { AnswerActions } from "@/components/chat/AnswerActions";
import { DocumentsAnswer } from "@/components/chat/SourcedAnswer";
import { ModelBadge } from "@/components/ui/ai";
import {
  IconAlert,
  IconChat,
  IconCheck,
  IconChevronDown,
  IconChevronRight,
  IconClose,
  IconDocument,
  IconLibrary,
  IconLock,
  IconMore,
  IconPlus,
  IconTrash,
  IconUpload,
} from "@/components/ui/icons";
import { Menu } from "@/components/ui/Menu";
import { PromptBox } from "@/components/ui/PromptBox";
import { RetryError } from "@/components/ui/RetryError";
import { ToolPage } from "@/components/ui/ToolPage";
import { uz } from "@/i18n/uz";
import { api, ApiError, type DocumentInfo } from "@/lib/api";
import { askCheck, streamAsk, type AskEvent } from "@/lib/askStream";
import { chatHref, MAX_DOCS, queueState } from "@/lib/attachments";
import { failureFromError, failureFromEvent, type StreamFailure } from "@/lib/streamFailure";
import type { UIMessage } from "@/lib/turnView";

const t = uz.documents;
const POLL_MS = 3000;

function formatSize(bytes: number): string {
  return bytes < 1024 * 1024 ? `${Math.max(1, Math.round(bytes / 1024))} KB` : `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}

/** The file name with its type, unless the document got a title of its own. */
const nameOf = (d: DocumentInfo) => (d.filename.startsWith(d.title) ? d.filename : d.title);

type Answer = {
  id: number;
  question: string;
  /** Scope the question was asked in (null = all ready documents): «Qayta yozish» resends exactly this. */
  documentIds: string[] | null;
  /** The answer in the form the chat shows it in; nothing of it is stored on the server. */
  m: UIMessage;
  localOnly: boolean;
  error: StreamFailure | null;
};

let answerSeq = 0;

function blankAnswer(id: number, question: string, documentIds: string[] | null): Answer {
  return {
    id,
    question,
    documentIds,
    m: {
      id: -id,
      role: "assistant",
      content: "",
      status: "complete",
      provider: null,
      model: null,
      locality: null,
      route_reason: null,
      error_code: null,
      privacy_flags: [],
      latency_ms: null,
      created_at: "",
      tool: "documents",
      tool_data: null,
      streaming: true,
    },
    localOnly: false,
    error: null,
  };
}

function applyAskEvent(a: Answer, e: AskEvent): Answer {
  const data = a.m.tool_data?.kind === "documents" ? a.m.tool_data : null;
  switch (e.type) {
    case "meta":
      return {
        ...a,
        localOnly: !!e.local_only,
        m: {
          ...a.m,
          tool_data: {
            kind: "documents",
            documents: [],
            sources: e.sources,
            retrieval: e.retrieval,
            notes: e.notes,
            check: null,
            no_sources: e.sources.length === 0,
          },
        },
      };
    case "start":
      return { ...a, m: { ...a.m, provider: e.provider, model: e.model, locality: e.locality } };
    case "delta":
      return { ...a, m: { ...a.m, content: a.m.content + e.text } };
    case "done":
      return {
        ...a,
        m: {
          ...a.m,
          streaming: false,
          latency_ms: e.latency_ms,
          tool_data: data && {
            ...data,
            check: askCheck(e),
          },
        },
      };
    case "error":
      return withFailure(a, failureFromEvent(e.message, !!a.m.content));
  }
}

const withFailure = (a: Answer, error: StreamFailure): Answer => ({
  ...a,
  error,
  m: { ...a.m, streaming: false, status: a.m.content ? "partial" : "error" },
});

function AnswerView({
  a,
  docs,
  onRetry,
  retryDisabled,
}: {
  a: Answer;
  /** the user's documents, to name the ones asked about and to say which of them were read with OCR */
  docs: DocumentInfo[];
  onRetry: () => void;
  retryDisabled: boolean;
}) {
  // Source anchors are per answer, so a page number in an older answer does not open a newer answer's source.
  const prefix = `a${a.id}-src-`;
  const { m } = a;
  const used = new Set(m.tool_data?.kind === "documents" ? m.tool_data.sources.map((s) => s.document_id) : []);
  const askedDocs = docs.filter((d) => a.documentIds?.includes(d.id));
  // The chat gets the documents this answer was asked about, or the ones it was found in.
  const chatDocs = (a.documentIds ?? [...used]).slice(0, MAX_DOCS);
  return (
    <article className="doc-answer" data-testid="answer" aria-busy={!!m.streaming}>
      <div className="doc-asked" id={`a${a.id}-q`}>
        {askedDocs.map((d) => (
          <p key={d.id} className="doc-asked-file">
            <IconDocument size={16} />
            <span className="item-title">{nameOf(d)}</span>
            {!!d.pages && <small>{t.pages(d.pages)}</small>}
          </p>
        ))}
        <p className="asked">{a.question}</p>
      </div>
      <DocumentsAnswer m={m} prefix={prefix} route={false} />
      {a.error && <RetryError failure={a.error} onRetry={onRetry} disabled={retryDisabled} testId="answer-error" />}
      {docs
        .filter((d) => !!d.ocr_pages && used.has(d.id))
        .map((d) => (
          <p key={d.id} className="doc-note" role="note">
            {nameOf(d)}: {t.ocrCheck}
          </p>
        ))}
      {a.localOnly && (
        <p className="doc-private" role="note">
          <IconLock size={15} />
          {t.localOnly}
        </p>
      )}
      {!m.streaming && (
        <div className="doc-answer-foot">
          <AnswerActions m={m} conversationId={null} onRewrite={a.error || retryDisabled ? undefined : onRetry} />
          {chatDocs.length > 0 && (
            <Link
              href={chatHref(
                "",
                null,
                chatDocs.map((id) => ({ id })),
              )}
              className="ghost"
            >
              <IconChat size={16} />
              {t.continueInChat}
            </Link>
          )}
          {m.provider && (
            <p className="doc-model">
              {m.locality && <ModelBadge locality={m.locality} />}
              <span>
                {m.provider} · {m.model}
              </span>
            </p>
          )}
        </div>
      )}
    </article>
  );
}

/** The chosen documents are ready: what they are and questions to begin with. A click sends the question. */
function ReadyToAsk({ docs, disabled, onAsk }: { docs: DocumentInfo[]; disabled: boolean; onAsk: (q: string) => void }) {
  const only = docs.length === 1 ? docs[0].id : null;
  const [section, setSection] = useState<{ id: string; name: string } | null>(null);
  useEffect(() => {
    if (!only) return;
    let ignore = false;
    api
      .documentSections(only)
      .then((names) => !ignore && names[0] && setSection({ id: only, name: names[0] }))
      .catch(() => {}); // the other questions are enough
    return () => {
      ignore = true;
    };
  }, [only]);
  const questions = [...t.starters(docs.length), ...(section && section.id === only ? [t.aboutSection(section.name)] : [])];
  return (
    <div className="doc-ready" data-testid="doc-ready">
      <ul className="doc-ready-files">
        {docs.map((d) => (
          <li key={d.id}>
            <span className="doc-ready-icon">
              <IconDocument size={22} />
            </span>
            <span className="doc-ready-name">
              <strong className="item-title">{nameOf(d)}</strong>
              <small>
                {[
                  d.pages ? t.pages(d.pages) : formatSize(d.size_bytes),
                  !!d.articles && t.articles(d.articles),
                  !!d.ocr_pages && t.ocrPages(d.ocr_pages, d.pages),
                  d.confidential && t.confidentialBadge,
                ]
                  .filter(Boolean)
                  .join(" · ")}
              </small>
            </span>
            <span className="doc-ready-state">
              <IconCheck size={16} />
              {t.statuses.ready}
            </span>
          </li>
        ))}
      </ul>
      <section aria-labelledby="starters">
        <h2 id="starters" className="list-title">
          {t.startersTitle}
        </h2>
        <ul className="doc-starters">
          {questions.map((q) => (
            <li key={q}>
              <button type="button" onClick={() => onAsk(q)} disabled={disabled} data-testid="doc-starter">
                <span>{q}</span>
                <IconChevronRight size={16} />
              </button>
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}

/** One document of the list; a ready one can be ticked to ask about it. */
function DocRow({
  d,
  chosen,
  wait,
  onToggle,
  onConfidential,
  onShare,
  onDelete,
}: {
  d: DocumentInfo;
  chosen: boolean;
  /** waits in the queue for too long */
  wait: ReturnType<typeof queueState>;
  onToggle: () => void;
  onConfidential: () => void;
  /** null: only an admin opens a document to everybody */
  onShare: (() => void) | null;
  onDelete: () => void;
}) {
  const ready = d.status === "ready";
  const details = [
    d.filename,
    formatSize(d.size_bytes),
    d.chunks !== null && t.chunks(d.chunks),
    ready && !d.embedding_model && t.noEmbeddings,
    d.confidential && d.confidential_reason && `${t.confidentialBadge}: ${t.confidentialReasons[d.confidential_reason]}`,
  ];
  return (
    <li className="item-row doc-row" data-testid="doc">
      <label className="item-main doc-main">
        <input type="checkbox" checked={chosen} disabled={!ready} onChange={onToggle} aria-label={t.choose(nameOf(d))} />
        <span className="item-title">{nameOf(d)}</span>
        {d.confidential && (
          <span className="doc-lock">
            <IconLock size={13} />
            <span>{t.confidentialBadge}</span>
          </span>
        )}
        {d.own && d.shared && (
          <span className="doc-lock" data-testid="doc-shared">
            <IconLibrary size={13} />
            <span>{t.sharedBadge}</span>
          </span>
        )}
      </label>
      <div className="doc-facts">
        {!!d.pages && <span>{t.pages(d.pages)}</span>}
        {!!d.articles && <span title={t.articlesHint} data-testid="doc-articles">{t.articles(d.articles)}</span>}
        {!!d.ocr_pages && <span title={t.ocrCheck}>{t.ocrPages(d.ocr_pages, d.pages)}</span>}
        <span className={d.status === "failed" ? "doc-state doc-state-failed" : "doc-state"}>
          {(d.status === "queued" || d.status === "parsing") && <span className="doc-spin" aria-hidden="true" />}
          {d.status === "failed" && <IconAlert size={14} />}
          <span data-testid="doc-status">{t.statuses[d.status]}</span>
        </span>
      </div>
      <div className="item-actions doc-actions">
        <Menu label={t.actions(nameOf(d))} trigger={<IconMore size={17} />} testId="doc-menu">
          <p className="menu-note">{details.filter(Boolean).join(" · ")}</p>
          {ready && !!d.ocr_pages && (
            <p className="menu-note" data-testid="doc-ocr">
              {t.ocrCheck}
            </p>
          )}
          {d.own && onShare && !d.confidential && (
            <button type="button" onClick={onShare} data-testid="doc-share">
              <IconLibrary size={16} />
              {d.shared ? t.unshare : t.share}
            </button>
          )}
          {d.own && !d.confidential && (
            <button type="button" onClick={onConfidential}>
              <IconLock size={16} />
              {t.markConfidential}
            </button>
          )}
        </Menu>
        {d.own && (
          <button
            type="button"
            className="icon-button"
            onClick={onDelete}
            aria-label={t.deleteOf(nameOf(d))}
            title={t.delete}
            data-testid="doc-delete"
          >
            <IconTrash size={16} />
          </button>
        )}
      </div>
      {d.error && <p className="doc-note doc-note-error">{d.error}</p>}
      {wait === "stuck" && (
        <p className="doc-note" role="status" data-testid="doc-queued-long">
          {t.queuedLong}
        </p>
      )}
      {wait === "behind" && (
        <p className="doc-note doc-note-quiet" data-testid="doc-queued-behind">
          {t.queuedBehind(d.ahead ?? 0)}
        </p>
      )}
    </li>
  );
}

/** The chosen documents above the text field, once the list has made room for the answers. */
function ChosenDocs({ docs, onRemove }: { docs: DocumentInfo[]; onRemove: (id: string) => void }) {
  if (docs.length === 0) return null;
  return (
    <ul className="doc-chosen" data-testid="doc-chosen">
      {docs.map((d) => (
        <li key={d.id} className={d.status === "failed" ? "doc-state-failed" : undefined}>
          {d.status === "queued" || d.status === "parsing" ? (
            <span className="doc-spin" aria-hidden="true" />
          ) : d.status === "failed" ? (
            <IconAlert size={15} />
          ) : (
            <IconDocument size={15} />
          )}
          <span className="item-title">{nameOf(d)}</span>
          {d.status !== "ready" && <span>{t.statuses[d.status]}</span>}
          <button type="button" onClick={() => onRemove(d.id)} aria-label={t.unchoose(nameOf(d))} title={t.unchoose(nameOf(d))}>
            <IconClose size={13} />
          </button>
        </li>
      ))}
    </ul>
  );
}

export function DocumentsApp() {
  const { user, failed } = useRequireUser();
  const [docs, setDocs] = useState<DocumentInfo[]>([]);
  /** Time of the last successful list load (to spot documents stuck in the queue). */
  const [checkedAt, setCheckedAt] = useState<number | null>(null);
  const [confidentialUpload, setConfidentialUpload] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  /** Documents ticked for the question; none = all ready ones. */
  const [chosen, setChosen] = useState<string[]>([]);
  const [dragging, setDragging] = useState(false);
  const [question, setQuestion] = useState("");
  const [answers, setAnswers] = useState<Answer[]>([]);
  const [asking, setAsking] = useState(false);
  const abortRef = useRef<AbortController | null>(null);
  const fileRef = useRef<HTMLInputElement | null>(null);
  const askRef = useRef<HTMLTextAreaElement | null>(null);

  const reload = useCallback(async () => {
    try {
      setDocs(await api.documents());
      setCheckedAt(Date.now());
    } catch (e) {
      setError(e instanceof ApiError ? e.message : uz.chat.loadError);
    }
  }, []);

  useEffect(() => {
    if (!user) return;
    let ignore = false;
    api
      .documents()
      .then((d) => {
        if (ignore) return;
        setDocs(d);
        setCheckedAt(Date.now());
      })
      .catch((e) => !ignore && setError(e instanceof ApiError ? e.message : uz.chat.loadError));
    return () => {
      ignore = true;
    };
  }, [user]);

  const pending = docs.some((d) => d.status === "queued" || d.status === "parsing");
  useEffect(() => {
    if (!pending) return;
    const id = setInterval(() => void reload(), POLL_MS);
    return () => clearInterval(id);
  }, [pending, reload]);

  const started = answers.length > 0;

  async function upload(files: File[]) {
    if (uploading || files.length === 0) return;
    setUploading(true);
    setError(null);
    const problems: string[] = [];
    for (const file of files) {
      try {
        const added = await api.uploadDocument(file, confidentialUpload);
        // A file just added is what the next question is about.
        setChosen((l) => [...l, added.id]);
      } catch (e) {
        const reason = e instanceof ApiError ? e.message : uz.chat.loadError;
        problems.push(files.length > 1 ? `${file.name}: ${reason}` : reason);
      }
      await reload();
    }
    if (problems.length) setError(problems.join(" "));
    setUploading(false);
    if (fileRef.current) fileRef.current.value = "";
  }

  // Every new question goes to the top of the screen, its answer grows below it.
  const newest = answers.at(-1)?.id;
  useEffect(() => {
    if (newest !== undefined) document.getElementById(`a${newest}-q`)?.scrollIntoView({ block: "start" });
  }, [newest]);

  async function markConfidential(d: DocumentInfo) {
    if (!window.confirm(t.confirmConfidential)) return;
    try {
      await api.updateDocument(d.id, { confidential: true });
      await reload();
    } catch (e) {
      setError(e instanceof ApiError ? e.message : uz.chat.loadError);
    }
  }

  async function toggleShared(d: DocumentInfo) {
    if (!window.confirm(d.shared ? t.confirmUnshare : t.confirmShare)) return;
    try {
      await api.updateDocument(d.id, { shared: !d.shared });
      await reload();
    } catch (e) {
      setError(e instanceof ApiError ? e.message : uz.chat.loadError);
    }
  }

  async function remove(d: DocumentInfo) {
    if (!window.confirm(d.shared ? t.confirmDeleteShared : t.confirmDelete)) return;
    try {
      await api.deleteDocument(d.id);
      setChosen((l) => l.filter((id) => id !== d.id));
      await reload();
    } catch (e) {
      setError(e instanceof ApiError ? e.message : uz.chat.loadError);
    }
  }

  const ready = docs.filter((d) => d.status === "ready");
  const chosenDocs = ready.filter((d) => chosen.includes(d.id));
  const toggle = (id: string) => setChosen((l) => (l.includes(id) ? l.filter((x) => x !== id) : [...l, id]));

  function ask() {
    const q = question.trim();
    if (q.length < 2 || asking) return;
    setQuestion("");
    askNow(q);
  }

  function askNow(q: string) {
    void runAsk(q, chosenDocs.length ? chosenDocs.map((d) => d.id) : null, null);
  }

  /** Streams one answer; with `replaceId` (retry) the failed card is replaced in place by the new attempt. */
  async function runAsk(q: string, documentIds: string[] | null, replaceId: number | null) {
    const controller = new AbortController();
    abortRef.current = controller;
    setAsking(true);
    const id = replaceId ?? ++answerSeq;
    const blank = blankAnswer(id, q, documentIds);
    setAnswers((prev) => (replaceId === null ? [...prev, blank] : prev.map((a) => (a.id === id ? blank : a))));
    const patch = (f: (a: Answer) => Answer) => setAnswers((prev) => prev.map((a) => (a.id === id ? f(a) : a)));
    try {
      await streamAsk(q, documentIds, (e: AskEvent) => patch((a) => applyAskEvent(a, e)), controller.signal);
    } catch (e) {
      const aborted = controller.signal.aborted;
      patch((a) =>
        withFailure(
          a,
          failureFromError(e, { aborted, partial: !!a.m.content, stopped: uz.chat.stopped, fallback: uz.chat.loadError }),
        ),
      );
    } finally {
      setAsking(false);
      abortRef.current = null;
    }
  }

  if (!user) return <PageState failed={failed} />;

  const waitOf = (d: DocumentInfo) => queueState(d, checkedAt === null ? 0 : checkedAt - Date.parse(d.created_at));
  const picked = docs.filter((d) => chosen.includes(d.id));
  // A file added to the question is waited for; it can also be taken off the question.
  const waiting = picked.some((d) => d.status === "queued" || d.status === "parsing");
  const broken = picked.filter((d) => d.status === "failed");
  const hint = waiting
    ? picked.some((d) => waitOf(d) === "stuck")
      ? t.queuedLong
      : t.waitReady
    : ready.length > 0 || (docs.length === 0 && !question)
      ? null
      : docs.length === 0
        ? t.noDocs
        : pending
          ? t.waitReady
          : t.noReady;
  const pickFile = () => fileRef.current?.click();

  const confidentialToggle = (
    <label className="ghost toggle" title={t.confidentialHint}>
      <input
        type="checkbox"
        className="sr-only"
        checked={confidentialUpload}
        onChange={(e) => setConfidentialUpload(e.target.checked)}
        data-testid="upload-confidential"
      />
      <IconLock size={15} />
      {t.confidentialUpload}
    </label>
  );

  const addMenu = (
    <Menu label={t.add} trigger={<IconPlus size={20} />} className="bar-menu doc-add" testId="doc-add">
      <button type="button" onClick={pickFile} disabled={uploading}>
        <IconUpload size={16} />
        {t.upload}
      </button>
      {started && confidentialToggle}
      {t.examples.map((ex) => (
        <button
          key={ex}
          type="button"
          onClick={() => {
            setQuestion(ex);
            askRef.current?.focus();
          }}
          data-testid="doc-example"
        >
          <IconChat size={16} />
          {ex}
        </button>
      ))}
    </Menu>
  );

  const scopeText = (
    <>
      <IconDocument size={16} />
      {chosenDocs.length ? t.otherDocs : t.allReady}
    </>
  );
  const scope = picked.length > 0 && !started ? null : started ? (
    <Menu
      className="bar-menu"
      testId="ask-scope"
      trigger={
        <>
          {scopeText}
          <IconChevronDown size={14} />
        </>
      }
    >
      <ul className="menu-checks">
        {ready.map((d) => (
          <li key={d.id}>
            <label>
              <input type="checkbox" checked={chosen.includes(d.id)} onChange={() => toggle(d.id)} />
              <span className="item-title">{nameOf(d)}</span>
            </label>
          </li>
        ))}
      </ul>
    </Menu>
  ) : (
    <span className="doc-scope" data-testid="ask-scope">
      {scopeText}
    </span>
  );

  const composer = (
    <>
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      <PromptBox
        value={question}
        onChange={setQuestion}
        onSubmit={ask}
        placeholder={started ? (picked.length === 1 ? t.askNextChosen : t.askNext) : picked.length ? t.askChosen : t.askPlaceholder}
        label={t.askTitle}
        busy={asking}
        onStop={() => abortRef.current?.abort()}
        blocked={ready.length === 0 || waiting || question.trim().length < 2}
        maxLength={4000}
        sendLabel={t.ask}
        fieldRef={askRef}
        testId="ask-input"
        sendTestId="ask-submit"
        above={<ChosenDocs docs={picked} onRemove={toggle} />}
        tools={
          <>
            {addMenu}
            {scope}
          </>
        }
      />
      <input
        ref={fileRef}
        type="file"
        className="sr-only"
        tabIndex={-1}
        aria-label={t.upload}
        multiple
        accept="application/pdf,.pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document,.docx"
        disabled={uploading}
        onChange={(e) => void upload([...(e.target.files ?? [])])}
        data-testid="upload-input"
      />
      {started && uploading && <p className="doc-hint">{t.uploading}</p>}
      {started && confidentialUpload && <p className="doc-hint">{t.confidentialOn}</p>}
      {started &&
        broken.map((d) => (
          <p key={d.id} className="doc-hint doc-note-error">
            {nameOf(d)}: {d.error}
          </p>
        ))}
      {hint && (
        <p className="doc-hint" role="status">
          {hint}
        </p>
      )}
      {started && !hint && (
        <p className="doc-disclaimer">
          {t.disclaimer} {t.notPersisted}
        </p>
      )}
    </>
  );

  const result = (
    <div className="doc-answers" aria-live="polite">
      {answers.map((a) => (
        <AnswerView
          key={a.id}
          a={a}
          docs={docs}
          onRetry={() => void runAsk(a.question, a.documentIds, a.id)}
          retryDisabled={asking}
        />
      ))}
    </div>
  );

  /** Back to the list of documents. The answers are not stored anywhere, so they are gone; the choice stays. */
  function restart() {
    abortRef.current?.abort();
    setAnswers([]);
  }

  const listOf = (list: DocumentInfo[]) => (
    <ul className="item-list doc-rows">
      {list.map((d) => (
        <DocRow
          key={d.id}
          d={d}
          chosen={d.status === "ready" && chosen.includes(d.id)}
          wait={waitOf(d)}
          onToggle={() => toggle(d.id)}
          onConfidential={() => void markConfidential(d)}
          onShare={user.role === "admin" ? () => void toggleShared(d) : null}
          onDelete={() => void remove(d)}
        />
      ))}
    </ul>
  );
  const mine = docs.filter((d) => d.own);
  const library = docs.filter((d) => !d.own);
  const readyToAsk = !started && chosenDocs.length > 0 && !waiting;
  return (
    <ToolPage title={readyToAsk ? t.titleReady(chosenDocs.length) : t.title} started={started} bottom composer={composer} result={result} onRestart={restart}>
      {readyToAsk && <ReadyToAsk docs={chosenDocs} disabled={asking} onAsk={askNow} />}
      <div className="doc-upload" hidden={readyToAsk}>
        <div
          className="drop-zone"
          data-over={dragging}
          data-empty={checkedAt !== null && docs.length === 0}
          onDragOver={(e) => {
            e.preventDefault();
            setDragging(true);
          }}
          onDragLeave={(e) => {
            if (!e.currentTarget.contains(e.relatedTarget as Node | null)) setDragging(false);
          }}
          onDrop={(e) => {
            e.preventDefault();
            setDragging(false);
            void upload([...e.dataTransfer.files]);
          }}
          data-testid="drop-zone"
        >
          <button type="button" className="drop-file" onClick={pickFile} disabled={uploading}>
            <IconUpload size={19} />
            <span>{uploading ? t.uploading : t.drop}</span>
            <small>{t.dropTypes}</small>
          </button>
          {confidentialToggle}
        </div>
        {confidentialUpload && <p className="doc-hint">{t.confidentialOn}</p>}
      </div>

      {mine.length > 0 && (
        <section aria-labelledby="my-docs">
          <h2 id="my-docs" className="list-title">
            {t.mine}
          </h2>
          {listOf(mine)}
        </section>
      )}
      {library.length > 0 && (
        <section aria-labelledby="library-docs" data-testid="library">
          <h2 id="library-docs" className="list-title">
            {t.library}
          </h2>
          <p className="doc-library-hint">{t.libraryHint}</p>
          {listOf(library)}
        </section>
      )}
    </ToolPage>
  );
}
