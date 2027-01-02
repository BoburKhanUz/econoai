// SSE client for POST /api/chat/conversations/{id}/turn: a question without an attached dataset. The server picks how
// to answer (chat, academic search, attached documents, official statistics) or follows the forced `tool`.

import type { AnswerCheck, ChatTool, Conversation, ToolData } from "@/lib/api";
import { postSse, type ChatAnalysisEvent } from "@/lib/analysisStream";

/** Who chose the way of answering. */
export type RouteBy = "attachment" | "user" | "ai" | "rule" | "fallback" | "books" | "articles";

/** `turn` → `route` → (`tool_data`) → the answer (`start`, `delta`…, `done`, or the analysis events) → `saved`. */
export type TurnEvent =
  | Exclude<ChatAnalysisEvent, { type: "turn" } | { type: "start" }>
  | { type: "turn"; user_message_id: number; conversation: Conversation; privacy_findings?: string[] }
  | { type: "route"; tool: ChatTool; by: RouteBy; note: string | null }
  | { type: "tool_data"; data: ToolData }
  | {
      type: "start";
      provider: string;
      model: string;
      locality: "local" | "cloud";
      skipped?: { provider: string; kind: string }[];
    }
  | {
      type: "done";
      text: string;
      check: AnswerCheck | null;
      latency_ms: number;
      input_tokens: number | null;
      output_tokens: number | null;
    };

export interface TurnBody {
  content: string;
  document_ids?: string[];
  /** The user forces a way of answering; absent = automatic. */
  tool?: ChatTool;
  /** The conversation's last question again: the new answer takes the place of the old one once it is complete. */
  replace?: boolean;
}

export const streamChatTurn = (
  conversationId: string,
  body: TurnBody,
  onEvent: (e: TurnEvent) => void,
  signal: AbortSignal,
) => postSse<TurnEvent>(`/api/chat/conversations/${conversationId}/turn`, body, onEvent, signal);
