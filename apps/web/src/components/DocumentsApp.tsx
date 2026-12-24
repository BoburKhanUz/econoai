"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import { AppNav, PageState, useRequireUser } from "@/components/AppNav";
import { CitedText, type CitedTextLabels } from "@/components/research/CitedText";
import { AiMark, Caret, CheckChip, ModelBadge, PrivacyNotice, StreamingDots } from "@/components/ui/ai";
import { InputAids } from "@/components/ui/ExampleChips";
import { IconDocument, IconLock, IconSparkle, IconUpload } from "@/components/ui/icons";
import { RetryError } from "@/components/ui/RetryError";
import { uz } from "@/i18n/uz";
import { api, ApiError, type DocumentInfo } from "@/lib/api";
import { askCheck, streamAsk, type AskCheck, type AskEvent, type AskSource } from "@/lib/askStream";
import { failureFromError, failureFromEvent, type StreamFailure } from "@/lib/streamFailure";
import { submitOnModEnter } from "@/lib/submitShortcut";

const t = uz.documents;
const citeLabels: CitedTextLabels = { invalidMarker: t.invalidMarker, unverifiedNumber: t.unverifiedNumber, citeTitle: t.citeTitle };
const POLL_MS = 3000;
/** A document still queued after this long means the worker is probably not taking jobs. */
const QUEUED_LONG_MS = 2 * 60 * 1000;

function formatSize(bytes: number): string {
  return bytes < 1024 * 1024 ? `${Math.max(1, Math.round(bytes / 1024))} KB` : `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}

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

function AnswerView({ a, onRetry, retryDisabled }: { a: Answer; onRetry: () => void; retryDisabled: boolean }) {
  // Source anchors are per answer, so [n] in an older answer does not jump to a newer answer's list.
  const prefix = `a${a.id}-src-`;
  const check = a.done ? a.check : null;
  return (
    <article className="answer ai-card" data-testid="answer" aria-busy={!a.done}>
      <p className="answer-q">
        <AiMark />
        <span>{a.question}</span>
      </p>
      <div className="msg-body">
        {a.text ? (
          <CitedText text={a.text} nSources={a.sources.length} prefix={prefix} unverified={check?.unverified ?? []} labels={citeLabels} />
        ) : (
          !a.done && !a.error && <StreamingDots label={t.thinking} />
        )}
        {a.text && !a.done && <Caret />}
      </div>
      {a.error && <RetryError failure={a.error} onRetry={onRetry} disabled={retryDisabled} testId="answer-error" />}
      <div className="msg-meta">
        {a.locality && <ModelBadge locality={a.locality} />}
        {a.provider && <span>{a.provider}</span>}
        {a.retrieval === "fulltext" && <span>{t.fulltextOnly}</span>}
        {a.notes.map((n) => (
          <span key={n}>{n}</span>
        ))}
      </div>
      {a.localOnly && <PrivacyNotice>{t.localOnly}</PrivacyNotice>}
      {a.done && a.sources.length > 0 && (a.uncited || check) && (
        <div className="review-check" data-testid="answer-check" aria-label={uz.ai.checks} role="group">
          {a.uncited && (
            <CheckChip kind="warn" role="status">
              {t.uncited}
            </CheckChip>
          )}
          {check && check.invalidMarkers.length > 0 && (
            <CheckChip kind="warn" role="alert" testId="answer-invalid-markers">
              {t.checkInvalid(check.invalidMarkers.join(", "))}
            </CheckChip>
          )}
          {check && check.unverified.length > 0 && (
            <CheckChip kind="unverified" role="alert" testId="answer-unverified">
              {t.checkNumbers(check.unverified.join(", "))}
            </CheckChip>
          )}
          {check && !a.uncited && !check.invalidMarkers.length && !check.unverified.length && (
            <CheckChip kind="ok" testId="answer-check-ok">
              {t.checkOk}
            </CheckChip>
          )}
        </div>
      )}
      {a.sources.length > 0 && (
        <details open className="sources">
          <summary>{t.sources}</summary>
          <ol>
            {a.sources.map((s) => (
              <li key={s.n} id={`${prefix}${s.n}`} className={a.cited.includes(s.n) ? "cited" : undefined} data-testid="source">
                <strong>
                  [{s.n}] {s.document_title}
                </strong>
                {s.heading && ` — ${t.section}: ${s.heading}`}
                {s.page_label && `, ${s.page_label}`}
                {s.kind === "table" && ` (${t.table})`}
                <blockquote className={s.kind === "table" ? "table-excerpt" : undefined}>{s.excerpt}</blockquote>
              </li>
            ))}
          </ol>
        </details>
      )}
    </article>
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
  const [scope, setScope] = useState<string>("all");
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

  async function upload(file: File) {
    setUploading(true);
    setError(null);
    try {
      await api.uploadDocument(file, confidentialUpload);
      await reload();
    } catch (e) {
      setError(e instanceof ApiError ? e.message : uz.chat.loadError);
    } finally {
      setUploading(false);
      if (fileRef.current) fileRef.current.value = "";
    }
  }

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
      if (scope === d.id) setScope("all");
      await reload();
    } catch (e) {
      setError(e instanceof ApiError ? e.message : uz.chat.loadError);
    }
  }

  function ask() {
    const q = question.trim();
    if (q.length < 2 || asking) return;
    setQuestion("");
    void runAsk(q, scope === "all" ? null : [scope], null);
  }

  /** Streams one answer; with `replaceId` (retry) the failed card is replaced in place by the new attempt. */
  async function runAsk(q: string, documentIds: string[] | null, replaceId: number | null) {
    const controller = new AbortController();
    abortRef.current = controller;
    setAsking(true);
    const id = replaceId ?? ++answerSeq;
    const blank: Answer = {
      id, question: q, documentIds, text: "", sources: [], cited: [], done: false, uncited: false, check: null, localOnly: false,
      retrieval: null, notes: [], provider: null, locality: null, error: null,
    };
    setAnswers((prev) => (replaceId === null ? [blank, ...prev] : prev.map((a) => (a.id === id ? blank : a))));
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
          else if (e.type === "done") patch((a) => ({ ...a, done: true, cited: e.cited, uncited: !!e.uncited, check: askCheck(e) }));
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
  const ready = docs.filter((d) => d.status === "ready");

  return (
    <>
      <AppNav user={user} />
      <main className="container wide">
        <header className="page-header">
          <p className="eyebrow">
            <span className="module-letter">A</span>
            {uz.shell.moduleA}
          </p>
          <h1>{t.title}</h1>
          <p className="muted">{t.intro}</p>
        </header>

        <section className="card">
          <div className="row upload-row">
            <label className="button file-button">
              <IconUpload size={16} />
              {uploading ? t.uploading : t.upload}
              <input
                ref={fileRef}
                type="file"
                accept="application/pdf,.pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document,.docx"
                disabled={uploading}
                onChange={(e) => {
                  const f = e.target.files?.[0];
                  if (f) void upload(f);
                }}
                data-testid="upload-input"
              />
            </label>
            <label className="check">
              <input type="checkbox" checked={confidentialUpload} onChange={(e) => setConfidentialUpload(e.target.checked)} />
              {t.confidentialUpload}
            </label>
          </div>
          {error && (
            <p className="error" role="alert">
              {error}
            </p>
          )}
          {docs.length === 0 ? (
            <p className="muted">{t.empty}</p>
          ) : (
            <ul className="doc-list">
              {docs.map((d) => (
                <li key={d.id} data-testid="doc">
                  <div>
                    <IconDocument size={16} className="icon doc-icon" />
                    <strong>{d.title}</strong>{" "}
                    <span className={`badge doc-${d.status}`} data-testid="doc-status">
                      {t.statuses[d.status]}
                    </span>{" "}
                    {d.confidential && (
                      <span className="badge badge-local" title={d.confidential_reason ? t.confidentialReasons[d.confidential_reason] : undefined}>
                        <IconLock size={12} />
                        {t.confidentialBadge}
                      </span>
                    )}
                    <div className="muted small">
                      {[
                        d.filename,
                        formatSize(d.size_bytes),
                        !!d.pages && t.pages(d.pages),
                        d.chunks !== null && t.chunks(d.chunks),
                        !!d.ocr_pages && t.ocrPages(d.ocr_pages),
                        d.status === "ready" && !d.embedding_model && t.noEmbeddings,
                      ]
                        .filter(Boolean)
                        .join(" · ")}
                    </div>
                    {d.error && <div className="error small">{d.error}</div>}
                    {d.status === "ready" && !!d.ocr_pages && (
                      <p className="warning small doc-ocr" role="note" data-testid="doc-ocr">
                        {t.ocrUsed(d.ocr_pages)}
                      </p>
                    )}
                    {d.status === "queued" && checkedAt !== null && checkedAt - Date.parse(d.created_at) > QUEUED_LONG_MS && (
                      <p className="warning doc-queued-long" role="status" data-testid="doc-queued-long">
                        {t.queuedLong}
                      </p>
                    )}
                  </div>
                  <div className="chat-actions">
                    {!d.confidential && (
                      <button type="button" className="secondary small-button" onClick={() => void markConfidential(d)}>
                        {t.markConfidential}
                      </button>
                    )}
                    <button type="button" className="secondary danger small-button" onClick={() => void remove(d)}>
                      {t.delete}
                    </button>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </section>

        <section className="card">
          <h2 className="ai-head">
            <AiMark />
            {t.askTitle}
          </h2>
          {ready.length === 0 ? (
            <p className="muted">{t.noReady}</p>
          ) : (
            <form
              className="composer"
              onSubmit={(e) => {
                e.preventDefault();
                ask();
              }}
            >
              <label className="scope">
                {t.askScope}
                <select value={scope} onChange={(e) => setScope(e.target.value)}>
                  <option value="all">{t.allReady}</option>
                  {ready.map((d) => (
                    <option key={d.id} value={d.id}>
                      {d.title}
                    </option>
                  ))}
                </select>
              </label>
              <textarea
                ref={askRef}
                value={question}
                onChange={(e) => setQuestion(e.target.value)}
                onKeyDown={submitOnModEnter}
                placeholder={t.askPlaceholder}
                aria-label={t.askTitle}
                aria-describedby="doc-ask-hint"
                rows={2}
                maxLength={4000}
                data-testid="ask-input"
              />
              {asking ? (
                <button type="button" className="secondary" onClick={() => abortRef.current?.abort()}>
                  {t.stop}
                </button>
              ) : (
                <button type="submit" className="ai-action" disabled={question.trim().length < 2} data-testid="ask-submit">
                  <IconSparkle size={15} />
                  {t.ask}
                </button>
              )}
            </form>
          )}
          {ready.length > 0 && (
            <InputAids
              hintId="doc-ask-hint"
              examples={t.examples}
              disabled={asking}
              onPick={(text) => {
                setQuestion(text);
                askRef.current?.focus();
              }}
              testId="doc-examples"
            />
          )}
          <p className="muted small">
            {t.disclaimer} {t.notPersisted}
          </p>
          <div className="answers" aria-live="polite">
            {answers.map((a) => (
              <AnswerView
                key={a.id}
                a={a}
                onRetry={() => void runAsk(a.question, a.documentIds, a.id)}
                retryDisabled={asking}
              />
            ))}
          </div>
        </section>
      </main>
    </>
  );
}
