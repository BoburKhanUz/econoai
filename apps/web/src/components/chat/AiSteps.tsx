import { IconAlert, IconCheck } from "@/components/ui/icons";
import { uz } from "@/i18n/uz";
import type { AiStep } from "@/lib/answerSteps";

/** What the AI and the program did for an answer, one line per step (state: icon + text, never colour alone). */
export function AiSteps({ steps }: { steps: AiStep[] }) {
  return (
    <ol className="ai-steps" aria-label={uz.chat.steps.label}>
      {steps.map((s) => (
        <li key={s.id} className={`ai-step ai-step-${s.state}`} data-state={s.state} data-testid={`step-${s.id}`}>
          <span className="ai-step-mark" aria-hidden="true">
            {s.state === "done" ? <IconCheck size={12} /> : s.state === "error" ? <IconAlert size={12} /> : null}
          </span>
          <span className="ai-step-text">
            <span className="ai-step-title">{s.title}</span>
            <span className="ai-step-detail">
              {s.detail}
              {s.notes?.map((n) => (
                <span key={n} className="ai-step-note">
                  {n}
                </span>
              ))}
            </span>
          </span>
        </li>
      ))}
    </ol>
  );
}
