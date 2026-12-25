// Client-side checks of the password forms (/account, /admin). The server checks the same rules again
// (services/api/app/auth/service.py: check_password_policy, change_password).
import { uz } from "@/i18n/uz";

/** Same as MIN_PASSWORD / MAX_PASSWORD in services/api/app/auth/service.py. */
export const MIN_PASSWORD = 8;
export const MAX_PASSWORD = 256;

/** Uzbek message for a new password the server would refuse, or null. */
export function newPasswordProblem(current: string, next: string, repeat: string): string | null {
  if (next.length < MIN_PASSWORD) return uz.account.tooShort;
  if (next !== repeat) return uz.account.mismatch;
  if (next === current) return uz.account.same;
  return null;
}

/** Optional password typed by an admin: empty means "let the server generate a temporary one". */
export function optionalPasswordProblem(password: string): string | null {
  return password !== "" && password.length < MIN_PASSWORD ? uz.account.tooShort : null;
}
