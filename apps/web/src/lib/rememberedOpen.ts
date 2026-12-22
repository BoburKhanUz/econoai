// Open/closed state of a collapsible block, remembered per browser only when the user closes it (UX-1).
// The server render and the first client render use `defaultOpen`, so hydration always matches.
import { useCallback, useSyncExternalStore } from "react";

const EVENT = "econoai:remembered-open";

function subscribe(onChange: () => void): () => void {
  window.addEventListener("storage", onChange);
  window.addEventListener(EVENT, onChange);
  return () => {
    window.removeEventListener("storage", onChange);
    window.removeEventListener(EVENT, onChange);
  };
}

function read(key: string): string | null {
  try {
    return localStorage.getItem(key);
  } catch {
    return null; // storage disabled (private mode): the default is used
  }
}

/** [open, setOpen]: "0" in storage means the user closed the block, "1" that they opened it again. */
export function useRememberedOpen(key: string, defaultOpen: boolean): [boolean, (open: boolean) => void] {
  const stored = useSyncExternalStore(
    subscribe,
    () => read(key),
    () => null,
  );
  const open = stored === null ? defaultOpen : stored === "1";
  const setOpen = useCallback(
    (next: boolean) => {
      if (next === (read(key) === null ? defaultOpen : read(key) === "1")) return;
      try {
        localStorage.setItem(key, next ? "1" : "0");
      } catch {
        // storage disabled: the block follows the default on the next visit
      }
      window.dispatchEvent(new Event(EVENT));
    },
    [key, defaultOpen],
  );
  return [open, setOpen];
}
