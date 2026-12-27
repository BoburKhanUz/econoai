"use client";

import type { ReactNode } from "react";

import { RunCard, type LiveInterpretation } from "@/components/analysis/RunCard";
import { IconAlert, IconCheck } from "@/components/ui/icons";
import { uz } from "@/i18n/uz";
import type { AnalysisEvent } from "@/lib/analysisStream";
import type { AnalysisRun } from "@/lib/api";

const t = uz.chat;
const steps = t.steps;
const tools = uz.analysis.tools as Record<string, string>;

export type PlanEvent = Extract<AnalysisEvent, { type: "plan" }>;

/** An analysis answer while it streams (built from the events) or as stored (from the run). */
export interface AnalysisView {
  plan: PlanEvent | null;
  run: AnalysisRun | null;
  /** streaming interpretation; null for a stored answer (the run card reads the stored one) */
  live: LiveInterpretation | null;
  /** error before or instead of an interpretation */
  error: string | null;
  streaming: boolean;
}

type State = "done" | "active" | "error" | "waiting";

function Step({ state, title, children, testId }: { state: State; title: string; children: ReactNode; testId: string }) {
  return (
    <li className={`ai-step ai-step-${state}`} data-state={state} data-testid={testId}>
      <span className="ai-step-mark" aria-hidden="true">
        {state === "done" ? <IconCheck size={12} /> : state === "error" ? <IconAlert size={12} /> : null}
      </span>
      <span className="ai-step-text">
        <span className="ai-step-title">{title}</span>
        <span className="ai-step-detail">{children}</span>
      </span>
    </li>
  );
}

function toolOf(view: AnalysisView): string | null {
  const name = view.plan?.tool ?? view.run?.tool ?? null;
  return name ? (tools[name] ?? name) : null;
}

/** Plan → compute → interpret → check, then the run card (computed table and chart, the checked interpretation). */
export function AnalysisAnswer({ view, labels }: { view: AnalysisView; labels?: Record<string, string> }) {
  const tool = toolOf(view);
  const { run, live, error, streaming } = view;
  const stopped = !streaming;
  const check = live ? live.check : (run?.interpretation_meta?.check ?? null);
  const interpreted = live ? !live.streaming && !live.error && !!live.text : !!run?.interpretation;
  const interpretError = live?.error ?? (run && !run.interpretation ? error : null);

  const planState: State = tool ? "done" : error ? "error" : stopped ? "error" : "active";
  const computeState: State = run ? "done" : !tool ? "waiting" : error || stopped ? "error" : "active";
  const interpretState: State = interpreted
    ? "done"
    : !run
      ? "waiting"
      : interpretError || (stopped && !live?.streaming)
        ? "error"
        : "active";
  const problems = check ? check.unverified.length + (check.claims?.contradictions.length ?? 0) : 0;
  const checkState: State = check ? (problems ? "error" : "done") : interpretState === "error" ? "error" : "waiting";

  const extras = [...(view.plan?.column_corrections ?? []), ...(view.plan?.adjustments ?? [])];

  return (
    <div className="analysis-answer" data-testid="analysis-answer">
      <ol className="ai-steps" aria-label={steps.label}>
        <Step state={planState} title={steps.plan} testId="step-plan">
          {tool ? steps.planDone(tool) : planState === "active" ? steps.planWorking : (error ?? steps.stopped)}
          {extras.map((x) => (
            <span key={x} className="ai-step-note">
              {x}
            </span>
          ))}
        </Step>
        <Step state={computeState} title={steps.compute} testId="step-compute">
          {computeState === "done"
            ? steps.computeDone
            : computeState === "active"
              ? steps.computeWorking
              : computeState === "error"
                ? (error ?? steps.stopped)
                : steps.waiting}
        </Step>
        <Step state={interpretState} title={steps.interpret} testId="step-interpret">
          {interpretState === "done"
            ? steps.interpretDone
            : interpretState === "active"
              ? live?.rewriting
                ? steps.rewriting
                : steps.interpretWorking
              : interpretState === "error"
                ? (interpretError ?? steps.stopped)
                : steps.waiting}
        </Step>
        <Step state={checkState} title={steps.check} testId="step-check">
          {check
            ? problems
              ? steps.checkProblems(problems)
              : check.checked > 0
                ? steps.checkDone(check.checked)
                : steps.checkNone
            : checkState === "error"
              ? steps.stopped
              : steps.checkWorking}
        </Step>
      </ol>
      {run && <RunCard run={run} live={live ?? undefined} busy={streaming} labels={labels} inChat />}
    </div>
  );
}
