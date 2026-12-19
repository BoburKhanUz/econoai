// SSE client for the AI literature review: POST /api/library/review.

import { postSse } from "@/lib/analysisStream";
import type { ReviewCheck } from "@/lib/api";

export type ReviewEvent =
  | {
      type: "meta";
      local_only: boolean;
      privacy_findings: string[];
      sources: { n: number; id: string; title: string; year: number | null; has_abstract: boolean }[];
    }
  | { type: "start"; provider: string; model: string; locality: "local" | "cloud" }
  | { type: "delta"; text: string }
  | {
      type: "done";
      check: ReviewCheck;
      llm: { provider: string | null; model: string | null; locality: "local" | "cloud" | null };
      latency_ms: number;
    }
  | { type: "error"; code: string; message: string };

export const streamReview = (
  body: { work_ids: string[]; topic: string },
  onEvent: (e: ReviewEvent) => void,
  signal: AbortSignal,
) => postSse<ReviewEvent>("/api/library/review", body, onEvent, signal);
