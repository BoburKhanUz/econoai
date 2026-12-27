// Display of computed numbers. Only the look changes: the stored results and the backend checks keep the exact values.

/** Non-breaking space between thousands: "192 968 702 558". */
const SEPARATOR = "\u00a0";
const group = (digits: string) => digits.replace(/\B(?=(\d{3})+$)/g, SEPARATOR);

/** A computed number: at most 4 decimals; millions and more as whole grouped digits; tiny values as 1.673e-16. */
export function formatNumber(v: number): string {
  const a = Math.abs(v);
  if (!Number.isFinite(v)) return String(v);
  if (a >= 1e15 || (a !== 0 && a < 1e-4)) return v.toExponential(3);
  if (a >= 1e6) return (v < 0 ? "-" : "") + group(String(Math.round(a)));
  return String(Number.isInteger(v) ? v : Number(v.toFixed(4)));
}

/** Groups the digits of long whole numbers (7+ digits) in AI text; DOIs, URLs, codes and decimals are left alone. */
export function groupDigits(text: string): string {
  return text.replace(/(?<![\w.,/])\d{7,15}(?![\w/]|[.,]\d)/g, group);
}
