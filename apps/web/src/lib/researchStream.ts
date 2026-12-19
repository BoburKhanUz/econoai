// SSE client for the topic assistant (A1): POST /api/research/topics.

import { postSse } from "@/lib/analysisStream";
import type { Locality, ReviewCheck, TopicTrend, Work } from "@/lib/api";

export type TopicStage = "query" | "trend" | "works" | "write";

export type TopicsEvent =
  | { type: "stage"; stage: TopicStage }
  | {
      type: "query";
      search_text: string;
      scopus_query: string;
      year_from: number;
      llm: { provider: string; model: string; locality: Locality } | null;
    }
  | { type: "meta"; trend: TopicTrend; sources: { n: number; work: Work }[] }
  | { type: "start"; provider: string; model: string; locality: Locality }
  | { type: "delta"; text: string }
  | {
      type: "done";
      check: ReviewCheck;
      llm: { provider: string | null; model: string | null; locality: Locality | null };
      latency_ms: number;
    }
  | { type: "error"; code: string; message: string };

export interface TopicsBody {
  area: string;
  year_from?: number;
  search_text?: string;
}

export const streamTopics = (body: TopicsBody, onEvent: (e: TopicsEvent) => void, signal: AbortSignal) =>
  postSse<TopicsEvent>("/api/research/topics", body, onEvent, signal);
