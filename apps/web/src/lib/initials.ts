import type { User } from "@/lib/api";

/** One or two letters for the round avatar: from the name, or from the email when there is no name. */
export function initials(user: Pick<User, "full_name" | "email">): string {
  const parts = (user.full_name.trim() || user.email).split(/[\s@._-]+/).filter(Boolean);
  return ((parts[0]?.[0] ?? "?") + (parts[1]?.[0] ?? "")).toUpperCase();
}
