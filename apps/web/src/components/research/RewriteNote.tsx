import { CheckChip } from "@/components/ui/ai";
import { uz } from "@/i18n/uz";
import type { RewriteInfo } from "@/lib/researchStream";

/** N-3: says that the shown text was rewritten once after failing the program's check (or why it was not). */
export function RewriteNote({ info }: { info: Pick<RewriteInfo, "rewrites" | "rewrite_kept" | "rewrite_error"> | null }) {
  if (info === null || !info.rewrites) return null;
  const text = info.rewrite_error
    ? uz.research.rewriteFailed(info.rewrite_error)
    : info.rewrite_kept
      ? uz.research.rewritten
      : uz.research.rewriteDropped;
  return (
    <CheckChip kind="info" testId="rewrite-note">
      {text}
    </CheckChip>
  );
}
