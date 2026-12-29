// The URL hash as a tiny external store, shared by the sidebar (aria-current) and the research tabs.
// history.replaceState does not fire "hashchange", so setHash dispatches it for the other subscribers.

export function subscribeHash(onChange: () => void): () => void {
  window.addEventListener("hashchange", onChange);
  return () => window.removeEventListener("hashchange", onChange);
}

export const getHash = (): string => window.location.hash;

export const getServerHash = (): string => "";

/** "" removes the hash. */
export function setHash(hash: string): void {
  const next = hash === "" || hash.startsWith("#") ? hash : `#${hash}`;
  if (window.location.hash === next) return;
  window.history.replaceState(null, "", next || window.location.pathname + window.location.search);
  window.dispatchEvent(new HashChangeEvent("hashchange"));
}
