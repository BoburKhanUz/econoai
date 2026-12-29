"use client";

import type { ReactNode, RefObject } from "react";

import { IconArrowUp, IconStop } from "@/components/ui/icons";
import { uz } from "@/i18n/uz";

/**
 * The one text field of the interface: a round box with the question, tools on the left and a round send button.
 * Enter sends, Shift+Enter starts a new line. The chat and every tool page use it.
 */
export function PromptBox({
  value,
  onChange,
  onSubmit,
  placeholder,
  label = placeholder,
  busy = false,
  onStop,
  blocked = false,
  optional = false,
  above,
  tools,
  maxLength = 2000,
  sendLabel = uz.chat.send,
  fieldRef,
  testId = "composer",
  sendTestId = "send",
}: {
  value: string;
  onChange: (value: string) => void;
  onSubmit: () => void;
  placeholder: string;
  /** spoken name of the field when the placeholder is only an example */
  label?: string;
  /** an answer is being made: the send button becomes «stop» (or is disabled without `onStop`) */
  busy?: boolean;
  onStop?: () => void;
  /** something else has to be done first (e.g. a file is still being read) */
  blocked?: boolean;
  /** may be sent empty: the text only adds to what is chosen in `tools` */
  optional?: boolean;
  /** attached files */
  above?: ReactNode;
  /** buttons left of the send button */
  tools?: ReactNode;
  maxLength?: number;
  sendLabel?: string;
  fieldRef?: RefObject<HTMLTextAreaElement | null>;
  testId?: string;
  sendTestId?: string;
}) {
  const ready = !busy && !blocked && (optional || value.trim() !== "");
  return (
    <form
      className="prompt-box"
      onSubmit={(e) => {
        e.preventDefault();
        if (ready) onSubmit();
      }}
    >
      {above}
      <textarea
        ref={fieldRef}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        onKeyDown={(e) => {
          if (e.key !== "Enter" || e.shiftKey || e.nativeEvent.isComposing) return;
          e.preventDefault();
          if (ready) onSubmit();
        }}
        placeholder={placeholder}
        aria-label={label}
        rows={1}
        maxLength={maxLength}
        data-testid={testId}
      />
      <div className="prompt-bar">
        {tools}
        {busy && onStop ? (
          <button
            type="button"
            className="prompt-send"
            onClick={(e) => {
              // Stopping turns this same element into the submit button before the click ends: it must not send.
              e.preventDefault();
              onStop();
            }}
            aria-label={uz.chat.stop}
            title={uz.chat.stop}
            data-testid="stop"
          >
            <IconStop size={18} />
          </button>
        ) : (
          <button type="submit" className="prompt-send" disabled={!ready} aria-label={sendLabel} title={sendLabel} data-testid={sendTestId}>
            <IconArrowUp size={19} />
          </button>
        )}
      </div>
    </form>
  );
}
