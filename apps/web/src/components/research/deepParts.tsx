import { uz } from "@/i18n/uz";
import type { ReviewCheck } from "@/lib/api";
import { DEEP_NODES, type DeepNode, type DeepRun, type DeepStatus } from "@/lib/deepResearch";

import styles from "./DeepResearchTab.module.css";

const t = uz.research.deep;

const pad = (n: number) => String(n).padStart(2, "0");

/** Local time as YYYY-MM-DD HH:MM. */
export function formatTime(iso: string): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

const STATUS_ICON: Record<DeepStatus, string> = { queued: "◷", running: "↻", done: "✓", failed: "✗" };
const STATUS_CLASS: Record<DeepStatus, string> = {
  queued: styles.chipQueued,
  running: styles.chipRunning,
  done: styles.chipDone,
  failed: styles.chipFailed,
};

/** Status as icon + text (never colour alone). */
export function StatusChip({ status }: { status: DeepStatus }) {
  return (
    <span className={`${styles.chip} ${STATUS_CLASS[status] ?? ""}`} data-testid="deep-status" data-status={status}>
      <span className={status === "running" ? styles.spin : undefined} aria-hidden="true">
        {STATUS_ICON[status] ?? "•"}
      </span>
      {t.status[status] ?? status}
    </span>
  );
}

type StageState = "done" | "active" | "pending" | "skipped" | "failed" | "not_run";
const STAGE_ICON: Record<StageState, string> = { done: "✓", active: "…", pending: "○", skipped: "–", failed: "✗", not_run: "○" };

/**
 * State of each graph node from the run's progress: `completed` lists finished nodes in order (check/revise
 * may repeat), `next` is the node running now (or where a failed run stopped).
 */
export function stageStates(run: DeepRun): { node: DeepNode; state: StageState; count: number }[] {
  const p = run.progress ?? { node: null, next: "plan" };
  const completed = p.completed ?? [];
  return DEEP_NODES.map((node) => {
    const count = completed.filter((x) => x === node).length;
    let state: StageState;
    if (run.status === "running" && p.next === node) state = "active";
    else if (run.status === "failed" && p.next === node) state = "failed";
    else if (count > 0) state = "done";
    else if (run.status === "done") state = "skipped";
    else if (run.status === "queued" || run.status === "running") state = "pending";
    else state = "not_run";
    return { node, state, count };
  });
}

/** One-line text for the aria-live region; changes only when the step changes. */
export function liveText(run: DeepRun): string {
  if (run.status === "queued") return t.liveQueued;
  if (run.status === "done") return t.liveDone;
  if (run.status === "failed") return t.liveFailed;
  const next = run.progress?.next ?? "plan";
  return t.liveStage(t.stages[next] ?? next);
}

export function Stages({ run }: { run: DeepRun }) {
  return (
    <ol className={`stages ${styles.stages}`} aria-label={t.stagesLabel} data-testid="deep-stages">
      {stageStates(run).map(({ node, state, count }) => (
        <li key={node} className={`stage stage-${state}`} aria-current={state === "active" ? "step" : undefined} data-state={state}>
          <span className="stage-icon" aria-hidden="true">
            {STAGE_ICON[state]}
          </span>
          <span>
            {t.stages[node] ?? node}{" "}
            <span className="muted small">
              — {t.stageStates[state]}
              {count > 1 || (node === "revise" && count > 0) ? ` (${t.timesDone(count)})` : ""}
            </span>
          </span>
        </li>
      ))}
    </ol>
  );
}

const markers = (ns: number[]) => ns.map((n) => `[${n}]`).join(", ");

/** Compact per-part check: ok/failed chip, given sources, and each concrete problem. */
export function PartCheck({ check, revisions, sources }: { check: ReviewCheck; revisions: number; sources: number[] }) {
  const unverified = check.numbers?.unverified ?? [];
  const problems: string[] = [];
  if (check.no_citations) problems.push(t.partNoCitations);
  if (check.invalid_markers.length) problems.push(t.partInvalid(check.invalid_markers.join(", ")));
  if (check.paragraphs_without_citation.length) problems.push(t.partUncited(check.paragraphs_without_citation.length));
  if (unverified.length) problems.push(t.partNumbers(unverified.join(", ")));
  return (
    <div className={styles.partCheck} data-testid="deep-part-check">
      <div className={styles.partCheckHead}>
        <span className={`${styles.chip} ${check.ok ? styles.chipDone : styles.chipWarn}`}>
          <span aria-hidden="true">{check.ok ? "✓" : "⚠"}</span>
          {check.ok ? t.partOk : t.partFail}
        </span>
        {revisions > 0 && <span className="muted small">{t.partRevisions(revisions)}</span>}
        {sources.length > 0 && <span className="muted small">{t.partSources(markers(sources))}</span>}
      </div>
      {problems.length > 0 && (
        <ul className={styles.problems}>
          {problems.map((p) => (
            <li key={p}>{p}</li>
          ))}
        </ul>
      )}
    </div>
  );
}

export { markers };
