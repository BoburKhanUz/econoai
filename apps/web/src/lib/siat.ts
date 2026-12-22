// Pure helpers of the SIAT import block (ADR-019): what is searched, what is sent, what the API would refuse.
// No network here; the block `SiatImport` in components/analysis/DataSources.tsx calls the real API.

import type { SiatFrequency, SiatImportBody } from "@/lib/api";

/** The API imports 1–5 indicators at once. */
export const MAX_SIAT_INDICATORS = 5;
/** SOATO code of the Republic of Uzbekistan (the sum of the 14 regions). */
export const REPUBLIC = "1700";

/** A search is sent for at least 2 characters, or for a number (an indicator id such as 246). */
export function isSiatQuery(text: string): boolean {
  const q = text.trim();
  return q.length >= 2 || /^\d+$/.test(q);
}

/**
 * Frequencies that cannot go into one table (the API refuses them with 422): the distinct known frequencies when
 * there is more than one, otherwise null. An unknown frequency (null in the catalogue) is not treated as a clash.
 */
export function frequencyConflict(frequencies: (SiatFrequency | null)[]): SiatFrequency[] | null {
  const known = [...new Set(frequencies.filter((f): f is SiatFrequency => f !== null))];
  return known.length > 1 ? known : null;
}

/** Year of a SIAT period ("2024", "2024-Q1", "2024-01"); null when there is none. */
export function periodYear(period: string | null | undefined): number | null {
  const m = /^(\d{4})/.exec(period ?? "");
  return m ? Number(m[1]) : null;
}

/** Region choice: the API default (all regions, no Republic row), the Republic only, or picked SOATO codes. */
export type RegionChoice = { kind: "default" } | { kind: "republic" } | { kind: "custom"; codes: string[] };

export interface SiatFilters {
  /** "" = first / last available */
  yearFrom: string;
  yearTo: string;
  regions: RegionChoice;
}

export const DEFAULT_FILTERS: SiatFilters = { yearFrom: "", yearTo: "", regions: { kind: "default" } };

/** Parses a year input; "" → undefined, anything that is not a 4-digit year → NaN (shown as invalid). */
export function parseYear(text: string): number | undefined {
  const v = text.trim();
  if (!v) return undefined;
  return /^\d{4}$/.test(v) ? Number(v) : Number.NaN;
}

/** Problem with the filters that the form can show before sending: "year" (not a year), "order" (from > to), "regions" (none picked). */
export function filtersProblem(f: SiatFilters): "year" | "order" | "regions" | null {
  const from = parseYear(f.yearFrom);
  const to = parseYear(f.yearTo);
  if (Number.isNaN(from) || Number.isNaN(to)) return "year";
  if (from !== undefined && to !== undefined && from > to) return "order";
  if (f.regions.kind === "custom" && f.regions.codes.length === 0) return "regions";
  return null;
}

/** Request body of POST /api/datasets/siat; defaults are left out so the server applies its own. */
export function siatImportBody(ids: number[], f: SiatFilters): SiatImportBody {
  const body: SiatImportBody = { indicators: [...new Set(ids)] };
  if (f.regions.kind === "republic") body.regions = [REPUBLIC];
  else if (f.regions.kind === "custom") body.regions = [...f.regions.codes];
  const from = parseYear(f.yearFrom);
  const to = parseYear(f.yearTo);
  if (from !== undefined && !Number.isNaN(from)) body.year_from = from;
  if (to !== undefined && !Number.isNaN(to)) body.year_to = to;
  return body;
}

/** Attribution links shown under the block (CC BY 4.0 requires naming the source). */
export const SIAT_PORTAL_URL = "https://siat.stat.uz";
export const CC_BY_4_URL = "https://creativecommons.org/licenses/by/4.0/";
