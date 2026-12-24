// Pure helpers of the IMF WEO import block (ADR-021): what is searched, what is sent, what the API would refuse.
// No network here; the block `ImfImport` in components/analysis/ImfImport.tsx calls the real API.

import type { ImfImportBody } from "@/lib/api";
import { parseYear } from "@/lib/siat";

/** The API imports 1–5 indicators for 1–30 countries at once. */
export const MAX_IMF_INDICATORS = 5;
export const MAX_IMF_COUNTRIES = 30;

/** Attribution links shown under the block (the IMF terms ask for the source and a link to the dataset). */
export const IMF_DATASET_URL = "https://data.imf.org/en/datasets/IMF.RES:WEO";
export const IMF_TERMS_URL = "https://www.imf.org/en/about/copyright-and-terms";

/** A search is sent for at least 2 characters. */
export function isImfQuery(text: string): boolean {
  return text.trim().length >= 2;
}

/** "uzb, kaz;KGZ" → ["UZB", "KAZ", "KGZ"] (upper case, order kept, duplicates dropped). */
export function parseCountries(text: string): string[] {
  return [...new Set(text.split(/[\s,;]+/).filter(Boolean).map((c) => c.toUpperCase()))];
}

/** Problem with the country list the form can show before sending. */
export function countriesProblem(countries: string[]): "empty" | "invalid" | "tooMany" | null {
  if (countries.length === 0) return "empty";
  if (countries.some((c) => !/^[A-Z]{3}$/.test(c))) return "invalid";
  if (countries.length > MAX_IMF_COUNTRIES) return "tooMany";
  return null;
}

/** Problem with the optional years: "year" (not a 4-digit year) or "order" (from > to). */
export function yearsProblem(yearFrom: string, yearTo: string): "year" | "order" | null {
  const from = parseYear(yearFrom);
  const to = parseYear(yearTo);
  if (Number.isNaN(from) || Number.isNaN(to)) return "year";
  if (from !== undefined && to !== undefined && from > to) return "order";
  return null;
}

/** Request body of POST /api/datasets/imf; empty years and a false projections flag are left to the server. */
export function imfImportBody(
  codes: string[],
  countries: string[],
  yearFrom: string,
  yearTo: string,
  includeProjections: boolean,
): ImfImportBody {
  const body: ImfImportBody = { indicators: [...new Set(codes)], countries: [...new Set(countries)] };
  const from = parseYear(yearFrom);
  const to = parseYear(yearTo);
  if (from !== undefined && !Number.isNaN(from)) body.year_from = from;
  if (to !== undefined && !Number.isNaN(to)) body.year_to = to;
  if (includeProjections) body.include_projections = true;
  return body;
}
