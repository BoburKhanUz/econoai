import { Steps, type Step, type StepState } from "@/components/research/parts";
import { IconAlert, IconCheck } from "@/components/ui/icons";
import { uz } from "@/i18n/uz";
import type { ReviewCheck } from "@/lib/api";
import type { DeepNode, DeepRun, DeepStatus } from "@/lib/deepResearch";

const t = uz.research.deep;

const pad = (n: number) => String(n).padStart(2, "0");

/** Local time as YYYY-MM-DD HH:MM. */
export function formatTime(iso: string): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

/** Status in words, with an icon for the finished ones. */
export function StatusChip({ status }: { status: DeepStatus }) {
  return (
    <span className="rs-deep-status" data-testid="deep-status" data-status={status}>
      {status === "done" && <IconCheck size={14} />}
      {status === "failed" && <IconAlert size={14} />}
      {t.status[status] ?? status}
    </span>
  );
}

/** The graph nodes as the user sees them: rewriting parts that failed the check belongs to the check. */
const STAGES = ["plan", "search", "write", "synthesize", "check", "assemble"] as const;
type Stage = (typeof STAGES)[number];

const stageOf = (node: DeepNode): Stage => (node === "revise" ? "check" : node);

/** The stage running now (or where a failed run stopped). */
const currentStage = (run: DeepRun): Stage => stageOf(run.progress?.next ?? "plan");

/** What a finished stage found, from the run's own counters. */
function doneText(stage: Stage, run: DeepRun): string {
  const p = run.progress;
  const d = t.stagesDone;
  switch (stage) {
    case "plan":
      return d.plan(p?.sub_questions?.length ?? 0);
    case "search":
      return d.search(p?.sources ?? 0);
    case "write":
      return d.write(p?.sections ?? 0);
    case "check":
      return p?.revision_round ? `${d.check} (${t.revised(p.revision_round)})` : d.check;
    default:
      return d[stage];
  }
}

/** `completed` lists finished nodes in order (check and revise may repeat), `next` is the node running now. */
export function deepSteps(run: DeepRun): Step[] {
  const completed = (run.progress?.completed ?? []).map(stageOf);
  const current = currentStage(run);
  return STAGES.map((stage) => {
    let state: StepState;
    if (run.status === "running" && stage === current) state = "active";
    else if (run.status === "failed" && stage === current) state = "failed";
    else if (completed.includes(stage)) state = "done";
    else if (run.status === "done") state = "skipped";
    else if (run.status === "failed") state = "not_run";
    else state = "pending";
    const revising = state === "active" && run.progress?.next === "revise";
    const failing = run.progress?.failing_parts ?? 0;
    const text =
      state === "done"
        ? doneText(stage, run)
        : revising
          ? `${t.revising}${failing > 0 ? ` (${t.failing(failing)})` : ""}`
          : t.stages[stage];
    return { id: stage, state, text };
  });
}

/** Finished stages of all, for the progress bar. */
export const deepProgress = (run: DeepRun) => ({
  done: run.status === "queued" ? 0 : STAGES.indexOf(currentStage(run)),
  of: STAGES.length,
});

/** One-line text for the aria-live region; changes only when the stage changes. */
export function liveText(run: DeepRun): string {
  if (run.status === "queued") return t.liveQueued;
  if (run.status === "done") return t.liveDone;
  if (run.status === "failed") return t.liveFailed;
  const stage = currentStage(run);
  const text = run.progress?.next === "revise" ? t.revising : t.stages[stage];
  return t.liveStage(STAGES.indexOf(stage) + 1, STAGES.length, text);
}

export const DeepStages = ({ run }: { run: DeepRun }) => (
  <Steps steps={deepSteps(run)} label={t.stagesLabel} testId="deep-stages" />
);

export const markers = (ns: number[]) => ns.map((n) => `[${n}]`).join(", ");

/** What is wrong with one part of the report; nothing for a part that passed the check. */
export function PartProblems({ check }: { check: ReviewCheck }) {
  if (check.ok) return null;
  const unverified = check.numbers?.unverified ?? [];
  const problems: string[] = [];
  if (check.no_citations) problems.push(t.partNoCitations);
  if (check.invalid_markers.length) problems.push(t.partInvalid(check.invalid_markers.join(", ")));
  if (check.paragraphs_without_citation.length) problems.push(t.partUncited(check.paragraphs_without_citation.length));
  if (unverified.length) problems.push(t.partNumbers(unverified.join(", ")));
  return (
    <div className="check-chip check-warn" data-testid="deep-part-check">
      <span className="check-icon">
        <IconAlert size={14} />
      </span>
      <div>
        {t.partFail}
        <ul>
          {problems.map((p) => (
            <li key={p}>{p}</li>
          ))}
        </ul>
      </div>
    </div>
  );
}
