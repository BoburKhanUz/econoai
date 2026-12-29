// Files attached to the next chat question: one dataset, or up to MAX_DOCS documents — never both. Pure list logic;
// the state lives in components/chat/useAttachments.ts.
import type { DatasetInfo, DocumentInfo } from "@/lib/api";

/** Limit of the /turn request. */
export const MAX_DOCS = 10;
/** A document still queued after this long means the worker is probably not taking jobs. */
export const QUEUED_LONG_MS = 2 * 60 * 1000;

/** Why a queued document still waits: "behind" another file the worker is reading, or "stuck" (no worker is working). */
export function queueState(d: { status: DocumentInfo["status"]; ahead?: number | null }, waitedMs: number): "behind" | "stuck" | null {
  if (d.status !== "queued") return null;
  if (d.ahead) return "behind";
  return waitedMs > QUEUED_LONG_MS ? "stuck" : null;
}

/** An attached dataset (the list gives columns for example questions). */
export interface Attachment {
  id: string;
  title: string;
  rows?: number;
  columns?: DatasetInfo["columns"];
}

export interface DocAttachment {
  id: string;
  title: string;
  status: DocumentInfo["status"];
  error: string | null;
  /** when it was attached here (ms), to notice one stuck in the queue */
  since: number;
  /** still queued after QUEUED_LONG_MS although no other file is being read */
  slow: boolean;
  /** files before this one in the queue */
  ahead: number | null;
}

export const attachmentOf = (d: DatasetInfo): Attachment => ({
  id: d.id,
  title: d.title,
  rows: d.rows,
  columns: d.columns,
});

type DocState = Pick<DocumentInfo, "id" | "title" | "status" | "error"> & Partial<Pick<DocumentInfo, "ahead">>;

export const docAttachment = (d: DocState, now: number): DocAttachment => ({
  id: d.id,
  title: d.title,
  status: d.status,
  error: d.error,
  since: now,
  slow: false,
  ahead: d.ahead ?? null,
});

/** Adds a document (once, up to MAX_DOCS). */
export function addDoc(list: DocAttachment[], d: DocAttachment): DocAttachment[] {
  return list.length >= MAX_DOCS || list.some((x) => x.id === d.id) ? list : [...list, d];
}

/** Takes over the state the server reports; a document that was detached meanwhile stays out. */
export function updateDoc(list: DocAttachment[], d: DocState, now: number): DocAttachment[] {
  return list.map((x) =>
    x.id === d.id
      ? {
          ...x,
          title: d.title,
          status: d.status,
          error: d.error,
          slow: queueState(d, now - x.since) === "stuck",
          ahead: d.ahead ?? null,
        }
      : x,
  );
}

export const isParsing = (d: DocAttachment) => d.status === "queued" || d.status === "parsing";

/** Why the question cannot be sent yet: a document is still being read, or could not be read. */
export function docsBlock(list: DocAttachment[]): "parsing" | "failed" | null {
  if (list.some((d) => d.status === "failed")) return "failed";
  return list.some(isParsing) ? "parsing" : null;
}

/** Home page → chat: /chat?q=…&d=<dataset> or &doc=<document>&doc=…. */
export function chatHref(q: string, dataset: { id: string } | null, docs: { id: string }[]): string {
  const params = new URLSearchParams({ q });
  if (dataset) params.set("d", dataset.id);
  else for (const d of docs) params.append("doc", d.id);
  return `/chat?${params.toString()}`;
}
