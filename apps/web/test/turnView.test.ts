// Unit tests of the chat answer state (src/lib/turnView.ts), its steps (answerSteps.ts), found works and attachments.
// The events are written by hand to the /turn contract; no stack, no network.
// Run: node --experimental-transform-types --import ./test/register.mjs --test test/turnView.test.ts
import assert from "node:assert/strict";
import { test } from "node:test";

import { uz } from "@/i18n/uz";
import { answerSteps, foldedSteps } from "@/lib/answerSteps";
import { answerText } from "@/lib/answerText";
import type { AnalysisRun, AnswerCheck, ChatMessage, ChatWork, DocumentsToolData, SearchToolData } from "@/lib/api";
import { addDoc, chatHref, docAttachment, docsBlock, MAX_DOCS, QUEUED_LONG_MS, queueState, updateDoc } from "@/lib/attachments";
import type { TurnEvent } from "@/lib/turnStream";
import {
  applyEvent,
  applyFailure,
  keepsOld,
  lastAttachment,
  settle,
  startedAnalysis,
  storedMessage,
  toolOf,
  type UIMessage,
} from "@/lib/turnView";
import { sourceProblems } from "@/lib/works";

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

test("books that hold no answer leave no trace when general knowledge answers", () => {
  let m = applyEvent(asked(), { type: "route", tool: "documents", by: "books", note: null });
  assert.match(answerSteps(m)[0].text, /hujjatlaringizda bor/);
  m = applyEvent(m, {
    type: "tool_data",
    data: { kind: "documents", documents: [{ id: "d", title: "Darslik" }], sources: [], retrieval: "hybrid", notes: [], check: null, no_sources: false },
  });
  assert.equal(toolOf(m), "documents");
  m = applyEvent(m, { type: "route", tool: "chat", by: "books", note: "Hujjatlaringizda bu savolga javob topilmadi." });
  assert.deepEqual([toolOf(m), m.tool, m.tool_data, answerSteps(m)], ["chat", null, null, []]);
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
  const text = (read: number) =>
    answerSteps(run(asked(), route("search"), { type: "tool_data", data: search({ read }) })).find((x) => x.id === "read")?.text;
  assert.equal(text(2), s.readDone(2, 0));
  const kept = run(asked(), route("search"), { type: "tool_data", data: search({ read: 3, recalled: 2 }) });
  assert.match(answerSteps(kept).find((x) => x.id === "read")?.text ?? "", /3 ta .* 2 tasi avval/);
  assert.equal(text(0), s.readNone);
  // answers saved before, and searches without works, say nothing about reading
  assert.equal(states(run(asked(), route("search"), { type: "tool_data", data: search() })).read, undefined);
  assert.equal(states(run(asked(), route("search"), { type: "tool_data", data: search({ works: [], read: 0 }) })).read, undefined);
});

test("articles read before answer without a word about asking the databases", () => {
  let m = applyEvent(asked(), { type: "route", tool: "search", by: "articles", note: null });
  m = run(m, { type: "tool_data", data: search({ memory: true, sources: [], read: 1, recalled: 1 }) });
  const step = answerSteps(m).find((x) => x.id === "search");
  assert.equal(step?.state, "done");
  assert.match(step?.text ?? "", /Oldin o‘qib saqlangan \d+ ta maqola/);
  assert.match(answerSteps(m)[0].text, /oldin o‘qilgan maqolalarda/);
});

test("a stored answer shows the same steps as the live one", () => {
  const live = settle(run(asked(), route("search"), { type: "tool_data", data: search() }, start, done("A [1].", clean), saved));
  const rest: UIMessage = { ...live };
  delete rest.route;
  const stored = storedMessage(rest);
  assert.deepEqual(states(stored), states(live));
});

test("works of a person: the program chose them, so there is no reading or checking step", () => {
  const m = run(asked(), route("search"), { type: "tool_data", data: search({ author: "Dilnoza Nazarboyeva", summarized: 0, read: 0 }) });
  assert.deepEqual(answerSteps(m).map((x) => x.id), ["route", "search"]);
});

test("search: no works found vs no database answered", () => {
  const down = { source: "arxiv", status: "unavailable", detail: null, stale: false } as const;
  const ended = (d: SearchToolData) => answerSteps(run(asked(), route("search"), { type: "tool_data", data: d }, done("…", null)));
  const none = ended(search({ works: [], summarized: 0 }));
  assert.deepEqual([none[1].state, none[1].text, none[1].notes], ["done", s.searchNone, [s.searchQuery("remittances", 2015)]]);
  assert.equal(none[2].text, s.summaryNone, "the AI had nothing to read: no claim that it wrote a summary");
  assert.equal(ended(search({ works: [], summarized: 0, sources: [down] }))[1].state, "error");
});

test("the check step counts the kinds of warnings", () => {
  const bad: AnswerCheck = { cited: [], uncited: true, invalid_markers: ["[9]"], numbers: { checked: 2, verified: [], unverified: ["1", "2"] } };
  const m = run(asked(), route("documents"), { type: "tool_data", data: documents() }, start, done("x [9]", bad));
  const check = answerSteps(m).at(-1)!;
  assert.deepEqual([check.state, check.text], ["error", s.textCheckProblems(3)]);
});

test("the check step says what was compared, and how many links were moved", () => {
  const numbers = { checked: 0, verified: [], unverified: [] };
  const good: AnswerCheck = { cited: [1], uncited: false, invalid_markers: [], numbers, support: { checked: 2, moved: [{ claim: "x", from: [2], to: 1 }], weak: [] } };
  const last = (c: AnswerCheck) => answerSteps(run(asked(), route("search"), { type: "tool_data", data: search({ read: 1 }) }, start, done("x [1]", c))).at(-1)!;
  assert.deepEqual([last(good).state, last(good).text, last(good).notes], ["done", s.textCheckMeaning, [s.textCheckMoved(1)]]);
  // not compared by meaning: the step does not say it was
  assert.deepEqual([last({ ...good, support: null }).text, last({ ...good, support: null }).notes], [s.textCheckDone, []]);
  const weak = { ...good, support: { checked: 1, moved: [], weak: [{ claim: "x", cited: [1] }] } };
  assert.deepEqual([last(weak).state, last(weak).text], ["error", s.textCheckProblems(1)]);
});

test("documents: an honest «not found» is not a problem of the answer", () => {
  const check: AnswerCheck = { cited: [], uncited: false, not_found: true, invalid_markers: [], numbers: { checked: 0, verified: [], unverified: [] } };
  const m = run(asked(), route("documents"), { type: "tool_data", data: documents() }, start, done("Topilmadi.", check));
  const n = documents().sources.length;
  assert.deepEqual(answerSteps(m).slice(1).map((x) => [x.state, x.text]), [
    ["done", s.findNear(n)],
    ["done", s.answerNotFound],
    ["done", s.textCheckNone],
  ]);
});

test("documents: nothing relevant in them", () => {
  const m = run(asked(), route("documents"), { type: "tool_data", data: documents({ sources: [], no_sources: true }) }, done("Topilmadi.", null));
  assert.deepEqual(answerSteps(m).slice(1).map((x) => x.text), [s.findNone, s.answerNone, s.textCheckNone]);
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
  assert.deepEqual([steps[1].state, steps[1].notes], ["error", ["Mos ko‘rsatkich topilmadi."]]);
  assert.equal(steps[2].state, "waiting");
  // reopened: the stored error code, still no run
  const stored = storedMessage(message({ tool: "data", status: "error", error_code: "no_provider" }));
  assert.deepEqual(answerSteps(stored)[1].notes, [uz.chat.errorCodes.no_provider]);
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
    assert.deepEqual(answerSteps(m).map((x) => [x.id, x.state, x.text]), [["plan", "done", s.planClarify]]);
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

test("which databases get a remark", () => {
  const of = (source: string, status: string, stale = false) => ({ source, status, stale, detail: null }) as SearchToolData["sources"][number];
  const list = [of("openalex", "ok"), of("scopus", "not_configured"), of("arxiv", "rate_limited"), of("crossref", "ok", true)];
  assert.deepEqual(sourceProblems(list).map((x) => x.source), ["arxiv", "crossref"]);
});

test("a file behind a big book is not reported as a stopped service", () => {
  const late = QUEUED_LONG_MS + 1;
  assert.equal(queueState({ status: "queued", ahead: 3 }, late), "behind");
  assert.equal(queueState({ status: "queued", ahead: 1 }, 0), "behind");
  assert.equal(queueState({ status: "queued", ahead: null }, late), "stuck");
  assert.equal(queueState({ status: "queued", ahead: null }, 0), null);
  assert.equal(queueState({ status: "parsing", ahead: null }, late), null);
  const doc = { id: "a", title: "a", status: "queued" as const, error: null, ahead: 2 };
  const [d] = updateDoc([docAttachment(doc, 0)], doc, late);
  assert.deepEqual([d.slow, d.ahead], [false, 2]);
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
  const texts = (tool: "dynamics" | "ols") => ended(tool).map((x) => x.text);
  assert.ok(texts("dynamics").includes(s.toldByProgram) && !texts("dynamics").includes(s.interpretDone));
  assert.ok(texts("dynamics").includes(s.planByRule(uz.analysis.tools.dynamics)));
  assert.ok(texts("ols").includes(s.interpretDone));
});

const folded = (m: UIMessage) => foldedSteps(answerSteps(m));

test("finished steps fold into one line made of what happened", () => {
  const found = [route("search"), { type: "tool_data", data: search({ read: 1 }) }, start] as TurnEvent[];
  assert.deepEqual(folded(run(asked(), ...found, done("A [1].", clean), saved)), {
    ok: true,
    text: [s.searchBrief(2), s.readBrief(1), s.textCheckBrief].join(", "),
  });
  const loaded: TurnEvent = {
    type: "tool_data",
    data: {
      kind: "data",
      dataset,
      indicators: (["siat", "worldbank", "siat"] as const).map((source, i) => ({ source, id: `${i}`, name: "x", unit: null, url: null })),
      notes: [],
    },
  };
  const forecast = settle(
    run(
      asked(),
      route("data"),
      loaded,
      { type: "plan", tool: "forecast", params: {}, source: "llm" },
      { type: "result", run: { ...analysisRun, tool: "forecast" } },
      start,
      { type: "done", run_id: 3, text: "c", check: { checked: 1, verified: ["5"], unverified: [] }, latency_ms: 1 },
      saved,
    ),
  );
  assert.deepEqual(folded(forecast), {
    ok: true,
    text: [s.dataDone("SIAT va World Bank", 3), s.computed.forecast, s.checkBrief].join(", "),
  });
});

test("the folded line says what went wrong and is not marked as passed", () => {
  const bad: AnswerCheck = { ...clean, uncited: true };
  const found = [route("search"), { type: "tool_data", data: search() }, start] as TurnEvent[];
  const warned = folded(run(asked(), ...found, done("A", bad), saved));
  assert.deepEqual([warned.ok, warned.text.endsWith(s.problemBrief)], [false, true]);
  const stopped = folded(applyFailure(run(asked(), ...found, { type: "delta", text: "A" }), { message: "", retryable: false }));
  assert.equal(stopped.ok, false);
  assert.ok(!stopped.text.includes(s.textCheckBrief), "nothing was checked, so nothing says so");
  const noData = folded(settle(run(asked(), route("data"), { type: "error", code: "no_data", message: "Topilmadi." }, saved)));
  assert.deepEqual(noData, { ok: false, text: s.dataStopped });
});

test("asked again: an unfinished answer does not push out a finished one", () => {
  const full = message({ content: "eski" });
  const half = message({ content: "yarim", status: "partial" });
  const failed = message({ status: "error" });
  assert.equal(keepsOld(full, message({ content: "yangi" })), false);
  assert.deepEqual([keepsOld(full, half), keepsOld(full, failed)], [true, true]);
  assert.deepEqual([keepsOld(half, failed), keepsOld(half, half), keepsOld(failed, failed)], [true, false, false]);
});

test("a copied answer: plain text with its [n] and the numbered sources it cites", () => {
  const full = work(1);
  full.work = { ...full.work, authors: [{ name: "Aliyev A." }] as typeof full.work.authors, venue: "Jurnal", doi: "10.1/x" };
  const data = search({ works: [full, work(2)], check: clean });
  const m = message({ content: "## Xulosa\n\n**Muhim** gap [1].\n* band", tool: "search", tool_data: data });
  assert.equal(
    answerText(m),
    `Xulosa\n\nMuhim gap [1].\n- band\n\n${uz.chat.copySources}\n[1] Aliyev A. (2020). Work 1. Jurnal. https://doi.org/10.1/x`,
  );
  // nothing cited: every work the AI read; a plain answer has no list
  const uncited = answerText(message({ content: "a", tool: "search", tool_data: search({ summarized: 1 }) }));
  assert.ok(uncited.includes("[1] Work 1. 2020") && !uncited.includes("[2]"));
  assert.equal(answerText(message({ content: "Salom" })), "Salom");
  const doc = answerText(message({ content: "b [1]", tool: "documents", tool_data: documents({ check: clean }) }));
  assert.ok(doc.endsWith("[1] Hujjat, 1-bet"));
});
