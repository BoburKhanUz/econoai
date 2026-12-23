// Default column choices of the manual tool form. A year column is numeric too, so "the first numeric column"
// made `Yil` the default y (and forecast value) of every SIAT or World Bank dataset: a regression of the year
// on an indicator. The time column the form guesses is skipped when picking measures.

const TIME_NAME = /yil|year|sana|date|davr|period/i;

/** The column the form preselects as time: the first non-text, non-numeric column whose name says so. */
export function guessTimeColumn(timeLike: string[]): string {
  return timeLike.find((c) => TIME_NAME.test(c)) ?? "";
}

/** Numeric columns that can be a measure (y, x, value): the guessed time column last, never first. */
export function measureColumns(numeric: string[], time: string): string[] {
  const rest = numeric.filter((c) => c !== time && !TIME_NAME.test(c));
  return [...rest, ...numeric.filter((c) => !rest.includes(c))];
}
