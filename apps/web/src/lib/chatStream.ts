// SSE reader shared by the AI streams (see analysisStream.ts, turnStream.ts, askStream.ts).
// EventSource only supports GET, so the streams are read with fetch + ReadableStream.

import { uz } from "@/i18n/uz";
import { ApiError } from "@/lib/api";

/** Parse complete SSE blocks from `buffer`; returns events and the unparsed remainder. */
export function parseSse<E = { type: string }>(buffer: string): { events: E[]; rest: string } {
  const events: E[] = [];
  const blocks = buffer.split("\n\n");
  const rest = blocks.pop() ?? "";
  for (const block of blocks) {
    let name = "message";
    const data: string[] = [];
    for (const line of block.split("\n")) {
      if (line.startsWith(":")) continue;
      if (line.startsWith("event:")) name = line.slice(6).trim();
      else if (line.startsWith("data:")) data.push(line.slice(5).replace(/^ /, ""));
    }
    if (data.length) events.push({ type: name, ...JSON.parse(data.join("\n")) } as E);
  }
  return { events, rest };
}

/** Error code of a stream that ended without its final `done` / `error` event. */
export const STREAM_CUT = "stream_cut";

/**
 * Reads an SSE response to the end and dispatches its events. Every EconoAI stream finishes with a `done` or an
 * `error` event; if the connection ends (or breaks) before that, the text received so far is incomplete, so an
 * ApiError with code STREAM_CUT is thrown instead of returning as if the answer were complete.
 * An abort through `signal` is re-thrown unchanged (callers show "stopped").
 */
export async function readSse<E extends { type: string }>(
  body: NonNullable<Response["body"]>,
  onEvent: (e: E) => void,
  signal?: AbortSignal,
): Promise<void> {
  const reader = body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "";
  let finished = false;
  try {
    for (;;) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += value.replace(/\r\n/g, "\n");
      const parsed = parseSse<E>(buffer);
      buffer = parsed.rest;
      for (const e of parsed.events) {
        if (e.type === "done" || e.type === "error") finished = true;
        onEvent(e);
      }
    }
  } catch (e) {
    if (signal?.aborted) throw e;
    throw new ApiError(0, uz.errors.streamCut, STREAM_CUT);
  }
  if (!finished) throw new ApiError(0, uz.errors.streamCut, STREAM_CUT);
}
