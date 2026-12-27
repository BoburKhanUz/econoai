"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";

import { IconChart, IconClose, IconPlus, IconUpload } from "@/components/ui/icons";
import { uz } from "@/i18n/uz";
import { api, ApiError, type DatasetInfo } from "@/lib/api";

const t = uz.chat;
const RECENT = 8;

/** What the composer needs to know about the attached dataset (the list gives columns for example questions). */
export interface Attachment {
  id: string;
  title: string;
  rows?: number;
  columns?: DatasetInfo["columns"];
}

export const attachmentOf = (d: DatasetInfo): Attachment => ({
  id: d.id,
  title: d.title,
  rows: d.rows,
  columns: d.columns,
});

/**
 * «Ma'lumot fayli»: attach a dataset to the next questions. Upload a CSV/XLSX here (marked confidential in a
 * confidential conversation) or pick one uploaded before; World Bank, SIAT and IMF imports stay on /analysis.
 */
export function AttachData({
  confidential,
  disabled,
  onAttach,
}: {
  /** the conversation is (or will be) local-only: an upload here is confidential too */
  confidential: boolean;
  disabled?: boolean;
  onAttach: (a: Attachment) => void;
}) {
  const [open, setOpen] = useState(false);
  const [list, setList] = useState<DatasetInfo[] | null>(null);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const fileRef = useRef<HTMLInputElement | null>(null);
  const buttonRef = useRef<HTMLButtonElement | null>(null);

  useEffect(() => {
    if (!open || list !== null) return;
    let ignore = false;
    api
      .datasets()
      .then((d) => !ignore && setList(d))
      .catch((e) => !ignore && setError(e instanceof ApiError ? e.message : t.loadError));
    return () => {
      ignore = true;
    };
  }, [open, list]);

  function close() {
    setOpen(false);
    buttonRef.current?.focus();
  }

  function pick(d: DatasetInfo) {
    onAttach(attachmentOf(d));
    close();
  }

  async function upload(file: File) {
    setUploading(true);
    setError(null);
    try {
      const d = await api.uploadDataset(file, confidential);
      setList((l) => [d, ...(l ?? [])]);
      pick(d);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : t.loadError);
    } finally {
      setUploading(false);
      if (fileRef.current) fileRef.current.value = "";
    }
  }

  return (
    <div className="attach">
      <button
        ref={buttonRef}
        type="button"
        className="secondary small-button attach-button"
        aria-expanded={open}
        aria-controls="attach-panel"
        onClick={() => setOpen(!open)}
        disabled={disabled}
        data-testid="attach-data"
      >
        <IconPlus size={14} />
        {t.attach}
      </button>
      {open && (
        <div
          id="attach-panel"
          className="attach-panel"
          role="group"
          aria-label={t.attachTitle}
          onKeyDown={(e) => e.key === "Escape" && close()}
          data-testid="attach-panel"
        >
          <div className="attach-panel-head">
            <strong>{t.attachTitle}</strong>
            <button type="button" className="link small" onClick={close} aria-label={t.closeAttach}>
              <IconClose size={14} />
            </button>
          </div>
          <label className="button file-button">
            <IconUpload size={16} />
            {uploading ? t.uploading : t.uploadNew}
            <input
              ref={fileRef}
              type="file"
              accept=".csv,.tsv,.txt,.xlsx,text/csv,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
              disabled={uploading}
              onChange={(e) => {
                const file = e.target.files?.[0];
                if (file) void upload(file);
              }}
              data-testid="attach-upload"
            />
          </label>
          {confidential && <p className="muted small">{t.confidentialUploadNote}</p>}
          {error && (
            <p className="error small" role="alert">
              {error}
            </p>
          )}
          <p className="attach-sub">{t.recent}</p>
          {list === null && !error && <p className="muted small">{uz.admin.loading}</p>}
          {list?.length === 0 && <p className="muted small">{t.noDatasets}</p>}
          {list && list.length > 0 && (
            <ul className="attach-list">
              {list.slice(0, RECENT).map((d) => (
                <li key={d.id}>
                  <button type="button" className="attach-item" onClick={() => pick(d)} data-testid="attach-item">
                    <IconChart size={14} />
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
        </div>
      )}
    </div>
  );
}

/** The attached dataset above the text field; × detaches it (the next question goes to plain chat). */
export function AttachmentChip({ a, onRemove, disabled }: { a: Attachment; onRemove: () => void; disabled?: boolean }) {
  return (
    <div className="attachment-chip" data-testid="attachment">
      <IconChart size={14} />
      <span className="sr-only">{t.attachedLabel}: </span>
      <span className="attachment-title">{a.title}</span>
      {a.rows !== undefined && <span className="muted small">{t.attachedRows(a.rows)}</span>}
      <button
        type="button"
        className="link"
        onClick={onRemove}
        disabled={disabled}
        aria-label={t.removeAttachment(a.title)}
        data-testid="attachment-remove"
      >
        <IconClose size={13} />
      </button>
    </div>
  );
}
