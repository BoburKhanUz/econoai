// Response of the /api proxy (src/app/api/[...path]/route.ts) when the upstream fetch throws.

import { uz } from "@/i18n/uz";

/**
 * Node's global fetch (undici) waits at most 300 s (default headersTimeout) for the response headers. A
 * long non-streaming request can take longer: the backend is up, so the answer is 504 "timed out", not 502
 * "unreachable". The AI endpoints the UI calls stream (SSE; methodology too since R-1), so tokens and keep-alive
 * pings arrive well within the limit. Raising the limit itself needs an undici Agent
 * (a new dependency, or Node's private global-dispatcher symbol) or a node:http based proxy — see
 * docs/audit/overnight/frontend.md.
 */
export function proxyErrorResponse(e: unknown): Response {
  const code = (e as { cause?: { code?: string } } | null)?.cause?.code;
  if (code === "UND_ERR_HEADERS_TIMEOUT") return Response.json({ detail: uz.errors.backendTimeout }, { status: 504 });
  return Response.json({ detail: uz.errors.backendDown }, { status: 502 });
}
