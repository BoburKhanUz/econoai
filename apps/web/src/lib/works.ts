// Pure helpers for found works (search page, chat answers, research tabs).
import type { SearchToolData, Work } from "@/lib/api";

/** Identity of a work for its «saved» state. */
export const workKey = (w: Work) => (w.doi ? `doi:${w.doi}` : `${w.provenance.source}:${w.source_id}`);

/** Works of a chat answer shown before «Yana ko'rsatish». */
export const WORKS_SHOWN = 5;

/** [n] points to a work hidden behind «Yana ko'rsatish». */
export function isFolded(works: { n: number }[], n: number): boolean {
  return works.findIndex((w) => w.n === n) >= WORKS_SHOWN;
}

/** Databases worth a remark: the ones that failed, or answered from an expired copy. A database that is not set up
 * is not a failure. */
export function sourceProblems(sources: SearchToolData["sources"]): SearchToolData["sources"] {
  return sources.filter((s) => s.stale || (s.status !== "ok" && s.status !== "not_configured"));
}
