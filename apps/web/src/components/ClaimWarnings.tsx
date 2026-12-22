import { IconAlert } from "@/components/ui/icons";
import { uz } from "@/i18n/uz";
import type { ClaimCheck } from "@/lib/api";

/** Sentences of an AI text that contradict the computed test verdicts or coefficient significance (N-2, N-5).
 * Same look as a warning CheckChip, but a <div>: the list cannot sit inside the chip's <p>. */
export function ClaimWarnings({ claims }: { claims?: ClaimCheck | null }) {
  const found = claims?.contradictions ?? [];
  if (!found.length) return null;
  return (
    <div className="check-chip check-warn" role="alert" data-testid="claims-warning">
      <span className="check-icon">
        <IconAlert size={14} />
      </span>
      <div>
        {uz.ai.claimsWarning(found.length)}
        <ul className="claims-list">
          {found.map((c, i) => (
            <li key={i}>
              {uz.ai.claimLine(c.subject, c.claim, c.computed)} <q>{c.sentence}</q>
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
}
