// Deep research API (services/api/app/api/deep_research.py, app/research/deep/{graph,runs}.py).
// JSON only: the run executes in the worker and the client polls GET /api/research/deep/{id}.

import { errorFrom, type ReviewCheck, type Work } from "@/lib/api";

export type DeepStatus = "queued" | "running" | "done" | "failed";

/** Graph nodes in execution order (`NODES` in graph.py). check ⇄ revise may repeat. */
export const DEEP_NODES = ["plan", "search", "write", "synthesize", "check", "revise", "assemble"] as const;
export type DeepNode = (typeof DEEP_NODES)[number];

export interface DeepRunSummary {
  id: string;
  question: string;
  status: DeepStatus;
  created_at: string;
}

/** `progress_of` in graph.py; a freshly queued/restarted run has only `{node: null, next: "plan"}`. */
export interface DeepProgress {
  node: DeepNode | null;
  next: DeepNode | null;
  completed?: DeepNode[];
  sub_questions?: string[];
  sources?: number;
  sections?: number;
  revision_round?: number;
  failing_parts?: number;
}

export interface DeepPart {
  key: string;
  kind: "intro" | "section" | "conclusion";
  heading: string;
  text: string;
  sources: number[];
  check: ReviewCheck;
  revisions: number;
  search_text?: string;
}

export interface DeepSource {
  n: number;
  work: Work;
  /** Indexes into `result.sub_questions`. */
  sub_questions: number[];
  /** The region asked about, or the country, when the title or the abstract names it. */
  place?: string;
}

/** Official figures of the region, read by the program and not by the model (`evidence.regional_figures`). */
export interface DeepStatistics {
  publisher: string;
  license: string;
  license_url: string;
  regions: string[];
  retrieved_at: string;
  table: { header: string[]; rows: { url: string; cells: string[] }[] };
  notes: string[];
}

export interface DeepSearch {
  question: string;
  search_text: string;
  found: number;
  with_abstract: number;
  /** Works that mention the subject; null or missing when it was not checked. */
  relevant?: number | null;
  new: number;
  used: number[];
}

export interface DeepCheck {
  ok: boolean;
  failed_parts: string[];
  revision_rounds: number;
  invalid_markers: string[];
  unverified_numbers: string[];
  uncited_sources: number[];
}

export interface DeepResult {
  question: string;
  sub_questions: { question: string; search_text: string }[];
  parts: DeepPart[];
  sources: DeepSource[];
  text: string;
  check: DeepCheck;
  searches: DeepSearch[];
  warnings: string[];
  statistics?: DeepStatistics | null;
  llm: { provider: string; model: string; locality: "local" | "cloud" }[];
}

export interface DeepRun extends DeepRunSummary {
  progress: DeepProgress | null;
  result: DeepResult | null;
  error: string | null;
  updated_at: string;
}

export const isActive = (s: DeepStatus) => s === "queued" || s === "running";

async function call<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, {
    cache: "no-store",
    credentials: "same-origin",
    ...init,
    headers: init?.body ? { "content-type": "application/json" } : undefined,
  });
  if (!res.ok) throw await errorFrom(res);
  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}

const BASE = "/api/research/deep";

export const deepApi = {
  create: (question: string) =>
    call<{ id: string; status: DeepStatus }>(BASE, { method: "POST", body: JSON.stringify({ question }) }),
  list: (signal?: AbortSignal) => call<DeepRunSummary[]>(BASE, { signal }),
  get: (id: string, signal?: AbortSignal) => call<DeepRun>(`${BASE}/${encodeURIComponent(id)}`, { signal }),
  remove: (id: string) => call<void>(`${BASE}/${encodeURIComponent(id)}`, { method: "DELETE" }),
};
