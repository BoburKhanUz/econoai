import { uz } from "@/i18n/uz";
import type { StreamFailure } from "@/lib/streamFailure";

/**
 * Error box of a failed AI stream (FE-4): the message, a note when the text shown is incomplete, and
 * «Qayta urinish» (resends the same request) unless the user stopped the answer. The message comes first, so
 * existing checks on the text start still match.
 */
export function RetryError({
  failure,
  onRetry,
  disabled = false,
  testId,
}: {
  failure: StreamFailure;
  /** Omitted when a retry is not possible here; the button is shown only for retryable failures. */
  onRetry?: () => void;
  disabled?: boolean;
  testId?: string;
}) {
  return (
    <p className="error" role="alert" data-testid={testId}>
      <span>
        {failure.message}
        {failure.partial && (
          <>
            {" "}
            <strong data-testid="partial-note">{uz.stream.partialNote}</strong>
          </>
        )}
      </span>
      {failure.retryable && onRetry && (
        <button type="button" className="secondary small-button" onClick={onRetry} disabled={disabled} data-testid="retry">
          {uz.stream.retry}
        </button>
      )}
    </p>
  );
}
