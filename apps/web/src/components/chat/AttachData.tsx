"use client";

import Link from "next/link";
import { useEffect, useRef, useState, type RefObject } from "react";

import type { Attachments } from "@/components/chat/useAttachments";
import { IconAlert, IconChart, IconCheck, IconClose, IconDocument, IconPlus, IconUpload } from "@/components/ui/icons";
import { uz } from "@/i18n/uz";
import { api, ApiError, type DatasetInfo, type DocumentInfo } from "@/lib/api";
import { attachmentOf, isParsing, MAX_DOCS, type Attachment, type DocAttachment } from "@/lib/attachments";

const t = uz.chat;
const RECENT = 8;

/** One kind of file (a chip on the start screen asks for it) or both (the + button). */
export type AttachGroup = "data" | "docs" | "all";

const errorText = (e: unknown) => (e instanceof ApiError ? e.message : t.loadError);

function UploadButton({
  label,
  accept,
  busy,
  disabled,
  onFile,
  testId,
}: {
  label: string;
  accept: string;
  busy: boolean;
  disabled: boolean;
  onFile: (file: File) => void;
  testId: string;
}) {
  return (
    <label className="button secondary file-button">
      <IconUpload size={15} />
      {busy ? t.uploading : label}
      <input
        type="file"
        accept={accept}
        disabled={disabled}
        onChange={(e) => {
          const file = e.target.files?.[0];
          e.target.value = ""; // the same file can be chosen again after an error
          if (file) onFile(file);
        }}
        data-testid={testId}
      />
    </label>
  );
}

/**
 * «Fayl biriktirish»: attach a dataset (CSV/XLSX, for an analysis) or documents (PDF/DOCX, for an answer from their
 * text) to the next questions — uploaded here (confidential in a confidential conversation) or uploaded before.
 * World Bank, SIAT and IMF imports stay on /analysis.
 */
export function AttachData({
  attachments,
  confidential,
  disabled,
  composerRef,
  open,
  onOpenChange: setOpen,
}: {
  attachments: Attachments;
  /** the conversation is (or will be) local-only: an upload here is confidential too */
  confidential: boolean;
  disabled?: boolean;
  /** gets the focus once a file is attached */
  composerRef: RefObject<HTMLTextAreaElement | null>;
  /** null: closed */
  open: AttachGroup | null;
  onOpenChange: (open: AttachGroup | null) => void;
}) {
  const { docs, attachDataset, attachDoc, detachDoc } = attachments;
  const [datasets, setDatasets] = useState<DatasetInfo[] | null>(null);
  const [ready, setReady] = useState<DocumentInfo[] | null>(null);
  const [uploading, setUploading] = useState<"dataset" | "document" | null>(null);
  const [error, setError] = useState<string | null>(null);
  const buttonRef = useRef<HTMLButtonElement | null>(null);
  const root = useRef<HTMLDivElement | null>(null);

  // A click elsewhere or Escape closes the panel (a chip opens it without moving the focus into it).
  useEffect(() => {
    if (!open) return;
    const outside = (e: PointerEvent) => {
      if (!root.current?.contains(e.target as Node)) setOpen(null);
    };
    const escape = (e: KeyboardEvent) => {
      if (e.key !== "Escape") return;
      setOpen(null);
      buttonRef.current?.focus();
    };
    window.addEventListener("pointerdown", outside);
    window.addEventListener("keydown", escape);
    return () => {
      window.removeEventListener("pointerdown", outside);
      window.removeEventListener("keydown", escape);
    };
  }, [open, setOpen]);

  // Read again every time the panel opens: documents become ready in the background.
  useEffect(() => {
    if (!open) return;
    let ignore = false;
    const fail = (e: unknown) => !ignore && setError(errorText(e));
    api
      .datasets()
      .then((d) => !ignore && setDatasets(d))
      .catch(fail);
    api
      .documents()
      .then((d) => !ignore && setReady(d.filter((x) => x.status === "ready")))
      .catch(fail);
    return () => {
      ignore = true;
    };
  }, [open]);

  function close() {
    setOpen(null);
    buttonRef.current?.focus();
  }

  function attached() {
    setOpen(null);
    composerRef.current?.focus();
  }

  function pick(d: DatasetInfo) {
    attachDataset(attachmentOf(d));
    attached();
  }

  async function upload(kind: "dataset" | "document", file: File) {
    setUploading(kind);
    setError(null);
    try {
      if (kind === "dataset") pick(await api.uploadDataset(file, confidential));
      else {
        attachDoc(await api.uploadDocument(file, confidential));
        attached();
      }
    } catch (e) {
      setError(errorText(e));
    } finally {
      setUploading(null);
    }
  }

  const full = docs.length >= MAX_DOCS;

  return (
    <div className="attach" ref={root}>
      <button
        ref={buttonRef}
        type="button"
        className="prompt-icon"
        aria-expanded={open !== null}
        aria-controls="attach-panel"
        onClick={() => {
          setError(null);
          setOpen(open ? null : "all");
        }}
        disabled={disabled}
        aria-label={t.attach}
        title={t.attach}
        data-testid="attach-data"
      >
        <IconPlus size={20} />
      </button>
      {open && (
        <div
          id="attach-panel"
          className="attach-panel"
          role="group"
          aria-label={t.attachTitle}
          data-group={open}
          data-testid="attach-panel"
        >
          <div className="attach-panel-head">
            <strong>{open === "data" ? t.dataTitle : open === "docs" ? t.docsTitle : t.attachTitle}</strong>
            <button type="button" className="prompt-icon" onClick={close} aria-label={t.closeAttach} title={t.closeAttach}>
              <IconClose size={16} />
            </button>
          </div>
          {confidential && <p className="muted small">{t.confidentialUploadNote}</p>}
          {error && (
            <p className="error small" role="alert">
              {error}
            </p>
          )}

          {open !== "docs" && (
            <section className="attach-group" aria-label={t.dataGroup}>
              {open === "all" && (
                <p className="attach-group-title">
                  <IconChart size={15} />
                  {t.dataGroup}
                </p>
              )}
              <UploadButton
                label={t.uploadNew}
                accept=".csv,.tsv,.txt,.xlsx,text/csv,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
                busy={uploading === "dataset"}
                disabled={uploading !== null}
                onFile={(f) => void upload("dataset", f)}
                testId="attach-upload"
              />
              {datasets === null && !error && <p className="muted small">{uz.admin.loading}</p>}
              {datasets?.length === 0 && <p className="muted small">{t.noDatasets}</p>}
              {datasets && datasets.length > 0 && (
                <ul className="attach-list" aria-label={t.recent}>
                  {datasets.slice(0, RECENT).map((d) => (
                    <li key={d.id}>
                      <button type="button" className="attach-item" onClick={() => pick(d)} data-testid="attach-item">
                        <span className="attach-item-title">{d.title}</span>
                        <span className="muted small">{t.attachedRows(d.rows)}</span>
                      </button>
                    </li>
                  ))}
                </ul>
              )}
              <Link className="small" href="/analysis">
                {t.moreSources} →
              </Link>
            </section>
          )}

          {open !== "data" && (
            <section className="attach-group" aria-label={t.docGroup}>
              {open === "all" && (
                <p className="attach-group-title">
                  <IconDocument size={15} />
                  {t.docGroup}
                </p>
              )}
              <UploadButton
                label={t.docUploadNew}
                accept="application/pdf,.pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document,.docx"
                busy={uploading === "document"}
                disabled={uploading !== null || full}
                onFile={(f) => void upload("document", f)}
                testId="attach-doc-upload"
              />
              {full && <p className="muted small">{t.docLimit(MAX_DOCS)}</p>}
              {ready?.length === 0 && <p className="muted small">{t.noDocs}</p>}
              {ready && ready.length > 0 && (
                <>
                  <p className="muted small">{t.docRecent}</p>
                  <ul className="attach-list" aria-label={t.docRecent}>
                    {ready.map((d) => {
                      const on = docs.some((x) => x.id === d.id);
                      return (
                        <li key={d.id}>
                          {/* several may be chosen: the panel stays open */}
                          <button
                            type="button"
                            className="attach-item"
                            aria-pressed={on}
                            disabled={!on && full}
                            onClick={() => (on ? detachDoc(d.id) : attachDoc(d))}
                            data-testid="attach-doc-item"
                          >
                            <span className="attach-item-title">{d.title}</span>
                            {!d.own && <span className="muted small">{uz.documents.library}</span>}
                            {on && <IconCheck size={14} />}
                          </button>
                        </li>
                      );
                    })}
                  </ul>
                </>
              )}
            </section>
          )}
        </div>
      )}
    </div>
  );
}

function RemoveButton({ title, onRemove, disabled, testId }: { title: string; onRemove: () => void; disabled?: boolean; testId: string }) {
  return (
    <button
      type="button"
      className="link"
      onClick={onRemove}
      disabled={disabled}
      aria-label={t.removeAttachment(title)}
      data-testid={testId}
    >
      <IconClose size={13} />
    </button>
  );
}

function DatasetChip({ a, onRemove, disabled }: { a: Attachment; onRemove: () => void; disabled?: boolean }) {
  return (
    <div className="attachment-chip" data-testid="attachment">
      <IconChart size={16} />
      <span className="sr-only">{t.attachedLabel}: </span>
      <span className="attachment-title">{a.title}</span>
      {a.rows !== undefined && <span className="muted small">{t.attachedRows(a.rows)}</span>}
      <RemoveButton title={a.title} onRemove={onRemove} disabled={disabled} testId="attachment-remove" />
    </div>
  );
}

function DocChip({ d, onRemove, disabled }: { d: DocAttachment; onRemove: () => void; disabled?: boolean }) {
  const failed = d.status === "failed";
  return (
    <div
      className={`attachment-chip ${failed ? "attachment-failed" : ""}`.trim()}
      data-testid="attachment-doc"
      data-status={d.status}
    >
      {failed ? <IconAlert size={16} /> : <IconDocument size={16} />}
      <span className="sr-only">{t.attachedLabel}: </span>
      <span className="attachment-title">{d.title}</span>
      {isParsing(d) && <span className="attachment-state">{t.docParsing}</span>}
      {failed && <span className="attachment-state">{t.docFailed}</span>}
      <RemoveButton title={d.title} onRemove={onRemove} disabled={disabled} testId="attachment-doc-remove" />
    </div>
  );
}

/** What is attached, above the text field (× detaches), and why the question has to wait, if it has to. */
export function AttachmentChips({ attachments, disabled }: { attachments: Attachments; disabled?: boolean }) {
  const { dataset, docs, block, attachDataset, detachDoc } = attachments;
  if (!dataset && docs.length === 0) return null;
  const failed = docs.filter((d) => d.status === "failed");
  const behind = Math.max(0, ...docs.map((d) => (d.status === "queued" && d.ahead) || 0));
  return (
    <div className="attachments">
      {dataset && <DatasetChip a={dataset} onRemove={() => attachDataset(null)} disabled={disabled} />}
      {docs.map((d) => (
        <DocChip key={d.id} d={d} onRemove={() => detachDoc(d.id)} disabled={disabled} />
      ))}
      {failed.length > 0 && (
        <p className="attachment-note attachment-note-error" role="alert" data-testid="attachment-note">
          {failed.map((d) => t.docFailedNote(d.title, d.error || t.docUnknownError)).join(" ")} {t.docRemoveHint}
        </p>
      )}
      {block === "parsing" && (
        <p className="attachment-note" role="status" data-testid="attachment-note">
          {docs.some((d) => d.slow)
            ? uz.documents.queuedLong
            : behind
              ? uz.documents.queuedBehind(behind)
              : t.docWait}
        </p>
      )}
    </div>
  );
}

/** Placeholder of the text field for what is attached; null when nothing is. */
export function attachedPlaceholder({ dataset, docs }: Pick<Attachments, "dataset" | "docs">): string | null {
  if (dataset) return t.placeholderData(dataset.title);
  if (docs.length === 0) return null;
  return docs.length === 1 ? t.placeholderData(docs[0].title) : t.placeholderDocs(docs.length);
}
