"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import { uz } from "@/i18n/uz";

/** Loads a panel view the first time its tab is opened, and again on `reload()`. */
export function useAdminData<T>(active: boolean, load: () => Promise<T>) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const loaded = useRef(false);
  const loadRef = useRef(load);
  useEffect(() => {
    loadRef.current = load;
  });

  const reload = useCallback(async () => {
    setBusy(true);
    setError(null);
    try {
      setData(await loadRef.current());
    } catch (e: unknown) {
      setError(e instanceof Error && e.message ? e.message : uz.admin.panelError);
    } finally {
      setBusy(false);
    }
  }, []);

  useEffect(() => {
    if (active && !loaded.current) {
      loaded.current = true;
      void reload();
    }
  }, [active, reload]);

  return { data, error, busy, reload };
}

const DATE_TIME: Intl.DateTimeFormatOptions = {
  year: "numeric",
  month: "2-digit",
  day: "2-digit",
  hour: "2-digit",
  minute: "2-digit",
};

export function when(iso: string | null, fallback: string): string {
  return iso ? new Date(iso).toLocaleString("uz", DATE_TIME) : fallback;
}
