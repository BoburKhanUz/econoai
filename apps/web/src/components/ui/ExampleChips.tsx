"use client";

import { IconSparkle } from "@/components/ui/icons";
import { uz } from "@/i18n/uz";

/**
 * Example texts under a multi-line input (UX-1). A click only fills the input (through `onPick`); sending
 * stays a separate, deliberate click or Ctrl+Enter.
 */
export function ExampleChips({
  examples,
  onPick,
  disabled = false,
  testId,
}: {
  examples: readonly string[];
  onPick: (text: string) => void;
  disabled?: boolean;
  testId?: string;
}) {
  if (examples.length === 0) return null;
  return (
    <div className="chips" role="group" aria-label={uz.forms.examplesLabel} data-testid={testId}>
      {examples.map((ex) => (
        <button key={ex} type="button" className="chip" onClick={() => onPick(ex)} disabled={disabled} title={uz.forms.examplesLabel}>
          <IconSparkle size={12} />
          <span>{ex}</span>
        </button>
      ))}
    </div>
  );
}

/** Small «Ctrl+Enter — yuborish» note under a multi-line form. */
export function SubmitHint({ id }: { id?: string }) {
  return (
    <span id={id} className="muted small kbd-hint">
      {uz.forms.submitHint}
    </span>
  );
}

/** The Ctrl+Enter note and the example chips, placed right under a multi-line input. */
export function InputAids({
  hintId,
  examples = [],
  onPick,
  disabled,
  testId,
}: {
  hintId: string;
  examples?: readonly string[];
  onPick?: (text: string) => void;
  disabled?: boolean;
  testId?: string;
}) {
  return (
    <div className="input-aids">
      <SubmitHint id={hintId} />
      {onPick && <ExampleChips examples={examples} onPick={onPick} disabled={disabled} testId={testId} />}
    </div>
  );
}
