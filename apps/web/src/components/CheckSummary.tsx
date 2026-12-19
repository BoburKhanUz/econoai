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
    <div className="review-check" data-testid="review-check">
      {check.no_citations && (
        <p className="warning" role="alert">
          {t.checkNoCitations}
        </p>
      )}
      {check.invalid_markers.length > 0 && (
        <p className="warning" role="alert">
          {t.checkInvalid(check.invalid_markers.join(", "))}
        </p>
      )}
      {check.paragraphs_without_citation.length > 0 && (
        <p className="warning" role="alert">
          {t.checkUncited(check.paragraphs_without_citation.length)}
        </p>
      )}
      {unverified.length > 0 && (
        <p className="warning" role="alert">
          {t.checkNumbers(unverified.join(", "))}
        </p>
      )}
      {check.ok && <p className="ok small">✓ {t.checkOk}</p>}
      {check.uncited_sources.length > 0 && (
        <p className="muted small">{t.checkUnused(check.uncited_sources.map((n) => `[${n}]`).join(", "))}</p>
      )}
    </div>
  );
}
