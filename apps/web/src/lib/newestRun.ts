// The most recent analysis run (by creation time, then id), e.g. to preselect it in a picker (UX-1).
export function newestRun<R extends { id: number; created_at: string }>(runs: R[]): R | null {
  let best: R | null = null;
  for (const r of runs) {
    if (!best || r.created_at > best.created_at || (r.created_at === best.created_at && r.id > best.id)) best = r;
  }
  return best;
}
