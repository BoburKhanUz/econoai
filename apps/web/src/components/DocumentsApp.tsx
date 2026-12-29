"use client";

import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";

import { AnswerWarnings } from "@/components/AnswerWarnings";
import { PageState, useRequireUser } from "@/components/AppShell";
import { DocSources } from "@/components/DocSources";
import { CitedText, type CitedTextLabels } from "@/components/research/CitedText";
import { Caret, ModelBadge, StreamingDots } from "@/components/ui/ai";
import {
  IconAlert,
  IconChat,
  IconChevronDown,
  IconClose,
  IconDocument,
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
import { askCheck, streamAsk, type AskCheck, type AskEvent, type AskSource } from "@/lib/askStream";
import { chatHref, MAX_DOCS, QUEUED_LONG_MS } from "@/lib/attachments";
import { failureFromError, failureFromEvent, type StreamFailure } from "@/lib/streamFailure";

const t = uz.documents;
const citeLabels: CitedTextLabels = {
  invalidMarker: t.invalidMarker,
  unverifiedNumber: t.unverifiedNumber,
  citeTitle: t.citeTitle,
};
const POLL_MS = 3000;

function formatSize(bytes: number): string {
  return bytes < 1024 * 1024 ? `${Math.max(1, Math.round(bytes / 1024))} KB` : `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}

/** The file name with its type, unless the document got a title of its own. */
const nameOf = (d: DocumentInfo) => (d.filename.startsWith(d.title) ? d.filename : d.title);

type Answer = {
  id: number;
  question: string;
  /** Scope the question was asked in (null = all ready documents): «Qayta urinish» resends exactly this. */
  documentIds: string[] | null;
  text: string;
  sources: AskSource[];
  cited: number[];
  done: boolean;
  uncited: boolean;
  /** Server-side check of the finished answer (invented [n] markers, numbers not in the excerpts); null until done. */
  check: AskCheck | null;
  localOnly: boolean;
  retrieval: string | null;
  notes: string[];
  provider: string | null;
  locality: "local" | "cloud" | null;
  error: StreamFailure | null;
};

let answerSeq = 0;

function AnswerView({
  a,
  scanned,
  onRetry,
  retryDisabled,
}: {
  a: Answer;
  /** documents behind this answer that were read with OCR */
  scanned: DocumentInfo[];
  onRetry: () => void;
  retryDisabled: boolean;
}) {
  // Source anchors are per answer, so [n] in an older answer does not jump to a newer answer's list.
  const prefix = `a${a.id}-src-`;
  const check = a.done ? a.check : null;
  // The chat gets the documents this answer was asked about, or the ones it was found in.
  const chatDocs = (a.documentIds ?? [...new Set(a.sources.map((s) => s.document_id))]).slice(0, MAX_DOCS);
  const model = [a.provider, a.retrieval === "fulltext" && t.fulltextOnly, ...a.notes].filter(Boolean).join(" · ");
  return (
    <article className="doc-answer" data-testid="answer" aria-busy={!a.done}>
      <p className="asked" id={`a${a.id}-q`}>
        {a.question}
      </p>
      <div className="msg-body">
        {a.text ? (
          <CitedText
            text={a.text}
            nSources={a.sources.length}
            prefix={prefix}
            unverified={check?.unverified ?? []}
            labels={citeLabels}
          />
        ) : (
          !a.done && !a.error && <StreamingDots label={t.thinking} />
        )}
        {a.text && !a.done && <Caret />}
      </div>
      {a.error && <RetryError failure={a.error} onRetry={onRetry} disabled={retryDisabled} testId="answer-error" />}
      {a.done && a.sources.length > 0 && <AnswerWarnings uncited={a.uncited} check={check} />}
      {scanned.map((d) => (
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
      <DocSources sources={a.sources} cited={a.cited} prefix={prefix} open />
      <div className="doc-answer-foot">
        {a.done && chatDocs.length > 0 && (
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
        {(a.locality || model) && (
          <p className="doc-model">
            {a.locality && <ModelBadge locality={a.locality} />}
            {model && <span>{model}</span>}
          </p>
        )}
      </div>
    </article>
  );
}

/** One document of the list; a ready one can be ticked to ask about it. */
function DocRow({
  d,
  chosen,
  stuck,
  onToggle,
  onConfidential,
  onDelete,
}: {
  d: DocumentInfo;
  chosen: boolean;
  /** waits in the queue for too long */
  stuck: boolean;
  onToggle: () => void;
  onConfidential: () => void;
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
      </label>
      <div className="doc-facts">
        {!!d.pages && <span>{t.pages(d.pages)}</span>}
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
          {!d.confidential && (
            <button type="button" onClick={onConfidential}>
              <IconLock size={16} />
              {t.markConfidential}
            </button>
          )}
        </Menu>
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
      </div>
      {d.error && <p className="doc-note doc-note-error">{d.error}</p>}
      {stuck && (
        <p className="doc-note" role="status" data-testid="doc-queued-long">
          {t.queuedLong}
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
        // Added under an answer, where the list is not on the page: it belongs to the next question.
        if (started) setChosen((l) => [...l, added.id]);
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

  async function remove(d: DocumentInfo) {
    if (!window.confirm(t.confirmDelete)) return;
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
    void runAsk(q, chosenDocs.length ? chosenDocs.map((d) => d.id) : null, null);
  }

  /** Streams one answer; with `replaceId` (retry) the failed card is replaced in place by the new attempt. */
  async function runAsk(q: string, documentIds: string[] | null, replaceId: number | null) {
    const controller = new AbortController();
    abortRef.current = controller;
    setAsking(true);
    const id = replaceId ?? ++answerSeq;
    const blank: Answer = {
      id,
      question: q,
      documentIds,
      text: "",
      sources: [],
      cited: [],
      done: false,
      uncited: false,
      check: null,
      localOnly: false,
      retrieval: null,
      notes: [],
      provider: null,
      locality: null,
      error: null,
    };
    setAnswers((prev) => (replaceId === null ? [...prev, blank] : prev.map((a) => (a.id === id ? blank : a))));
    const patch = (f: (a: Answer) => Answer) => setAnswers((prev) => prev.map((a) => (a.id === id ? f(a) : a)));
    try {
      await streamAsk(
        q,
        documentIds,
        (e: AskEvent) => {
          if (e.type === "meta")
            patch((a) => ({ ...a, sources: e.sources, localOnly: !!e.local_only, retrieval: e.retrieval, notes: e.notes }));
          else if (e.type === "start") patch((a) => ({ ...a, provider: `${e.provider} · ${e.model}`, locality: e.locality }));
          else if (e.type === "delta") patch((a) => ({ ...a, text: a.text + e.text }));
          else if (e.type === "done")
            patch((a) => ({ ...a, done: true, cited: e.cited, uncited: !!e.uncited, check: askCheck(e) }));
          else if (e.type === "error") patch((a) => ({ ...a, done: true, error: failureFromEvent(e.message, !!a.text) }));
        },
        controller.signal,
      );
    } catch (e) {
      const aborted = controller.signal.aborted;
      patch((a) => ({
        ...a,
        done: true,
        error: failureFromError(e, { aborted, partial: !!a.text, stopped: uz.chat.stopped, fallback: uz.chat.loadError }),
      }));
    } finally {
      setAsking(false);
      abortRef.current = null;
    }
  }

  if (!user) return <PageState failed={failed} />;

  const stuck = (d: DocumentInfo) =>
    d.status === "queued" && checkedAt !== null && checkedAt - Date.parse(d.created_at) > QUEUED_LONG_MS;
  const picked = docs.filter((d) => chosen.includes(d.id));
  // A file added to the question is waited for; it can also be taken off the question.
  const waiting = picked.some((d) => d.status === "queued" || d.status === "parsing");
  const broken = picked.filter((d) => d.status === "failed");
  const hint = waiting
    ? picked.some(stuck)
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
      {chosenDocs.length ? t.chosen(chosenDocs.length) : t.allReady}
    </>
  );
  const scope = started ? (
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
  ) : chosenDocs.length > 0 ? (
    <button type="button" className="ghost doc-scope" onClick={() => setChosen([])} title={t.clearChosen} data-testid="ask-scope">
      {scopeText}
      <IconClose size={13} />
      <span className="sr-only">{t.clearChosen}</span>
    </button>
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
        placeholder={started ? t.askNext : t.askPlaceholder}
        label={t.askTitle}
        busy={asking}
        onStop={() => abortRef.current?.abort()}
        blocked={ready.length === 0 || waiting || question.trim().length < 2}
        maxLength={4000}
        sendLabel={t.ask}
        fieldRef={askRef}
        testId="ask-input"
        sendTestId="ask-submit"
        above={started && <ChosenDocs docs={picked} onRemove={toggle} />}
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
          scanned={docs.filter((d) => !!d.ocr_pages && a.sources.some((s) => s.document_id === d.id))}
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

  return (
    <ToolPage title={t.title} started={started} bottom composer={composer} result={result} onRestart={restart}>
      <div className="doc-upload">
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

      {docs.length > 0 && (
        <section aria-labelledby="my-docs">
          <h2 id="my-docs" className="list-title">
            {t.mine}
          </h2>
          <ul className="item-list doc-rows">
            {docs.map((d) => (
              <DocRow
                key={d.id}
                d={d}
                chosen={d.status === "ready" && chosen.includes(d.id)}
                stuck={stuck(d)}
                onToggle={() => toggle(d.id)}
                onConfidential={() => void markConfidential(d)}
                onDelete={() => void remove(d)}
              />
            ))}
          </ul>
        </section>
      )}
    </ToolPage>
  );
}
