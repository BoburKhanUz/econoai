// Pure helpers of the search page's options (years, databases).

/** Limits of the /api/search request. */
export const MAX_SEARCH = 500;
const FIRST_YEAR = 1900;
const LAST_YEAR = 2100;

/** Why the years cannot be searched with, if so. */
export function yearProblem(from: string, to: string): "range" | "order" | null {
  const given = [from, to].filter(Boolean).map(Number);
  if (given.some((y) => !Number.isInteger(y) || y < FIRST_YEAR || y > LAST_YEAR)) return "range";
  return from && to && Number(from) > Number(to) ? "order" : null;
}

/** The chosen years as one short text: «2015–2022», «2015 dan», «2022 gacha». */
export function yearText(from: string, to: string, words: { from: (y: string) => string; to: (y: string) => string }): string | null {
  if (from && to) return from === to ? from : `${from}–${to}`;
  return from ? words.from(from) : to ? words.to(to) : null;
}
