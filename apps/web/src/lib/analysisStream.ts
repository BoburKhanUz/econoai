// SSE client for the AI analysis assistant:
// POST /api/analysis/ask (plan → computed result → interpretation) and POST /api/analysis/runs/{id}/interpret.

import { errorFrom, type AnalysisRun, type Conversation, type NumberCheck, type ToolName } from "@/lib/api";
import { readSse } from "@/lib/chatStream";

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
  /** N-3: the draft failed the program's check; it is rewritten once (new text follows as `delta`) */
  | { type: "rewrite"; problems: string[] }
  | {
      type: "done";
      run_id: number;
      /** the text that was checked and stored (after a kept rewrite, the rewritten text) */
      text?: string;
      check: NumberCheck;
      first_check?: NumberCheck | null;
      rewrites?: number;
      rewrite_kept?: boolean | null;
      rewrite_error?: string | null;
      latency_ms: number;
    }
  | { type: "error"; code: string; message: string };

/** POST a JSON body and dispatch the SSE events of the response (shared by the AI streaming endpoints). */
export async function postSse<E extends { type: string }>(
  url: string,
  body: unknown,
  onEvent: (e: E) => void,
  signal: AbortSignal,
) {
  const res = await fetch(url, {
    method: "POST",
    headers: { "content-type": "application/json", accept: "text/event-stream" },
    body: JSON.stringify(body),
    credentials: "same-origin",
    signal,
  });
  if (!res.ok || !res.body) throw await errorFrom(res);
  await readSse<E>(res.body, onEvent, signal);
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

/** Events of an analysis turn in a conversation: `turn`, then the analysis assistant's events, then `saved`. */
export type ChatAnalysisEvent =
  | AnalysisEvent
  | { type: "turn"; user_message_id: number; conversation: Conversation }
  /** The question is ambiguous: the AI asks back, nothing is computed. A `done` with the question's text follows. */
  | { type: "clarify"; question: string; options: string[] }
  | { type: "done"; text: string; clarify: true; check: null; latency_ms?: number | null }
  | { type: "saved"; message_id: number | null; run_id: number | null };

/** POST /api/chat/conversations/{id}/analyze: the AI picks a tool for the attached dataset, the code computes it,
 * the AI interprets the stored result; both messages are saved in the conversation. */
export const streamChatAnalysis = (
  conversationId: string,
  body: { dataset_id: string; question: string; /** see TurnBody */ replace?: boolean },
  onEvent: (e: ChatAnalysisEvent) => void,
  signal: AbortSignal,
) => postSse<ChatAnalysisEvent>(`/api/chat/conversations/${conversationId}/analyze`, body, onEvent, signal);
