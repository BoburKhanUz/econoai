// Browser-side client. All calls go to same-origin /api/*, proxied to the backend
// by src/app/api/[...path]/route.ts (no CORS, backend URL set at runtime).

export type ComponentState = "ok" | "error" | "not_running";

export interface SystemStatus {
  version: string;
  env: string;
  database: { status: ComponentState; detail?: string };
  pgvector?: { status: ComponentState; version?: string; detail?: string };
  worker?: { status: ComponentState; last_seen_seconds_ago?: number; detail?: string };
}

export interface JobInfo {
  id: number;
  type: string;
  status: "queued" | "running" | "succeeded" | "failed";
  attempts: number;
  result: Record<string, unknown> | null;
  error: string | null;
}

async function getJson<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, { cache: "no-store", ...init });
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return (await res.json()) as T;
}

export const api = {
  health: () => getJson<{ status: string }>("/api/health"),
  status: () => getJson<SystemStatus>("/api/system/status"),
  workerCheck: () => getJson<{ job_id: number }>("/api/system/worker-check", { method: "POST" }),
  job: (id: number) => getJson<JobInfo>(`/api/jobs/${id}`),
};
