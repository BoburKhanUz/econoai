// The user's conversations, shared by the sidebar (the list) and the chat (which adds and changes them).
// The open conversation is the URL hash: /chat#<id>; /chat without a hash is a new one.
import { useSyncExternalStore } from "react";

import { api, type Conversation } from "@/lib/api";

interface State {
  list: Conversation[];
  /** the list was read at least once */
  loaded: boolean;
  failed: boolean;
  /** id of the conversation an answer is being written in ("" before it is created): no switching until it ends */
  busy: string | null;
  /** id of the conversation on the chat page; null: a new one */
  open: string | null;
}

const EMPTY: State = { list: [], loaded: false, failed: false, busy: null, open: null };
let state = EMPTY;
const listeners = new Set<() => void>();

function set(patch: Partial<State>) {
  state = { ...state, ...patch };
  for (const l of listeners) l();
}

function subscribe(onChange: () => void): () => void {
  listeners.add(onChange);
  return () => listeners.delete(onChange);
}

export function useConversations(): State {
  return useSyncExternalStore(
    subscribe,
    () => state,
    () => EMPTY,
  );
}

export async function loadConversations(): Promise<void> {
  try {
    set({ list: await api.conversations(), loaded: true, failed: false });
  } catch {
    set({ failed: true });
  }
}

/** New or changed: moves to the top, as the server orders the list. */
export function upsertConversation(c: Conversation): void {
  set({ list: [c, ...state.list.filter((x) => x.id !== c.id)] });
}

export function dropConversation(id: string): void {
  set({ list: state.list.filter((c) => c.id !== id) });
}

export function setConversationBusy(busy: string | null): void {
  set({ busy });
}

export function setOpenConversation(open: string | null): void {
  set({ open });
}

export type Period = "today" | "yesterday" | "week" | "older";

/** Calendar days in the reader's time zone, newest first; empty periods are left out. */
export function byPeriod(list: Conversation[], now = new Date()): { period: Period; items: Conversation[] }[] {
  const start = (days: number) => new Date(now.getFullYear(), now.getMonth(), now.getDate() - days).getTime();
  const of = (c: Conversation): Period => {
    const t = new Date(c.updated_at).getTime();
    return t >= start(0) ? "today" : t >= start(1) ? "yesterday" : t >= start(7) ? "week" : "older";
  };
  return (["today", "yesterday", "week", "older"] as const)
    .map((period) => ({ period, items: list.filter((c) => of(c) === period) }))
    .filter((g) => g.items.length > 0);
}

/** Case and the shape of the apostrophe do not matter: «o'zbek» finds «O‘zbek». */
const plain = (s: string) => s.toLocaleLowerCase("uz").replace(/[‘’ʻʼ`´]/g, "'");

export function matching(list: Conversation[], query: string): Conversation[] {
  const words = plain(query).split(/\s+/).filter(Boolean);
  return list.filter((c) => words.every((w) => plain(c.title).includes(w)));
}
