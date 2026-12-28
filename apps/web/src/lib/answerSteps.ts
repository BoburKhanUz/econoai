// The steps shown above an AI answer (route → work → text → check), computed from its state. Pure: the same function
// serves a streaming and a reopened answer.

import { uz } from "@/i18n/uz";
import type { AnswerCheck, DocumentsToolData, SearchToolData } from "@/lib/api";
import { toolOf, type AnalysisView, type UIMessage } from "@/lib/turnView";

const s = uz.chat.steps;
const toolNames = uz.analysis.tools as Record<string, string>;

export type StepState = "done" | "active" | "error" | "waiting";

export interface AiStep {
  id: string;
  state: StepState;
  title: string;
  detail: string;
  notes?: string[];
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
      title: s.plan,
      detail: {
        done: byProgram ? s.planByRule(tool ?? "") : s.planDone(tool ?? ""),
        active: s.planWorking,
        error: error ?? s.stopped,
        waiting: s.waiting,
      }[plan],
      notes: [...(view.plan?.column_corrections ?? []), ...(view.plan?.adjustments ?? [])],
    },
    {
      id: "compute",
      state: compute,
      title: s.compute,
      detail: { done: s.computeDone, active: s.computeWorking, error: error ?? s.stopped, waiting: s.waiting }[compute],
    },
    {
      id: "interpret",
      state: interpret,
      title: s.interpret,
      detail: {
        done: byProgram ? s.toldByProgram : s.interpretDone,
        active: live?.rewriting ? s.rewriting : s.interpretWorking,
        error: interpretError ?? s.stopped,
        waiting: s.waiting,
      }[interpret],
    },
    {
      id: "check",
      state: checked,
      title: s.check,
      detail: check
        ? problems
          ? s.checkProblems(problems)
          : check.checked > 0
            ? s.checkDone(check.checked)
            : s.checkNone
        : checked === "error"
          ? s.stopped
          : s.checkWorking,
    },
  ];
}

function routeStep(m: UIMessage): AiStep {
  const name = s.routeNames[toolOf(m) ?? "chat"];
  return {
    id: "route",
    state: "done",
    title: s.route,
    // who chose is known only while the answer is live; it is not stored with the message
    detail: m.route ? s.routeBy[m.route.by]?.(name) ?? s.routeDone(name) : s.routeDone(name),
    notes: m.route?.note ? [m.route.note] : [],
  };
}

/** Kinds of warnings the check gives (each is one line under the answer). */
export function checkProblems(c: AnswerCheck): number {
  return Number(c.uncited) + Number(c.invalid_markers.length > 0) + Number(c.numbers.unverified.length > 0);
}

/** Text → check, for answers written from sources; `found`: the sources are there. */
function textSteps(
  m: UIMessage,
  found: boolean,
  check: AnswerCheck | null,
  text: { title: string; working: string; done: string; none: string | null },
): AiStep[] {
  const failed = !m.streaming && m.status !== "complete";
  const write: StepState = !found ? "waiting" : failed ? "error" : text.none ? "waiting" : m.streaming ? "active" : "done";
  const problems = check ? checkProblems(check) : 0;
  return [
    {
      id: "answer",
      state: write,
      title: text.title,
      detail:
        write === "waiting"
          ? found && text.none
            ? text.none
            : s.waiting
          : { done: text.done, active: text.working, error: s.stopped }[write],
    },
    {
      id: "check",
      state: check ? (problems ? "error" : "done") : "waiting",
      title: s.check,
      detail: check
        ? problems
          ? s.textCheckProblems(problems)
          : s.textCheckDone
        : m.streaming
          ? s.textCheckWorking
          : failed
            ? s.textCheckSkipped
            : s.textCheckNone,
    },
  ];
}

/** Whether the lookup finished: `tool_data` may arrive first with the query only, then with the results. */
function lookedUp(m: UIMessage, results: number): boolean {
  return results > 0 || m.provider !== null || !!m.content || !m.streaming;
}

function searchSteps(m: UIMessage, data: SearchToolData | null): AiStep[] {
  const found = !!data && lookedUp(m, data.works.length + data.sources.length);
  const query = data ? s.searchQuery(data.query.search_text, data.query.years_from) : "";
  const answered = !!data?.sources.some((x) => x.status === "ok");
  const lookup: AiStep = { id: "search", title: s.search, state: "active", detail: query || s.searchWorking };
  if (found && data) {
    lookup.state = data.works.length || answered ? "done" : "error";
    lookup.detail = data.works.length
      ? s.searchDone(query, data.works.length)
      : answered
        ? s.searchNone(query)
        : s.searchFailed(query);
  } else if (!m.streaming) {
    lookup.state = "error";
    lookup.detail = s.stopped;
  }
  const read = data?.works.length ? data.read : undefined;
  const reading: AiStep[] =
    read === undefined
      ? []
      : [
          {
            id: "read",
            title: s.read,
            state: read !== null ? "done" : m.streaming ? "active" : "error",
            detail: read !== null ? s.readDone(read) : m.streaming ? s.readWorking : s.stopped,
          },
        ];
  const ready = found && read !== null;
  return [
    routeStep(m),
    lookup,
    ...reading,
    ...textSteps(m, ready, data?.check ?? null, {
      title: s.summary,
      working: s.summaryWorking,
      done: s.summaryDone(data?.summarized ?? 0),
      none: ready && !data?.summarized ? s.summaryNone : null,
    }),
  ];
}

function documentSteps(m: UIMessage, data: DocumentsToolData | null): AiStep[] {
  const found = !!data && (data.no_sources || lookedUp(m, data.sources.length));
  const none = !!data && (data.no_sources || data.sources.length === 0);
  const lookup: AiStep = { id: "find", title: s.find, state: "active", detail: s.findWorking };
  if (found && data) {
    lookup.state = "done";
    lookup.detail = none ? s.findNone : s.findDone(data.sources.length);
  } else if (!m.streaming) {
    lookup.state = "error";
    lookup.detail = s.stopped;
  }
  return [
    routeStep(m),
    lookup,
    ...textSteps(m, found, data?.check ?? null, {
      title: s.answer,
      working: s.answerWorking,
      done: s.answerDone,
      none: found && none ? s.answerNone : null,
    }),
  ];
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
      if (data?.kind === "clarify") return [{ id: "plan", state: "done", title: s.plan, detail: s.planClarify }];
      if (!m.analysis) return [];
      // The dataset was attached by the user (/analyze): nothing to choose or load.
      if (m.route === undefined && !m.tool) return analysisSteps(m.analysis);
      const loaded = data?.kind === "data" ? data : null;
      const failed = !m.analysis.streaming || !!m.analysis.error;
      return [
        routeStep(m),
        {
          id: "data",
          state: loaded ? "done" : failed ? "error" : "active",
          title: s.data,
          detail: loaded ? s.dataDone(loaded.indicators.length) : failed ? (m.analysis.error ?? s.stopped) : s.dataWorking,
          notes: loaded?.notes ?? [],
        },
        ...analysisSteps(m.analysis, !!loaded),
      ];
    }
    default:
      return [];
  }
}
