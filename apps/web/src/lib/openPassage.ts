// Which source of which answer is open beside the page. One at a time for the whole page, so it lives outside the
// answers: opening a source of another answer replaces the one shown.

import { useSyncExternalStore } from "react";

export interface OpenPassage {
  /** the answer: prefix of its source anchors */
  owner: string;
  n: number;
  /** what the answer said there, to find its sentence in the passage */
  claim: string | null;
  /** the clicked marker (its line of the answer up to it); null when opened from a card */
  upTo: string | null;
}

let current: OpenPassage | null = null;
const listeners = new Set<() => void>();

export function setPassage(next: OpenPassage | null): void {
  current = next;
  listeners.forEach((f) => f());
}

function subscribe(f: () => void): () => void {
  listeners.add(f);
  return () => listeners.delete(f);
}

/** The open source of this answer, or null. */
export function usePassage(owner: string): OpenPassage | null {
  const open = useSyncExternalStore(
    subscribe,
    () => current,
    () => null,
  );
  return open?.owner === owner ? open : null;
}
