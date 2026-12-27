"use client";

import { useEffect, useState } from "react";

import { uz } from "@/i18n/uz";
import { api, ApiError, type Work } from "@/lib/api";
import { workKey } from "@/lib/works";

export type SaveState = "idle" | "saving" | "saved" | "failed";

/** Which found works are in the user's library, and saving one there. `enabled`: works are on the page (signed in). */
export function useSavedWorks(enabled: boolean) {
  const [states, setStates] = useState<Record<string, SaveState>>({});
  const [errors, setErrors] = useState<Record<string, string>>({});

  useEffect(() => {
    if (!enabled) return;
    let ignore = false;
    api
      .library("apa")
      .then((lib) => {
        if (ignore) return;
        const saved = lib.items.filter((i) => i.doi).map((i) => [`doi:${i.doi}`, "saved" as const]);
        setStates((s) => ({ ...Object.fromEntries(saved), ...s }));
      })
      .catch(() => undefined);
    return () => {
      ignore = true;
    };
  }, [enabled]);

  async function save(work: Work) {
    const key = workKey(work);
    setStates((s) => ({ ...s, [key]: "saving" }));
    try {
      await api.saveWork(work);
      setStates((s) => ({ ...s, [key]: "saved" }));
    } catch (e) {
      setStates((s) => ({ ...s, [key]: "failed" }));
      setErrors((m) => ({ ...m, [key]: e instanceof ApiError ? e.message : uz.chat.loadError }));
    }
  }

  /** Props of a work's card. */
  const cardProps = (work: Work) => ({
    saveState: states[workKey(work)] ?? ("idle" as const),
    saveError: errors[workKey(work)],
    onSave: () => void save(work),
  });

  return { cardProps };
}

export type SavedWorks = ReturnType<typeof useSavedWorks>;
