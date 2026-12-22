// The dataset last opened on /analysis, remembered per browser so the page reopens it (UX-1).
const KEY = "econoai.analysis.lastDataset";

export function getLastDataset(): string | null {
  try {
    return localStorage.getItem(KEY);
  } catch {
    return null;
  }
}

export function setLastDataset(id: string): void {
  try {
    localStorage.setItem(KEY, id);
  } catch {
    // storage disabled (private mode): nothing is remembered
  }
}

export function clearLastDataset(id?: string): void {
  try {
    if (id === undefined || localStorage.getItem(KEY) === id) localStorage.removeItem(KEY);
  } catch {
    // storage disabled
  }
}

/**
 * Dataset to open on page load (without a `?dataset=` link): the remembered one if it still exists,
 * else the only dataset the user has, else none.
 */
export function pickInitialDataset(ids: string[], remembered: string | null): string | null {
  if (remembered && ids.includes(remembered)) return remembered;
  return ids.length === 1 ? ids[0] : null;
}
