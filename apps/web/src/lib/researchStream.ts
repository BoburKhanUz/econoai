// SSE client for the topic assistant (A1): POST /api/research/topics.

import { postSse } from "@/lib/analysisStream";
import type { Locality, MethodologyResult, ReviewCheck, TopicTrend, Work } from "@/lib/api";

export type TopicStage = "query" | "trend" | "works" | "write";

/** N-3: a text that fails the program's check is rewritten once; `done.text` is the text that was checked. */
export interface RewriteInfo {
  text: string;
  first_check: ReviewCheck | null;
  rewrites: number;
  rewrite_kept: boolean | null;
  rewrite_error: string | null;
}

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
  | { type: "rewrite"; problems: string[] }
  | ({
      type: "done";
      check: ReviewCheck;
      llm: { provider: string | null; model: string | null; locality: Locality | null };
      latency_ms: number;
    } & RewriteInfo)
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
  | { type: "rewrite"; problems: string[] }
  | ({
      type: "done";
      run_id: number;
      check: ReviewCheck & { uses_result: boolean };
      llm: { provider: string | null; model: string | null; locality: Locality | null };
      latency_ms: number;
    } & RewriteInfo)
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

// SSE client for methodology and hypotheses (A5/A6): POST /api/research/methodology/stream (R-1).
// The model's JSON arrives as `delta` events: the UI shows progress, the result comes with `done`.
export type MethodologyStage = "plan" | "repair";

export type MethodologyEvent =
  | { type: "meta"; dataset: { id: string; title: string } | null; local_only: boolean; privacy_findings: string[] }
  | { type: "stage"; stage: MethodologyStage; attempt: number }
  | { type: "start"; provider: string; model: string; locality: Locality }
  | { type: "delta"; text: string }
  | ({ type: "done"; latency_ms: number } & MethodologyResult)
  | { type: "error"; code: string; message: string };

export const streamMethodology = (
  body: { question: string; dataset_id?: string },
  onEvent: (e: MethodologyEvent) => void,
  signal: AbortSignal,
) => postSse<MethodologyEvent>("/api/research/methodology/stream", body, onEvent, signal);
