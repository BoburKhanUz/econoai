import { ClaimWarnings } from "@/components/ClaimWarnings";
import { CheckChip } from "@/components/ui/ai";
import { uz } from "@/i18n/uz";
import type { ReviewCheck } from "@/lib/api";

interface CheckTexts {
  checkNoCitations: string;
  checkInvalid: (items: string) => string;
  checkUncited: (n: number) => string;
  checkNumbers: (nums: string) => string;
  checkOk: string;
  checkUnused: (items: string) => string;
}

/** Result of the citation/number check of an AI text with [n] markers (literature review, topic proposals). */
export function CheckSummary({ check, texts }: { check: ReviewCheck; texts?: Partial<CheckTexts> }) {
  const t: CheckTexts = { ...uz.reports, ...texts };
  const unverified = check.numbers.unverified;
  return (
    <div className="review-check" data-testid="review-check" aria-label={uz.ai.checks} role="group">
      {check.no_citations && (
        <CheckChip kind="warn" role="alert">
          {t.checkNoCitations}
        </CheckChip>
      )}
      {check.invalid_markers.length > 0 && (
        <CheckChip kind="warn" role="alert">
          {t.checkInvalid(check.invalid_markers.join(", "))}
        </CheckChip>
      )}
      {check.paragraphs_without_citation.length > 0 && (
        <CheckChip kind="warn" role="alert">
          {t.checkUncited(check.paragraphs_without_citation.length)}
        </CheckChip>
      )}
      {unverified.length > 0 && (
        <CheckChip kind="unverified" role="alert">
          {t.checkNumbers(unverified.join(", "))}
        </CheckChip>
      )}
      <ClaimWarnings claims={check.claims} />
      {check.ok && <CheckChip kind="ok">{t.checkOk}</CheckChip>}
      {check.uncited_sources.length > 0 && (
        <CheckChip kind="info">{t.checkUnused(check.uncited_sources.map((n) => `[${n}]`).join(", "))}</CheckChip>
      )}
    </div>
  );
}
