// Unit tests of the chat answer state (src/lib/turnView.ts), its steps (answerSteps.ts), found works and attachments.
// The events are written by hand to the /turn contract; no stack, no network.
// Run: node --experimental-transform-types --import ./test/register.mjs --test test/turnView.test.ts
import assert from "node:assert/strict";
import { test } from "node:test";

import { uz } from "@/i18n/uz";
import { answerSteps } from "@/lib/answerSteps";
import type { AnalysisRun, AnswerCheck, ChatMessage, ChatWork, DocumentsToolData, SearchToolData } from "@/lib/api";
import { addDoc, chatHref, docAttachment, docsBlock, MAX_DOCS, QUEUED_LONG_MS, updateDoc } from "@/lib/attachments";
import type { TurnEvent } from "@/lib/turnStream";
import {
  applyEvent,
  applyFailure,
  lastAttachment,
  settle,
  startedAnalysis,
  storedMessage,
  toolOf,
  type UIMessage,
} from "@/lib/turnView";
import { isFolded, sourceProblems } from "@/lib/works";

const s = uz.chat.steps;

const message = (over: Partial<UIMessage> = {}): UIMessage => ({
  id: -1,
  role: "assistant",
  content: "",
  status: "complete",
  provider: null,
  model: null,
  locality: null,
  route_reason: null,
  error_code: null,
  privacy_flags: [],
  latency_ms: null,
  created_at: "2026-12-27T00:00:00Z",
  ...over,
});
const asked = () => message({ streaming: true, route: null });
const run = (m: UIMessage, ...events: TurnEvent[]) => events.reduce(applyEvent, m);
const states = (m: UIMessage) => Object.fromEntries(answerSteps(m).map((x) => [x.id, x.state]));

const route = (tool: "chat" | "search" | "documents" | "data", note: string | null = null): TurnEvent => ({
  type: "route",
  tool,
  by: "ai",
  note,
});
const start: TurnEvent = { type: "start", provider: "p", model: "m", locality: "local", skipped: [] };
const saved: TurnEvent = { type: "saved", message_id: 7, run_id: null };
const done = (text: string, check: AnswerCheck | null): TurnEvent => ({
  type: "done",
  text,
  check,
  latency_ms: 5,
  input_tokens: null,
  output_tokens: null,
});
const clean: AnswerCheck = { cited: [1], uncited: false, invalid_markers: [], numbers: { checked: 1, verified: ["5"], unverified: [] } };

const work = (n: number): ChatWork => ({
  n,
  sources: ["openalex"],
  work: {
    source_id: `w${n}`,
    title: `Work ${n}`,
    authors: [],
    year: 2020,
    venue: null,
    doi: null,
    url: null,
    abstract: null,
    cited_by: null,
    open_access_url: null,
    type: null,
    provenance: { source: "openalex", retrieved_at: "", request_url: null, cached: false, is_sample: true },
  },
});
const search = (over: Partial<SearchToolData> = {}): SearchToolData => ({
  kind: "search",
  query: { search_text: "remittances", years_from: 2015 },
  works: [work(1), work(2)],
  summarized: 2,
  sources: [{ source: "openalex", status: "ok", detail: null, stale: false }],
  check: null,
  ...over,
});
const documents = (over: Partial<DocumentsToolData> = {}): DocumentsToolData => ({
  kind: "documents",
  documents: [{ id: "d1", title: "Hujjat" }],
  sources: [
    { n: 1, document_id: "d1", document_title: "Hujjat", heading: "", page_from: 1, page_to: 1, page_label: "1-bet", kind: "text", excerpt: "x" },
  ],
  retrieval: "hybrid",
  notes: [],
  check: null,
  no_sources: false,
  ...over,
});
const dataset = { id: "ds", title: "SIAT" };
const analysisRun = { id: 3, tool: "ols", interpretation: null, interpretation_meta: null } as unknown as AnalysisRun;

test("chat answer: chosen by the server, streamed, then takes the stored id", () => {
  let m = asked();
  assert.equal(toolOf(m), null, "still being chosen");
  m = run(m, route("chat", "Maxfiy suhbat"));
  assert.equal(toolOf(m), "chat");
  assert.deepEqual(answerSteps(m), []);
  m = run(m, start, { type: "delta", text: "Sal" }, { type: "delta", text: "om" });
  assert.equal(m.content, "Salom");
  m = run(m, done("Salom.", null), saved);
  assert.deepEqual([m.content, m.streaming, m.id, m.route?.note], ["Salom.", false, 7, "Maxfiy suhbat"]);
});

test("search: each event moves the steps on; the check of `done` is kept with the works", () => {
  let m = run(asked(), route("search"));
  assert.deepEqual(states(m), { route: "done", search: "active", answer: "waiting", check: "waiting" });
  // the first tool_data may carry only the query
  m = run(m, { type: "tool_data", data: search({ works: [], sources: [], summarized: 0 }) });
  assert.equal(states(m).search, "active");
  m = run(m, { type: "tool_data", data: search() });
  assert.deepEqual(states(m), { route: "done", search: "done", answer: "active", check: "waiting" });
  m = run(m, start, { type: "delta", text: "A [1]" }, done("A [1].", clean), saved);
  assert.deepEqual(states(m), { route: "done", search: "done", answer: "done", check: "done" });
  // a repeated tool_data without a check does not lose it
  m = run(m, { type: "tool_data", data: search() });
  assert.deepEqual((m.tool_data as SearchToolData).check, clean);
});

test("search: reading open full texts is a step of its own, and only when it happened", () => {
  let m = run(asked(), route("search"), { type: "tool_data", data: search({ read: null, summarized: 0 }) });
  assert.deepEqual(states(m), { route: "done", search: "done", read: "active", answer: "waiting", check: "waiting" });
  m = run(m, { type: "tool_data", data: search({ read: 1 }) });
  assert.deepEqual(states(m), { route: "done", search: "done", read: "done", answer: "active", check: "waiting" });
  const detail = (read: number) =>
    answerSteps(run(asked(), route("search"), { type: "tool_data", data: search({ read }) })).find((x) => x.id === "read")?.detail;
  assert.equal(detail(2), s.readDone(2));
  assert.notEqual(detail(0), s.readDone(1));
  // answers saved before, and searches without works, say nothing about reading
  assert.equal(states(run(asked(), route("search"), { type: "tool_data", data: search() })).read, undefined);
  assert.equal(states(run(asked(), route("search"), { type: "tool_data", data: search({ works: [], read: 0 }) })).read, undefined);
});

test("a stored answer shows the same steps as the live one", () => {
  const live = settle(run(asked(), route("search"), { type: "tool_data", data: search() }, start, done("A [1].", clean), saved));
  const rest: UIMessage = { ...live };
  delete rest.route;
  const stored = storedMessage(rest);
  assert.deepEqual(states(stored), states(live));
});

test("search: no works found vs no database answered", () => {
  const down = { source: "arxiv", status: "unavailable", detail: null, stale: false } as const;
  const ended = (d: SearchToolData) => answerSteps(run(asked(), route("search"), { type: "tool_data", data: d }, done("…", null)));
  const none = ended(search({ works: [], summarized: 0 }));
  assert.deepEqual([none[1].state, none[1].detail], ["done", s.searchNone(s.searchQuery("remittances", 2015))]);
  assert.equal(none[2].detail, s.summaryNone, "the AI had nothing to read: no claim that it wrote a summary");
  assert.equal(ended(search({ works: [], summarized: 0, sources: [down] }))[1].state, "error");
});

test("the check step counts the kinds of warnings", () => {
  const bad: AnswerCheck = { cited: [], uncited: true, invalid_markers: ["[9]"], numbers: { checked: 2, verified: [], unverified: ["1", "2"] } };
  const m = run(asked(), route("documents"), { type: "tool_data", data: documents() }, start, done("x [9]", bad));
  const check = answerSteps(m).at(-1)!;
  assert.deepEqual([check.state, check.detail], ["error", s.textCheckProblems(3)]);
});

test("documents: nothing relevant in them", () => {
  const m = run(asked(), route("documents"), { type: "tool_data", data: documents({ sources: [], no_sources: true }) }, done("Topilmadi.", null));
  assert.deepEqual(answerSteps(m).slice(1).map((x) => x.detail), [s.findNone, s.answerNone, s.textCheckNone]);
});

test("official statistics: loaded first, then the analysis steps", () => {
  let m = run(asked(), route("data"));
  assert.deepEqual(states(m), { route: "done", data: "active", plan: "waiting", compute: "waiting", interpret: "waiting", check: "waiting" });
  m = run(m, {
    type: "tool_data",
    data: { kind: "data", dataset, indicators: [{ source: "siat", id: "1", name: "YHM", unit: null, url: null }], notes: [] },
  });
  assert.equal(states(m).data, "done");
  assert.equal(states(m).plan, "active");
  m = run(m, { type: "plan", tool: "ols", params: {}, source: "llm" }, { type: "result", run: analysisRun }, start, { type: "delta", text: "b" });
  assert.equal(m.analysis?.live?.text, "b");
  assert.equal(states(m).interpret, "active");
  m = run(m, { type: "rewrite", problems: [] });
  assert.deepEqual([m.analysis?.live?.text, m.analysis?.live?.rewriting], ["", true]);
  m = settle(run(m, { type: "done", run_id: 3, text: "c", check: { checked: 1, verified: ["5"], unverified: [] }, latency_ms: 1 }, { type: "saved", message_id: 7, run_id: 3 }));
  assert.deepEqual(Object.values(states(m)), Array(6).fill("done"));
  assert.equal(m.analysis_run_id, 3);
});

test("official statistics: a failed load is an error of that step, the analysis never starts", () => {
  const m = settle(run(asked(), route("data"), { type: "error", code: "no_data", message: "Mos ko‘rsatkich topilmadi." }, saved));
  const steps = answerSteps(m);
  assert.deepEqual([steps[1].state, steps[1].detail], ["error", "Mos ko‘rsatkich topilmadi."]);
  assert.equal(steps[2].state, "waiting");
  // reopened: the stored error code, still no run
  const stored = storedMessage(message({ tool: "data", status: "error", error_code: "no_provider" }));
  assert.equal(answerSteps(stored)[1].detail, uz.chat.errorCodes.no_provider);
});

test("attached dataset: four steps, nothing about choosing or loading", () => {
  assert.deepEqual(Object.keys(states(message({ streaming: true, analysis: startedAnalysis }))), ["plan", "compute", "interpret", "check"]);
});

test("the AI asks back: the question, its options and one step, live and reopened", () => {
  const events: TurnEvent[] = [
    { type: "clarify", question: "Qaysi yillar?", options: ["2010–2020", "Hammasi"] },
    { type: "done", text: "Qaysi yillar?", clarify: true, check: null },
    saved,
  ];
  for (const first of [message({ streaming: true, analysis: startedAnalysis }), run(asked(), route("data"))]) {
    const m = settle(run(first, ...events));
    assert.deepEqual(m.tool_data, { kind: "clarify", question: "Qaysi yillar?", options: ["2010–2020", "Hammasi"] });
    assert.deepEqual(answerSteps(m).map((x) => [x.id, x.state, x.detail]), [["plan", "done", s.planClarify]]);
    assert.equal(m.status, "complete");
  }
  const stored = storedMessage(message({ content: "Qaysi yillar?", tool_data: { kind: "clarify", question: "Qaysi yillar?", options: [] } }));
  assert.equal(toolOf(stored), "data");
  assert.equal(answerSteps(stored).length, 1);
});

test("stop and network failure: received text stays, nothing is left running", () => {
  const half = run(asked(), route("search"), { type: "tool_data", data: search() }, start, { type: "delta", text: "A" });
  const stopped = applyFailure(half, { message: "", retryable: false });
  assert.deepEqual([stopped.content, stopped.status, stopped.errorMessage, stopped.streaming], ["A", "partial", uz.chat.stopped, false]);
  assert.equal(states(stopped).answer, "error");
  const cut = applyFailure(asked(), { message: "uzildi", retryable: true });
  assert.deepEqual([cut.status, cut.errorMessage], ["error", "uzildi"]);
  const analysis = applyFailure(run(asked(), route("data")), { message: "uzildi", retryable: true });
  assert.equal(analysis.analysis?.error, "uzildi");
  // the connection ended after a complete answer: nothing to report
  const full = run(asked(), route("chat"), done("ok", null));
  assert.equal(applyFailure(full, { message: "", retryable: false }), full);
});

test("unknown events are ignored", () => {
  const m = asked();
  assert.equal(applyEvent(m, { type: "keepalive" } as unknown as TurnEvent), m);
});

test("lastAttachment: the last file(s) used, including statistics the program loaded", () => {
  const user = (over: Partial<ChatMessage>) => message({ role: "user", ...over });
  const docs = [{ id: "d1", title: "Hujjat" }];
  assert.equal(lastAttachment([user({}), message()]), null);
  assert.deepEqual(lastAttachment([user({ dataset }), message(), user({ documents: docs })]), { kind: "documents", documents: docs });
  assert.deepEqual(lastAttachment([user({ documents: docs }), user({ dataset }), message()]), { kind: "dataset", dataset, loaded: false });
  const loaded = message({ tool: "data", tool_data: { kind: "data", dataset, indicators: [], notes: [] } });
  assert.deepEqual(lastAttachment([user({ documents: docs }), user({}), loaded]), { kind: "dataset", dataset, loaded: true });
});

test("[n] of a folded work, and which databases get a remark", () => {
  const works = Array.from({ length: 8 }, (_, i) => ({ n: i + 1 }));
  assert.deepEqual([5, 6, 99].map((n) => isFolded(works, n)), [false, true, false]);
  const of = (source: string, status: string, stale = false) => ({ source, status, stale, detail: null }) as SearchToolData["sources"][number];
  const list = [of("openalex", "ok"), of("scopus", "not_configured"), of("arxiv", "rate_limited"), of("crossref", "ok", true)];
  assert.deepEqual(sourceProblems(list).map((x) => x.source), ["arxiv", "crossref"]);
});

test("attached documents: no duplicates, a limit, waiting and failure", () => {
  const doc = (id: string, status: "queued" | "ready" | "failed" = "ready") => ({ id, title: id, status, error: null });
  let list = addDoc([], docAttachment(doc("a", "queued"), 0));
  list = addDoc(list, docAttachment(doc("a"), 0));
  assert.equal(list.length, 1);
  assert.equal(docsBlock(list), "parsing");
  assert.equal(updateDoc(list, doc("a", "queued"), QUEUED_LONG_MS + 1)[0].slow, true);
  assert.equal(docsBlock(updateDoc(list, doc("a"), 1)), null);
  assert.equal(docsBlock(updateDoc(list, doc("a", "failed"), 1)), "failed");
  assert.deepEqual(updateDoc([], doc("a"), 1), [], "a detached document does not come back");
  for (let i = 0; i < 20; i++) list = addDoc(list, docAttachment(doc(`x${i}`), 0));
  assert.equal(list.length, MAX_DOCS);
});

test("chatHref: the question with a dataset or with documents", () => {
  assert.equal(chatHref("a b", { id: "1" }, []), "/chat?q=a+b&d=1");
  assert.equal(chatHref("a", null, [{ id: "1" }, { id: "2" }]), "/chat?q=a&doc=1&doc=2");
});

test("an answer the program wrote itself is not called an AI choice or an AI interpretation", () => {
  const ended = (tool: "dynamics" | "ols") =>
    answerSteps(
      run(
        asked(),
        route("data"),
        { type: "plan", tool, params: {}, source: "llm" },
        { type: "result", run: { ...({ id: 3, tool, interpretation: "a" } as AnalysisRun) } },
        done("a", null),
      ),
    );
  const details = (tool: "dynamics" | "ols") => ended(tool).map((x) => x.detail);
  assert.ok(details("dynamics").includes(s.toldByProgram) && !details("dynamics").includes(s.interpretDone));
  assert.ok(details("dynamics").includes(s.planByRule(uz.analysis.tools.dynamics)));
  assert.ok(details("ols").includes(s.interpretDone));
});
