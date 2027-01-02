// State of an assistant message in the chat, built from stream events by a pure reducer. The same shape is made from a
// stored message, so a live answer and a reopened one are drawn by the same components.

import type { LiveInterpretation } from "@/components/analysis/RunCard";
import { uz } from "@/i18n/uz";
import type { AnalysisEvent } from "@/lib/analysisStream";
import type { AnalysisRun, AnswerCheck, ChatMessage, ChatTool, NumberCheck } from "@/lib/api";
import type { RouteBy, TurnEvent } from "@/lib/turnStream";

const t = uz.chat;

export type PlanEvent = Extract<AnalysisEvent, { type: "plan" }>;

/** An analysis answer while it streams (built from the events) or as stored (from the run). */
export interface AnalysisView {
  plan: PlanEvent | null;
  run: AnalysisRun | null;
  /** streaming interpretation; null for a stored answer (the run card reads the stored one) */
  live: LiveInterpretation | null;
  /** error before or instead of an interpretation */
  error: string | null;
  streaming: boolean;
}

export type UIMessage = ChatMessage & {
  /** Stable React key: `id` changes from a temporary to the stored one when the answer is saved. */
  key?: string;
  streaming?: boolean;
  errorMessage?: string;
  /** How the question is answered: null while the server is still choosing; absent on stored messages. */
  route?: { tool: ChatTool; by: RouteBy; note: string | null } | null;
  analysis?: AnalysisView;
};

export const startedAnalysis: AnalysisView = { plan: null, run: null, live: null, error: null, streaming: true };

const blankLive: LiveInterpretation = {
  text: "",
  check: null,
  provider: null,
  locality: null,
  error: null,
  streaming: true,
  rewriting: false,
  rewrite: null,
};

/** How this answer was made; an analysis of an attached dataset is "data" too. null: still being chosen. */
export function toolOf(m: UIMessage): ChatTool | null {
  if (m.route) return m.route.tool;
  if (m.tool) return m.tool;
  if (m.tool_data) return m.tool_data.kind === "clarify" ? "data" : m.tool_data.kind;
  if (m.analysis) return "data";
  return m.route === null ? null : "chat";
}

const isAnswerCheck = (c: AnswerCheck | NumberCheck | null): c is AnswerCheck => c !== null && "invalid_markers" in c;

/** The server's check of an answer written from sources ([n] markers, numbers). */
export function checkOf(m: UIMessage): AnswerCheck | null {
  return m.tool_data && "check" in m.tool_data ? m.tool_data.check : null;
}

function withAnalysis(m: UIMessage, update: (v: AnalysisView) => AnalysisView): UIMessage {
  return m.analysis ? { ...m, analysis: update(m.analysis) } : m;
}

function withLive(m: UIMessage, update: (l: LiveInterpretation) => LiveInterpretation): UIMessage {
  return withAnalysis(m, (v) => (v.live ? { ...v, live: update(v.live) } : v));
}

/** Next state of the streaming answer. Events of the conversation (`turn`, `meta`) and unknown ones change nothing. */
export function applyEvent(m: UIMessage, e: TurnEvent): UIMessage {
  switch (e.type) {
    case "route":
      return {
        ...m,
        route: { tool: e.tool, by: e.by, note: e.note },
        tool: e.tool === "chat" ? null : e.tool,
        // Comes again when the documents that were looked into hold no answer: what they gave is not shown.
        tool_data: null,
        ...(e.tool === "data" ? { analysis: m.analysis ?? startedAnalysis } : {}),
      };
    case "tool_data": {
      // May come twice; the last one wins, but a check that already arrived is not lost.
      const before = checkOf(m);
      const data = "check" in e.data ? { ...e.data, check: e.data.check ?? before } : e.data;
      return {
        ...m,
        tool: data.kind === "clarify" ? "data" : data.kind,
        tool_data: data,
        ...(data.kind === "data" ? { analysis: m.analysis ?? startedAnalysis } : {}),
      };
    }
    case "clarify":
      return { ...m, tool_data: { kind: "clarify", question: e.question, options: e.options } };
    case "plan":
      return withAnalysis(m, (v) => ({ ...v, plan: e }));
    case "result":
      return withAnalysis(m, (v) => ({ ...v, run: e.run, live: blankLive }));
    case "start":
      return {
        ...withLive(m, (l) => ({ ...l, provider: `${e.provider} · ${e.model}`, locality: e.locality })),
        provider: e.provider,
        model: e.model,
        locality: e.locality,
      };
    case "delta":
      return m.analysis ? withLive(m, (l) => ({ ...l, text: l.text + e.text })) : { ...m, content: m.content + e.text };
    case "rewrite":
      return withLive(m, (l) => ({ ...l, text: "", rewriting: true }));
    case "done": {
      const done = { ...m, streaming: false, content: e.text ?? m.content, latency_ms: e.latency_ms ?? null };
      if (!m.analysis) {
        const check = isAnswerCheck(e.check) ? e.check : null;
        const data = m.tool_data;
        return {
          ...done,
          ...(data && "check" in data ? { tool_data: { ...data, check: check ?? data.check } } : {}),
        };
      }
      const check = isAnswerCheck(e.check) ? null : e.check;
      const rewrite =
        "rewrites" in e && e.rewrites
          ? { rewrites: e.rewrites, rewrite_kept: e.rewrite_kept ?? null, rewrite_error: e.rewrite_error ?? null }
          : null;
      return withLive(done, (l) => ({ ...l, text: e.text ?? l.text, check, streaming: false, rewriting: false, rewrite }));
    }
    case "error":
      return {
        ...withAnalysis(m, (v) =>
          v.live ? { ...v, live: { ...v.live, error: e.message, streaming: false } } : { ...v, error: e.message },
        ),
        streaming: false,
        status: m.content ? "partial" : "error",
        error_code: e.code,
        errorMessage: e.message,
      };
    case "saved":
      return { ...m, id: e.message_id ?? m.id, analysis_run_id: e.run_id };
    default:
      return m;
  }
}

/** The stream threw (stopped by the user, cut, or refused): what was received stays, marked as incomplete. */
export function applyFailure(m: UIMessage, f: { message: string; retryable: boolean }): UIMessage {
  // The answer was already complete (or had already failed) when the connection ended.
  if (!m.streaming) return m;
  const message = f.retryable ? f.message : t.stopped;
  const status = f.retryable && !m.content ? "error" : "partial";
  return {
    ...withAnalysis(m, (v) =>
      v.live
        ? v.live.streaming
          ? { ...v, live: { ...v.live, streaming: false, error: message } }
          : v
        : v.error
          ? v
          : { ...v, error: message },
    ),
    streaming: false,
    status,
    errorMessage: message,
  };
}

/** The request ended, however it ended: nothing is shown as running any more. */
export function settle(m: UIMessage): UIMessage {
  return { ...withAnalysis(m, (v) => ({ ...v, streaming: false })), streaming: false };
}

const brought = (m: UIMessage) => !!(m.content || m.analysis?.run || m.analysis?.live?.text);

/** Whether the old answer stays after it was asked for again: an unfinished new one never replaces a finished answer,
 * nor text with nothing. The server follows the same rule (`store_answer`). */
export function keepsOld(old: UIMessage, now: UIMessage): boolean {
  return now.status !== "complete" && (old.status === "complete" || (brought(old) && !brought(now)));
}

/** A message of a reopened conversation. The run card reads the stored interpretation and its check. */
export function storedMessage(m: ChatMessage): UIMessage {
  const failed = m.status !== "complete";
  const error = failed ? ((m.error_code && t.errorCodes[m.error_code]) ?? t.status[m.status as "partial" | "error"]) : null;
  // A statistics answer that failed before the computation has no run; a deleted run leaves only the text.
  const analysis = m.analysis_run || (m.tool === "data" && failed && !m.content);
  return analysis
    ? { ...m, analysis: { plan: null, run: m.analysis_run ?? null, live: null, error, streaming: false } }
    : m;
}

export type StoredAttachment =
  | { kind: "documents"; documents: { id: string; title: string }[] }
  | { kind: "dataset"; dataset: { id: string; title: string }; /** loaded by the program for an answer */ loaded: boolean };

/** What stays attached when a conversation is reopened: the last file(s) used in it (follow-up questions). */
export function lastAttachment(list: ChatMessage[]): StoredAttachment | null {
  for (let i = list.length - 1; i >= 0; i--) {
    const m = list[i];
    if (m.tool_data?.kind === "data") return { kind: "dataset", dataset: m.tool_data.dataset, loaded: true };
    if (m.role !== "user") continue;
    if (m.dataset) return { kind: "dataset", dataset: m.dataset, loaded: false };
    if (m.documents?.length) return { kind: "documents", documents: m.documents };
  }
  return null;
}
