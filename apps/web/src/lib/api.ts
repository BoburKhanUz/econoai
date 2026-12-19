// Browser-side client. All calls go to same-origin /api/*, proxied to the backend
// by src/app/api/[...path]/route.ts (no CORS, backend URL set at runtime).
// The session lives in an httpOnly cookie: JavaScript never sees the token.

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

export type ProviderState =
  | "ok"
  | "unreachable"
  | "unauthorized"
  | "model_missing"
  | "error"
  | "not_configured"
  | "disabled";

export interface LlmStatus {
  routing: "local_first" | "local_only" | "cloud_first";
  cloud_enabled: boolean;
  providers: {
    name: string;
    locality: "local" | "cloud";
    model: string | null;
    status: ProviderState;
    detail: string | null;
  }[];
}

export interface User {
  id: number;
  email: string;
  full_name: string;
  role: "user" | "admin";
}

export interface Conversation {
  id: string;
  title: string;
  local_only: boolean;
  local_only_reason: "user" | "sensitive_data" | null;
  created_at: string;
  updated_at: string;
}

export interface ChatMessage {
  id: number;
  role: "user" | "assistant";
  content: string;
  status: "complete" | "partial" | "error";
  provider: string | null;
  model: string | null;
  locality: "local" | "cloud" | null;
  route_reason: string | null;
  error_code: string | null;
  privacy_flags: string[];
  latency_ms: number | null;
  created_at: string;
}

/** Error carrying the backend's Uzbek `detail` message and HTTP status. */
export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
    public code?: string,
  ) {
    super(message);
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, {
    cache: "no-store",
    credentials: "same-origin",
    ...init,
    headers: init?.body ? { "content-type": "application/json", ...init.headers } : init?.headers,
  });
  if (!res.ok) {
    let detail = `HTTP ${res.status}`;
    let code: string | undefined;
    try {
      const body = await res.json();
      if (typeof body.detail === "string") detail = body.detail;
      code = body.code;
    } catch {
      // non-JSON error body
    }
    throw new ApiError(res.status, detail, code);
  }
  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}

const json = (method: string, body?: unknown): RequestInit => ({
  method,
  body: body === undefined ? undefined : JSON.stringify(body),
});

export const api = {
  health: () => request<{ status: string }>("/api/health"),
  status: () => request<SystemStatus>("/api/system/status"),
  llmStatus: () => request<LlmStatus>("/api/system/llm"),
  workerCheck: () => request<{ job_id: number }>("/api/system/worker-check", { method: "POST" }),
  job: (id: number) => request<JobInfo>(`/api/jobs/${id}`),

  authConfig: () => request<{ registration_open: boolean }>("/api/auth/config"),
  me: () => request<User>("/api/auth/me"),
  login: (email: string, password: string) => request<User>("/api/auth/login", json("POST", { email, password })),
  register: (body: { email: string; password: string; full_name: string; invite_code: string }) =>
    request<User>("/api/auth/register", json("POST", body)),
  logout: () => request<void>("/api/auth/logout", { method: "POST" }),

  conversations: () => request<Conversation[]>("/api/chat/conversations"),
  createConversation: (local_only: boolean) =>
    request<Conversation>("/api/chat/conversations", json("POST", { local_only })),
  conversation: (id: string) =>
    request<Conversation & { messages: ChatMessage[] }>(`/api/chat/conversations/${id}`),
  updateConversation: (id: string, patch: { title?: string; local_only?: boolean }) =>
    request<Conversation>(`/api/chat/conversations/${id}`, json("PATCH", patch)),
  deleteConversation: (id: string) => request<void>(`/api/chat/conversations/${id}`, { method: "DELETE" }),
};
