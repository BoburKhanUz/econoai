// Ctrl+Enter (⌘+Enter on macOS) submits a multi-line form; plain Enter keeps inserting a newline.
import type { KeyboardEvent } from "react";

type KeyLike = { key: string; ctrlKey: boolean; metaKey: boolean; isComposing?: boolean };

/** True for Ctrl+Enter / ⌘+Enter outside an IME composition. */
export function isSubmitShortcut(e: KeyLike): boolean {
  return e.key === "Enter" && (e.ctrlKey || e.metaKey) && !e.isComposing;
}

/**
 * onKeyDown handler for a textarea inside a <form>: Ctrl/⌘+Enter submits the form through `requestSubmit()`,
 * so the form's own onSubmit (and its checks: busy, minimum length, `required`) decide as for a click.
 */
export function submitOnModEnter(e: KeyboardEvent<HTMLTextAreaElement>): void {
  if (!isSubmitShortcut({ key: e.key, ctrlKey: e.ctrlKey, metaKey: e.metaKey, isComposing: e.nativeEvent.isComposing })) return;
  const form = e.currentTarget.form;
  if (!form) return;
  e.preventDefault();
  form.requestSubmit();
}
