import { IconAlert, IconCheck, IconChevronDown } from "@/components/ui/icons";
import { uz } from "@/i18n/uz";
import { foldedSteps, type AiStep } from "@/lib/answerSteps";

function StepList({ steps }: { steps: AiStep[] }) {
  return (
    <ol className="ai-steps" aria-label={uz.chat.steps.label}>
      {steps.map((s) => (
        <li key={s.id} className="ai-step" data-state={s.state} data-testid={`step-${s.id}`}>
          <span className="ai-step-mark" aria-hidden="true">
            {s.state === "done" ? (
              <IconCheck size={17} />
            ) : s.state === "error" ? (
              <IconAlert size={16} />
            ) : (
              s.state === "active" && <span className="spinner" />
            )}
          </span>
          <span>
            {s.text}
            {s.notes?.map((n) => (
              <span key={n} className="ai-step-note">
                {n}
              </span>
            ))}
          </span>
        </li>
      ))}
    </ol>
  );
}

/**
 * What the AI and the program do for an answer: one line per step while it is being made (steps still to come are not
 * shown), then a single line that opens the full list. Icon + text, never colour alone.
 */
export function AiSteps({ steps, running }: { steps: AiStep[]; running: boolean }) {
  if (steps.length === 0) return null;
  // a single step has nothing to fold
  if (running || steps.length === 1) return <StepList steps={steps} />;
  const { ok, text } = foldedSteps(steps);
  return (
    <details className="ai-folded" data-ok={ok} data-testid="steps">
      <summary data-testid="steps-summary">
        {ok ? <IconCheck size={17} /> : <IconAlert size={16} />}
        <span>{text}</span>
        <IconChevronDown size={15} />
      </summary>
      <StepList steps={steps} />
    </details>
  );
}
