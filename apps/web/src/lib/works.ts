// Pure helpers for found works (search page, chat answers, research tabs).
import type { SearchToolData, Work } from "@/lib/api";

/** Identity of a work for its «saved» state. */
export const workKey = (w: Work) => (w.doi ? `doi:${w.doi}` : `${w.provenance.source}:${w.source_id}`);

/** Databases worth a remark: the ones that failed, or answered from an expired copy. A database that is not set up
 * is not a failure. */
export function sourceProblems(sources: SearchToolData["sources"]): SearchToolData["sources"] {
  return sources.filter((s) => s.stale || (s.status !== "ok" && s.status !== "not_configured"));
}
