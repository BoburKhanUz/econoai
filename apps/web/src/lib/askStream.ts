// SSE client for POST /api/documents/ask (answers with numbered [n] sources; not stored on the server).

import { errorFrom, type AnswerCheck } from "@/lib/api";
import { readSse } from "@/lib/chatStream";

export interface SourceArticle {
  title: string;
  authors: string[];
}

export interface AskSource {
  n: number;
  /** the whole passage can be read with it; answers stored before 2026-12-29 have none */
  chunk_id?: number;
  document_id: string;
  document_title: string;
  /** in a collection of papers: whose words these are (ADR-048) */
  article?: SourceArticle | null;
  heading: string;
  page_from: number | null;
  page_to: number | null;
  page_label: string;
  kind: "text" | "table";
  excerpt: string;
  /** a stored chat answer whose document was deleted later: the excerpt is gone */
  deleted?: boolean;
}

export type AskEvent =
  | {
      type: "meta";
      sources: AskSource[];
      retrieval: "hybrid" | "fulltext";
      notes: string[];
      route_reason: string | null;
      local_only: boolean | null;
      privacy_findings: string[];
      persisted: false;
    }
  | { type: "start"; provider: string; model: string; locality: "local" | "cloud"; skipped: { provider: string; kind: string }[] }
  | { type: "delta"; text: string }
  | {
      type: "done";
      cited: number[];
      uncited?: boolean;
      not_found?: boolean;
      no_sources: boolean;
      latency_ms: number;
      /** Markers pointing to excerpts that were not given ("[7]" with 5 sources); absent when nothing was retrieved. */
      invalid_markers?: string[];
      /** Numbers checked against the retrieved excerpts and the question (rule 10); absent when nothing was retrieved. */
      numbers?: { checked: number; verified: string[]; unverified: string[] };
    }
  | { type: "error"; code: string; message: string };

export async function streamAsk(
  question: string,
  documentIds: string[] | null,
  onEvent: (e: AskEvent) => void,
  signal: AbortSignal,
): Promise<void> {
  const res = await fetch("/api/documents/ask", {
    method: "POST",
    headers: { "content-type": "application/json", accept: "text/event-stream" },
    body: JSON.stringify({ question, document_ids: documentIds }),
    credentials: "same-origin",
    signal,
  });
  if (!res.ok || !res.body) throw await errorFrom(res);
  await readSse<AskEvent>(res.body, onEvent, signal);
}

/** What an answer's warnings are made of. */
export interface AskCheck {
  invalidMarkers: string[];
  unverified: string[];
}

/** Deterministic check of a finished answer (`app/documents/qa.py` `answer_check`) carried by a `done` event, in the
 * form a stored chat answer has it; null when the server sent none (no excerpts were retrieved). */
export function askCheck(e: Extract<AskEvent, { type: "done" }>): AnswerCheck | null {
  if (!e.invalid_markers && !e.numbers) return null;
  return {
    cited: e.cited,
    uncited: !!e.uncited,
    not_found: !!e.not_found,
    invalid_markers: e.invalid_markers ?? [],
    numbers: e.numbers ?? { checked: 0, verified: [], unverified: [] },
  };
}
