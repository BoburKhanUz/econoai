// Unit tests of the browser helpers in src/lib (no stack, no network, no mocks of the backend).
// Run: node --experimental-transform-types --import ./test/register.mjs --test test/lib.test.ts
import assert from "node:assert/strict";
import { test } from "node:test";

import { uz } from "@/i18n/uz";
import { ApiError, errorFrom, safeNext } from "@/lib/api";
import { readSse, STREAM_CUT } from "@/lib/chatStream";

type Body = NonNullable<Response["body"]>;
const enc = new TextEncoder();

function body(chunks: string[], fail = false): Body {
  return new ReadableStream<Uint8Array>({
    start(c) {
      for (const ch of chunks) c.enqueue(enc.encode(ch));
      if (fail) c.error(new TypeError("network"));
      else c.close();
    },
  }) as unknown as Body;
}

const settle = (p: Promise<unknown>) => p.then(() => null, (e: unknown) => e);

test("readSse: dispatches events (CRLF, comments, split chunks) and resolves after `done`", async () => {
  const seen: string[] = [];
  await readSse<{ type: string }>(
    body(["event: start\ndata: {}\n\n", "event: delta\r\ndata: {\"text\":\"a\"}\r\n\r\n: ping\n\nevent: do", "ne\ndata: {}\n\n"]),
    (e) => seen.push(e.type),
  );
  assert.deepEqual(seen, ["start", "delta", "done"]);
});

test("readSse: a stream that ends with an `error` event resolves (the caller shows the message)", async () => {
  const seen: string[] = [];
  await readSse<{ type: string }>(body(["event: error\ndata: {\"code\":\"x\",\"message\":\"m\"}\n\n"]), (e) => seen.push(e.type));
  assert.deepEqual(seen, ["error"]);
});

test("readSse: a stream that ends without `done`/`error` throws stream_cut", async () => {
  const e = await settle(readSse(body(["event: delta\ndata: {\"text\":\"a\"}\n\n"]), () => {}));
  assert.ok(e instanceof ApiError);
  assert.equal(e.code, STREAM_CUT);
  assert.equal(e.message, uz.errors.streamCut);
});

test("readSse: a broken connection throws stream_cut", async () => {
  const e = await settle(readSse(body(["event: delta\ndata: {\"text\":\"a\"}\n\n"], true), () => {}));
  assert.ok(e instanceof ApiError && e.code === STREAM_CUT);
});

test("readSse: an abort is re-thrown unchanged", async () => {
  const ctrl = new AbortController();
  const stream = new ReadableStream<Uint8Array>({
    start(c) {
      ctrl.signal.addEventListener("abort", () => c.error(new DOMException("aborted", "AbortError")));
    },
  }) as unknown as Body;
  const p = settle(readSse(stream, () => {}, ctrl.signal));
  ctrl.abort();
  const e = await p;
  assert.ok(e instanceof DOMException && e.name === "AbortError");
});

test("errorFrom: keeps the backend's Uzbek detail", async () => {
  const e = await errorFrom(Response.json({ detail: "Tizimga kiring." }, { status: 401 }));
  assert.equal(e.status, 401);
  assert.equal(e.message, "Tizimga kiring.");
});

test("errorFrom: a non-JSON body gives an Uzbek message, never a bare 'HTTP 502'", async () => {
  const e = await errorFrom(new Response("<html>Bad gateway</html>", { status: 502 }));
  assert.equal(e.message, uz.errors.http(502));
  assert.doesNotMatch(e.message, /^HTTP/);
});

test("errorFrom: 422 items — own Uzbek validator text without prefix, Pydantic English replaced", async () => {
  const own = await errorFrom(
    Response.json({ detail: [{ msg: "Value error, Savol kamida 10 belgidan iborat bo‘lsin.", loc: ["body", "question"] }] }, { status: 422 }),
  );
  assert.equal(own.message, "Savol kamida 10 belgidan iborat bo‘lsin.");
  const pyd = await errorFrom(
    Response.json({ detail: [{ msg: "String should have at least 4 characters", loc: ["body", "doi"] }] }, { status: 422 }),
  );
  assert.equal(pyd.message, uz.errors.validation("doi"));
});

test("safeNext: only same-origin paths are followed after login", () => {
  assert.equal(safeNext("/analysis?dataset=1#run-2"), "/analysis?dataset=1#run-2");
  for (const bad of [null, "", "https://evil.example", "//evil.example", "/\\evil.example", "javascript:alert(1)"]) {
    assert.equal(safeNext(bad), "/chat");
  }
});

test("proxyErrorResponse: a real undici headers timeout gives 504 'timed out', other failures 502", async () => {
  const { proxyErrorResponse } = await import("@/lib/proxyError");
  const http = await import("node:http");
  const srv = http.createServer((_req, res) => setTimeout(() => res.end("late"), 2000)).listen(0, "127.0.0.1");
  await new Promise((r) => srv.once("listening", r));
  try {
    // Test only: a short headersTimeout through the Agent class behind Node's global fetch (no undici package).
    await fetch("http://127.0.0.1:1/").catch(() => undefined); // makes Node create its global dispatcher
    const Agent = (globalThis as Record<symbol, { constructor: new (o: object) => unknown }>)[
      Symbol.for("undici.globalDispatcher.1")
    ].constructor;
    const { port } = srv.address() as { port: number };
    const err = await settle(fetch(`http://127.0.0.1:${port}/`, { dispatcher: new Agent({ headersTimeout: 200 }) } as RequestInit));
    const timeout = proxyErrorResponse(err);
    assert.equal(timeout.status, 504);
    assert.equal((await timeout.json()).detail, uz.errors.backendTimeout);

    const refused = proxyErrorResponse(await settle(fetch("http://127.0.0.1:1/")));
    assert.equal(refused.status, 502);
    assert.equal((await refused.json()).detail, uz.errors.backendDown);
  } finally {
    srv.close();
  }
});
