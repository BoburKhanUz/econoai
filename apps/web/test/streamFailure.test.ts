// Unit tests of the AI stream failure rules (FE-4, src/lib/streamFailure.ts): no stack, no network, no mocks.
// Run: node --experimental-transform-types --import ./test/register.mjs --test test/streamFailure.test.ts
import assert from "node:assert/strict";
import { test } from "node:test";

import { uz } from "@/i18n/uz";
import { ApiError } from "@/lib/api";
import { readSse } from "@/lib/chatStream";
import { failureFromError, failureFromEvent, failureText } from "@/lib/streamFailure";

type Body = NonNullable<Response["body"]>;
const enc = new TextEncoder();
const body = (chunks: string[]): Body =>
  new ReadableStream<Uint8Array>({
    start(c) {
      for (const ch of chunks) c.enqueue(enc.encode(ch));
      c.close();
    },
  }) as unknown as Body;
const settle = (p: Promise<unknown>) => p.then(() => null, (e: unknown) => e);
const opts = { stopped: "To‘xtatildi.", fallback: "Ma’lumotni yuklab bo‘lmadi." };

test("failureFromError: a cut stream can be retried and keeps the text shown as incomplete", async () => {
  const cut = await settle(readSse(body(["event: delta\ndata: {\"text\":\"a\"}\n\n"]), () => {}));
  assert.deepEqual(failureFromError(cut, { ...opts, aborted: false, partial: true }), {
    message: uz.errors.streamCut,
    retryable: true,
    partial: true,
  });
});

test("failureFromError: «To‘xtatish» (abort) shows «stopped» and offers no retry", () => {
  const f = failureFromError(new DOMException("aborted", "AbortError"), { ...opts, aborted: true, partial: true });
  assert.deepEqual(f, { message: opts.stopped, retryable: false, partial: true });
});

test("failureFromError: an HTTP error keeps the backend message; an unknown error uses the page fallback", () => {
  const http = failureFromError(new ApiError(503, "Til modeli sozlanmagan."), { ...opts, aborted: false, partial: false });
  assert.deepEqual(http, { message: "Til modeli sozlanmagan.", retryable: true, partial: false });
  const net = failureFromError(new TypeError("Failed to fetch"), { ...opts, aborted: false, partial: false });
  assert.deepEqual(net, { message: opts.fallback, retryable: true, partial: false });
});

test("failureFromEvent: a server `error` event can be retried; partial follows the text already shown", () => {
  assert.deepEqual(failureFromEvent("Til modeli javob bera olmadi.", false), {
    message: "Til modeli javob bera olmadi.",
    retryable: true,
    partial: false,
  });
  assert.equal(failureFromEvent("", true).message, uz.errors.streamCut);
  assert.equal(failureFromEvent("x", true).partial, true);
});

test("failureText: the partial note is appended only when text was already shown", () => {
  assert.equal(failureText({ message: "m", retryable: true, partial: false }), "m");
  assert.equal(failureText({ message: "m", retryable: false, partial: true }), `m ${uz.stream.partialNote}`);
});
