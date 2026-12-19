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

// SSE client for evidence-based recommendations (B10): POST /api/research/recommendations.
export type RecommendationsEvent =
  | {
      type: "meta";
      run: { id: number; tool: string; question: string | null; dataset: string };
      local_only: boolean;
      privacy_findings: string[];
      sources: { n: number; id: string; title: string; year: number | null }[];
    }
  | { type: "start"; provider: string; model: string; locality: Locality }
  | { type: "delta"; text: string }
  | {
      type: "done";
      run_id: number;
      check: ReviewCheck & { uses_result: boolean };
      llm: { provider: string | null; model: string | null; locality: Locality | null };
      latency_ms: number;
    }
  | { type: "error"; code: string; message: string };

export interface RecommendationsBody {
  run_id: number;
  work_ids: string[];
  question?: string;
}

export const streamRecommendations = (
  body: RecommendationsBody,
  onEvent: (e: RecommendationsEvent) => void,
  signal: AbortSignal,
) => postSse<RecommendationsEvent>("/api/research/recommendations", body, onEvent, signal);
