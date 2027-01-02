// What the AI and the program did for an answer (question → work → text → check), computed from its state: the live
// lines, and the one line they fold into. Pure: the same functions serve a streaming and a reopened answer.

import { uz } from "@/i18n/uz";
import type { AnswerCheck, DataToolData, DocumentsToolData, SearchToolData } from "@/lib/api";
import { toolOf, type AnalysisView, type UIMessage } from "@/lib/turnView";

const s = uz.chat.steps;
const toolNames = uz.analysis.tools as Record<string, string>;

export type StepState = "done" | "active" | "error" | "waiting";

export interface AiStep {
  id: string;
  state: StepState;
  text: string;
  notes?: string[];
  /** Its part of the folded line; a step without one is only in the full list. */
  brief?: string;
}

/** Plan → compute → interpret → check. `ready`: the data to analyse is there (it may have to be loaded first). */
export function analysisSteps(view: AnalysisView, ready = true): AiStep[] {
  const { run, live, error, streaming } = view;
  const name = view.plan?.tool ?? run?.tool ?? null;
  const tool = name ? (toolNames[name] ?? name) : null;
  const byProgram = name === "dynamics";
  const stopped = !streaming;
  const check = live ? live.check : (run?.interpretation_meta?.check ?? null);
  const interpreted = live ? !live.streaming && !live.error && !!live.text : !!run?.interpretation;
  const interpretError = live?.error ?? (run && !run.interpretation ? error : null);

  const plan: StepState = tool ? "done" : !ready ? "waiting" : error || stopped ? "error" : "active";
  const compute: StepState = run ? "done" : !tool ? "waiting" : error || stopped ? "error" : "active";
  const interpret: StepState = interpreted
    ? "done"
    : !run
      ? "waiting"
      : interpretError || (stopped && !live?.streaming)
        ? "error"
        : "active";
  const problems = check ? check.unverified.length + (check.claims?.contradictions.length ?? 0) : 0;
  const checked: StepState = check ? (problems ? "error" : "done") : interpret === "error" ? "error" : "waiting";

  return [
    {
      id: "plan",
      state: plan,
      text: { done: (byProgram ? s.planByRule : s.planDone)(tool ?? ""), error: s.planStopped, active: s.plan, waiting: s.plan }[plan],
      notes: [
        ...(plan === "error" && error ? [error] : []),
        ...(view.plan?.column_corrections ?? []),
        ...(view.plan?.adjustments ?? []),
      ],
      brief: plan === "error" ? s.planStopped : undefined,
    },
    {
      id: "compute",
      state: compute,
      text: { done: s.computeDone, error: s.computeStopped, active: s.compute, waiting: s.compute }[compute],
      notes: compute === "error" && error ? [error] : [],
      brief: compute === "error" ? s.computeStopped : (s.computed[name ?? ""] ?? s.computedOther),
    },
    {
      id: "interpret",
      state: interpret,
      text: {
        done: byProgram ? s.toldByProgram : s.interpretDone,
        error: s.interpretStopped,
        active: live?.rewriting ? s.rewriting : s.interpret,
        waiting: s.interpret,
      }[interpret],
      notes: interpret === "error" && interpretError ? [interpretError] : [],
      brief: interpret === "error" ? s.interpretStopped : undefined,
    },
    {
      id: "check",
      state: checked,
      text: check
        ? problems
          ? s.checkProblems(problems)
          : check.checked > 0
            ? s.checkDone(check.checked)
            : s.checkNone
        : checked === "error"
          ? s.checkSkipped
          : s.check,
      brief: check ? (problems ? s.problemBrief : check.checked > 0 ? s.checkBrief : undefined) : undefined,
    },
  ];
}

function routeStep(m: UIMessage): AiStep {
  const name = s.routeNames[toolOf(m) ?? "chat"];
  return {
    id: "route",
    state: "done",
    // who chose is known only while the answer is live; it is not stored with the message
    text: m.route ? s.routeBy[m.route.by]?.(name) ?? s.routeDone(name) : s.routeDone(name),
    notes: m.route?.note ? [m.route.note] : [],
  };
}

/** Kinds of warnings the check gives (each is one line under the answer). */
export function checkProblems(c: AnswerCheck): number {
  return (
    Number(c.uncited) +
    Number(c.invalid_markers.length > 0) +
    Number(c.numbers.unverified.length > 0) +
    Number(!!c.support?.weak.length)
  );
}

/** Text → check, for answers written from sources; `found`: the sources are there. */
function textSteps(m: UIMessage, found: boolean, check: AnswerCheck | null, text: { done: string; none: string | null }): AiStep[] {
  const failed = !m.streaming && m.status !== "complete";
  const write: StepState = !found ? "waiting" : failed ? "error" : text.none ? "waiting" : m.streaming ? "active" : "done";
  const problems = check ? checkProblems(check) : 0;
  const empty = !!check?.not_found && !problems;
  return [
    {
      id: "answer",
      state: write,
      text: write === "done" ? text.done : write === "error" ? s.answerStopped : found && text.none ? text.none : s.answer,
      brief: write === "error" ? s.answerStopped : undefined,
    },
    {
      id: "check",
      state: check ? (problems ? "error" : "done") : "waiting",
      text: check
        ? problems
          ? s.textCheckProblems(problems)
          : empty
            ? s.textCheckNone
            : check.support?.checked
              ? s.textCheckMeaning
              : s.textCheckDone
        : m.streaming
          ? s.textCheck
          : failed
            ? s.textCheckSkipped
            : s.textCheckNone,
      brief: check ? (problems ? s.problemBrief : empty ? undefined : s.textCheckBrief) : undefined,
      notes: check?.support?.moved.length ? [s.textCheckMoved(check.support.moved.length)] : [],
    },
  ];
}

/** Whether the lookup finished: `tool_data` may arrive first with the query only, then with the results. */
function lookedUp(m: UIMessage, results: number): boolean {
  return results > 0 || m.provider !== null || !!m.content || !m.streaming;
}

function searchLookup(m: UIMessage, data: SearchToolData | null, found: boolean): AiStep {
  const step = (state: StepState, text: string, brief = text): AiStep => ({
    id: "search",
    state,
    text,
    brief,
    notes: data?.query.search_text ? [s.searchQuery(data.query.search_text, data.query.years_from)] : [],
  });
  if (!found || !data) return m.streaming ? step("active", s.search) : step("error", s.searchStopped);
  const answered = data.sources.filter((x) => x.status === "ok").length;
  const n = data.works.length;
  if (data.memory) return step("done", s.memoryDone(n));
  if (n) return step("done", answered ? s.searchDone(n, answered) : s.searchBrief(n), s.searchBrief(n));
  return answered ? step("done", s.searchNone) : step("error", s.searchFailed);
}

function readStep(m: UIMessage, read: number | null, recalled: number): AiStep {
  if (read !== null)
    return {
      id: "read",
      state: "done",
      text: read ? s.readDone(read, recalled) : s.readNone,
      brief: read ? s.readBrief(read) : s.readNoneBrief,
    };
  return m.streaming
    ? { id: "read", state: "active", text: s.read }
    : { id: "read", state: "error", text: s.readStopped, brief: s.readStopped };
}

function searchSteps(m: UIMessage, data: SearchToolData | null): AiStep[] {
  const found = !!data && lookedUp(m, data.works.length + data.sources.length);
  if (data?.author) return [routeStep(m), searchLookup(m, data, found)];
  const read = data?.works.length ? data.read : undefined;
  const ready = found && read !== null;
  return [
    routeStep(m),
    searchLookup(m, data, found),
    ...(read === undefined ? [] : [readStep(m, read, data?.recalled ?? 0)]),
    ...textSteps(m, ready, data?.check ?? null, {
      done: s.summaryDone(data?.summarized ?? 0),
      none: ready && !data?.summarized ? s.summaryNone : null,
    }),
  ];
}

function documentSteps(m: UIMessage, data: DocumentsToolData | null): AiStep[] {
  const found = !!data && (data.no_sources || lookedUp(m, data.sources.length));
  const none = !!data && (data.no_sources || data.sources.length === 0);
  const notFound = !!data?.check?.not_found;
  const [state, text]: [StepState, string] =
    found && data
      ? ["done", none ? s.findNone : notFound ? s.findNear(data.sources.length) : s.findDone(data.sources.length)]
      : m.streaming
        ? ["active", s.find]
        : ["error", s.findStopped];
  return [
    routeStep(m),
    { id: "find", state, text, brief: text },
    ...textSteps(m, found, data?.check ?? null, { done: notFound ? s.answerNotFound : s.answerDone, none: found && none ? s.answerNone : null }),
  ];
}

function dataStep(view: AnalysisView, loaded: DataToolData | null): AiStep {
  if (loaded) {
    const names = [...new Set(loaded.indicators.map((i) => uz.chat.indicatorSources[i.source] ?? i.source))];
    const text = names.length ? s.dataDone(names.join(s.and), loaded.indicators.length) : s.dataReused;
    return { id: "data", state: "done", text, brief: text };
  }
  if (view.streaming && !view.error) return { id: "data", state: "active", text: s.data };
  return { id: "data", state: "error", text: s.dataStopped, notes: view.error ? [view.error] : [], brief: s.dataStopped };
}

/** Steps of a message's answer; a plain chat answer (or one still being routed) has none. */
export function answerSteps(m: UIMessage): AiStep[] {
  const data = m.tool_data ?? null;
  switch (toolOf(m)) {
    case "search":
      return searchSteps(m, data?.kind === "search" ? data : null);
    case "documents":
      return documentSteps(m, data?.kind === "documents" ? data : null);
    case "data": {
      if (data?.kind === "clarify") return [{ id: "plan", state: "done", text: s.planClarify, brief: s.planClarify }];
      if (!m.analysis) return [];
      // The dataset was attached by the user (/analyze): nothing to choose or load.
      if (m.route === undefined && !m.tool) return analysisSteps(m.analysis);
      const loaded = data?.kind === "data" ? data : null;
      return [routeStep(m), dataStep(m.analysis, loaded), ...analysisSteps(m.analysis, !!loaded)];
    }
    case "market": {
      if (data?.kind !== "market" || data.status === "ask") return [];
      return [routeStep(m), { id: "compute", state: "done", text: s.marketDone, brief: s.marketBrief }];
    }
    case "practice": {
      if (data?.kind !== "practice") return [routeStep(m), { id: "compute", state: m.streaming ? "active" : "error", text: m.streaming ? s.practice : s.practiceStopped }];
      const n = data.problems.length;
      const text = n === 0 ? s.practiceNone : data.by === "program" ? s.practiceDone(n) : s.practiceByAi(n);
      return [routeStep(m), { id: "compute", state: "done", text, brief: n === 0 ? s.practiceNone : s.practiceBrief(n) }];
    }
    default:
      return [];
  }
}

/** The line the finished steps fold into, made of what really happened. `ok`: no step failed, no check found anything. */
export function foldedSteps(steps: AiStep[]): { ok: boolean; text: string } {
  const text = steps
    .filter((x) => (x.state === "done" || x.state === "error") && x.brief)
    .map((x, i) => (i === 0 ? x.brief! : x.brief![0].toLowerCase() + x.brief!.slice(1)))
    .join(", ");
  return { ok: steps.every((x) => x.state !== "error"), text: text && text[0].toUpperCase() + text.slice(1) };
}
