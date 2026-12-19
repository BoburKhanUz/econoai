// SSE client for POST /api/documents/ask (answers with numbered [n] sources; not stored on the server).

import { errorFrom } from "@/lib/api";
import { parseSse } from "@/lib/chatStream";

export interface AskSource {
  n: number;
  document_id: string;
  document_title: string;
  heading: string;
  page_from: number | null;
  page_to: number | null;
  page_label: string;
  kind: "text" | "table";
  excerpt: string;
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
  | { type: "done"; cited: number[]; uncited?: boolean; no_sources: boolean; latency_ms: number }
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
  const reader = res.body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += value.replace(/\r\n/g, "\n");
    const parsed = parseSse<AskEvent>(buffer);
    buffer = parsed.rest;
    parsed.events.forEach(onEvent);
  }
}

/** Split an answer into text and [n] citation markers (only n that exist among the sources). */
export function splitCitations(text: string, nSources: number): (string | number)[] {
  const out: (string | number)[] = [];
  let last = 0;
  for (const m of text.matchAll(/\[(\d{1,2})\]/g)) {
    const n = Number(m[1]);
    if (n < 1 || n > nSources) continue;
    if (m.index > last) out.push(text.slice(last, m.index));
    out.push(n);
    last = m.index + m[0].length;
  }
  if (last < text.length) out.push(text.slice(last));
  return out;
}
