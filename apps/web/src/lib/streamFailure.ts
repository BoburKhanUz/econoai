// What an AI stream consumer shows after a failed stream (FE-4): the message, whether «Qayta urinish» is offered and
// whether the text already shown is incomplete. Pure functions, so the rules are the same on every page.

import { uz } from "@/i18n/uz";
import { ApiError } from "@/lib/api";

export interface StreamFailure {
  /** Uzbek message (from the backend, the SSE reader or the page's fallback). */
  message: string;
  /** false after «To‘xtatish»: the user stopped the answer, so no retry button is offered. */
  retryable: boolean;
  /** Part of the AI text was already shown: it is marked as incomplete. */
  partial: boolean;
}

/**
 * Failure of a stream that threw: an abort through the page's own AbortController (`aborted`) is "stopped";
 * stream_cut, an HTTP error before the stream or a network failure can be retried with the same request.
 */
export function failureFromError(
  e: unknown,
  opts: { aborted: boolean; partial: boolean; stopped: string; fallback: string },
): StreamFailure {
  if (opts.aborted) return { message: opts.stopped, retryable: false, partial: opts.partial };
  return { message: e instanceof ApiError ? e.message : opts.fallback, retryable: true, partial: opts.partial };
}

/** One-line text of a failure, for places that show a plain message (the partial note appended). */
export function failureText(f: StreamFailure): string {
  return f.partial ? `${f.message} ${uz.stream.partialNote}` : f.message;
}

/** Failure reported by the server in the stream's own `error` event (the stream itself ended normally). */
export function failureFromEvent(message: string, partial: boolean): StreamFailure {
  return { message: message || uz.errors.streamCut, retryable: true, partial };
}
