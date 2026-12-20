// SSE client for the AI analysis assistant:
// POST /api/analysis/ask (plan → computed result → interpretation) and POST /api/analysis/runs/{id}/interpret.

import { errorFrom, type AnalysisRun, type NumberCheck, type ToolName } from "@/lib/api";
import { parseSse } from "@/lib/chatStream";

export type AnalysisEvent =
  | { type: "meta"; local_only: boolean; dataset_confidential: boolean; privacy_findings: string[] }
  | {
      type: "plan";
      tool: ToolName | null;
      params: Record<string, unknown> | null;
      source: "llm" | "user";
      attempts?: number;
      provider?: string;
      model?: string;
      column_corrections?: string[];
      /** deterministic fixes of the AI plan (e.g. log of a log, missing time column, OLS on panel data) */
      adjustments?: string[];
      reason?: string;
    }
  | { type: "result"; run: AnalysisRun }
  | { type: "start"; provider: string; model: string; locality: "local" | "cloud" }
  | { type: "delta"; text: string }
  | { type: "done"; run_id: number; check: NumberCheck; latency_ms: number }
  | { type: "error"; code: string; message: string };

/** POST a JSON body and dispatch the SSE events of the response (shared by the AI streaming endpoints). */
export async function postSse<E>(url: string, body: unknown, onEvent: (e: E) => void, signal: AbortSignal) {
  const res = await fetch(url, {
    method: "POST",
    headers: { "content-type": "application/json", accept: "text/event-stream" },
    body: JSON.stringify(body),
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
    const parsed = parseSse<E>(buffer);
    buffer = parsed.rest;
    parsed.events.forEach(onEvent);
  }
}

const stream = (url: string, body: unknown, onEvent: (e: AnalysisEvent) => void, signal: AbortSignal) =>
  postSse<AnalysisEvent>(url, body, onEvent, signal);

export const streamAnalysisAsk = (
  body: { dataset_id: string; question: string },
  onEvent: (e: AnalysisEvent) => void,
  signal: AbortSignal,
) => stream("/api/analysis/ask", body, onEvent, signal);

export const streamInterpret = (runId: number, onEvent: (e: AnalysisEvent) => void, signal: AbortSignal) =>
  stream(`/api/analysis/runs/${runId}/interpret`, {}, onEvent, signal);
