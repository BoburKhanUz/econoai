// Runtime reverse proxy: /api/* -> ${API_INTERNAL_URL}/api/*
// Read per request (not at build time) so the same image works locally and on a server (ADR-007).
// Response bodies are streamed through unchanged (SSE chat).
// The browser's connection is tied to the upstream request (`signal: req.signal`): when the user leaves or presses
// "Stop" before the answer has started, the backend connection closes too, so a non-streaming AI request stops the
// model instead of generating for nobody (N-6; backend side: app/core/disconnect.py). Streams were already closed
// through the response body; this covers the wait for the response headers.

import { proxyErrorResponse } from "@/lib/proxyError";

const HOP_BY_HOP = new Set([
  "connection",
  "keep-alive",
  "transfer-encoding",
  "upgrade",
  "proxy-connection",
  "te",
  "trailer",
  "host",
  "content-length",
]);

function backendUrl(path: string[], search: string): string {
  const base = (process.env.API_INTERNAL_URL ?? "http://localhost:8000").replace(/\/$/, "");
  return `${base}/api/${path.map(encodeURIComponent).join("/")}${search}`;
}

async function proxy(req: Request, ctx: { params: Promise<{ path: string[] }> }): Promise<Response> {
  const { path } = await ctx.params;
  const url = new URL(req.url);
  const headers = new Headers();
  req.headers.forEach((value, key) => {
    if (!HOP_BY_HOP.has(key.toLowerCase())) headers.set(key, value);
  });
  // The backend compares Origin with the host the browser is on (CSRF check, app/core/csrf.py).
  headers.set("x-forwarded-host", req.headers.get("host") ?? url.host);
  const hasBody = !["GET", "HEAD"].includes(req.method);
  try {
    const upstream = await fetch(backendUrl(path, url.search), {
      method: req.method,
      headers,
      body: hasBody ? req.body : undefined,
      // Required by Node fetch when streaming a request body.
      ...(hasBody ? { duplex: "half" } : {}),
      redirect: "manual",
      cache: "no-store",
      signal: req.signal,
    } as RequestInit);
    const outHeaders = new Headers();
    upstream.headers.forEach((value, key) => {
      if (HOP_BY_HOP.has(key.toLowerCase())) return;
      // append, not set: several Set-Cookie headers must all reach the browser
      outHeaders.append(key, value);
    });
    return new Response(upstream.body, { status: upstream.status, headers: outHeaders });
  } catch (e) {
    // The client is gone: nobody reads this response; 499 (client closed request) keeps it out of 5xx statistics.
    if (req.signal.aborted) return new Response(null, { status: 499 });
    return proxyErrorResponse(e);
  }
}

export const GET = proxy;
export const POST = proxy;
export const PUT = proxy;
export const PATCH = proxy;
export const DELETE = proxy;
