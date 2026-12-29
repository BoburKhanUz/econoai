import { CheckChip } from "@/components/ui/ai";
import { uz } from "@/i18n/uz";
import type { AskCheck } from "@/lib/askStream";

interface WarningTexts {
  uncited: string;
  checkInvalid: (items: string) => string;
  checkNumbers: (nums: string) => string;
  /** left out: a passed check says nothing here (the chat has it in the line of steps) */
  checkOk?: string;
}

/** Result of the server's check of a finished answer with [n] markers: missing or invented citations, numbers that are
 * in none of the sources — or that everything matched. `texts`: what the sources are called on this page. */
export function AnswerWarnings({
  uncited,
  check,
  texts = uz.documents,
}: {
  uncited: boolean;
  check: AskCheck | null;
  texts?: WarningTexts;
}) {
  const passed = check && !uncited && !check.invalidMarkers.length && !check.unverified.length;
  if ((!uncited && !check) || (passed && !texts.checkOk)) return null;
  return (
    <div className="review-check" data-testid="answer-check" aria-label={uz.ai.checks} role="group">
      {uncited && (
        <CheckChip kind="warn" role="status">
          {texts.uncited}
        </CheckChip>
      )}
      {check && check.invalidMarkers.length > 0 && (
        <CheckChip kind="warn" role="alert" testId="answer-invalid-markers">
          {texts.checkInvalid(check.invalidMarkers.join(", "))}
        </CheckChip>
      )}
      {check && check.unverified.length > 0 && (
        <CheckChip kind="unverified" role="alert" testId="answer-unverified">
          {texts.checkNumbers(check.unverified.join(", "))}
        </CheckChip>
      )}
      {passed && (
        <CheckChip kind="ok" testId="answer-check-ok">
          {texts.checkOk}
        </CheckChip>
      )}
    </div>
  );
}
