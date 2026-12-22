"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";

import { CheckSummary } from "@/components/CheckSummary";
import { CitedText } from "@/components/research/CitedText";
import { RewriteNote } from "@/components/research/RewriteNote";
import { TrendChart } from "@/components/research/TrendChart";
import { workKey } from "@/components/SearchApp";
import { AiMark, Caret, ComputedLabel, ModelBadge, ModelLine, StreamingDots } from "@/components/ui/ai";
import { InputAids } from "@/components/ui/ExampleChips";
import { IconCheck, IconSparkle } from "@/components/ui/icons";
import { RetryError } from "@/components/ui/RetryError";
import { uz } from "@/i18n/uz";
import { api, type Locality, type ReviewCheck, type TopicTrend, type Work } from "@/lib/api";
import {
  streamTopics,
  type RewriteInfo,
  type TopicsBody,
  type TopicStage,
  type TopicsEvent,
} from "@/lib/researchStream";
import { failureFromError, failureFromEvent, type StreamFailure } from "@/lib/streamFailure";
import { submitOnModEnter } from "@/lib/submitShortcut";
import { topicTitles } from "@/lib/topicTitles";

const t = uz.research.topics;
const STAGES: TopicStage[] = ["query", "trend", "works", "write"];
const SRC_PREFIX = "topic-src-";
const CURRENT_YEAR = new Date().getFullYear();

type SaveState = "idle" | "saving" | "saved" | "failed";
type StageState = "done" | "active" | "pending" | "skipped" | "failed" | "not_run";

interface TopicsState {
  running: boolean;
  seen: TopicStage[];
  query: Extract<TopicsEvent, { type: "query" }> | null;
  trend: TopicTrend | null;
  sources: { n: number; work: Work }[];
  text: string;
  model: { provider: string; model: string; locality: Locality } | null;
  check: ReviewCheck | null;
  latencyMs: number | null;
  error: StreamFailure | null;
  finished: boolean;
  rewriting: boolean;
  rewrite: RewriteInfo | null;
}

const EMPTY: TopicsState = {
  running: false,
  seen: [],
  query: null,
  trend: null,
  sources: [],
  text: "",
  model: null,
  check: null,
  latencyMs: null,
  error: null,
  finished: false,
  rewriting: false,
  rewrite: null,
};

function reduce(s: TopicsState, e: TopicsEvent): TopicsState {
  switch (e.type) {
    case "stage":
      return { ...s, seen: s.seen.includes(e.stage) ? s.seen : [...s.seen, e.stage] };
    case "query":
      return { ...s, query: e };
    case "meta":
      return { ...s, trend: e.trend, sources: e.sources };
    case "start":
      return { ...s, model: { provider: e.provider, model: e.model, locality: e.locality } };
    case "delta":
      return { ...s, text: s.text + e.text };
    case "rewrite":
      return { ...s, text: "", rewriting: true };
    case "done":
      return {
        ...s,
        text: e.text,
        check: e.check,
        latencyMs: e.latency_ms,
        finished: true,
        running: false,
        rewriting: false,
        rewrite: e,
      };
    case "error":
      return { ...s, error: failureFromEvent(e.message, !!s.text), running: false };
    default:
      return s;
  }
}

function stageState(s: TopicsState, stage: TopicStage): StageState {
  const i = STAGES.indexOf(stage);
  const seenIdx = s.seen.map((x) => STAGES.indexOf(x));
  const latest = seenIdx.length ? Math.max(...seenIdx) : -1;
  if (s.seen.includes(stage)) {
    if (i < latest || s.finished) return "done";
    if (s.error) return "failed";
    return s.running ? "active" : "done";
  }
  if (i < latest) return "skipped";
  return s.running ? "pending" : "not_run";
}

const STAGE_ICON: Record<StageState, string> = { done: "✓", active: "…", pending: "○", skipped: "–", failed: "✗", not_run: "○" };

function Stages({ s }: { s: TopicsState }) {
  return (
    <ol className="stages" aria-label={t.stagesLabel} data-testid="stages">
      {STAGES.map((stage) => {
        const st = stageState(s, stage);
        return (
          <li key={stage} className={`stage stage-${st}`} aria-current={st === "active" ? "step" : undefined}>
            <span className="stage-icon" aria-hidden="true">
              {STAGE_ICON[st]}
            </span>
            <span>
              {t.stages[stage]} <span className="muted small">— {t.stageStates[st]}</span>
            </span>
          </li>
        );
      })}
    </ol>
  );
}

function CopyableQuery({ label, note, text, testId }: { label: string; note: string; text: string; testId: string }) {
  const [copied, setCopied] = useState(false);
  return (
    <div className="query-block">
      <p className="small">
        <strong>{label}</strong> — <span className="muted">{note}</span>
      </p>
      <div className="row">
        <code className="query" data-testid={testId}>
          {text}
        </code>
        <button
          type="button"
          className="secondary small-button"
          onClick={() => {
            void navigator.clipboard?.writeText(text).then(() => setCopied(true));
          }}
        >
          {copied ? t.copied : t.copy}
        </button>
      </div>
    </div>
  );
}

const utc = (iso: string) => {
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? iso : `${d.toISOString().slice(0, 16).replace("T", " ")} UTC`;
};

function TrendCard({ trend }: { trend: TopicTrend }) {
  const ys = trend.years;
  const g = trend.growth;
  const p = trend.provenance;
  return (
    <section className="subcard" aria-labelledby="trend-title" data-testid="trend-card">
      <ComputedLabel>{uz.search.sourceNames[p.source] ?? p.source}</ComputedLabel>
      <h3 id="trend-title">{t.trendTitle}</h3>
      {ys.length > 0 && <p className="muted small">{t.trendTotal(trend.total, ys[0].year, ys[ys.length - 1].year)}</p>}
      <TrendChart years={ys} />
      <p className="small" data-testid="growth">
        <strong>{t.growthLabel}:</strong>{" "}
        {g ? (
          <>
            {t.growth(g.from_year, g.to_year, g.from_count, g.to_count, `${g.change_pct > 0 ? "+" : ""}${g.change_pct.toFixed(1)}`)}{" "}
            <span className="muted">({t.growthNote})</span>
          </>
        ) : (
          <span className="muted">{t.noGrowth}</span>
        )}
      </p>
      <p className="muted small" data-testid="trend-provenance">
        {t.provenance}: {uz.search.sourceNames[p.source] ?? p.source} · {t.retrieved} {utc(p.retrieved_at)}
        {p.cached ? ` · ${t.cached}` : ""}
        {p.request_url && (
          <>
            {" · "}
            <a href={p.request_url} target="_blank" rel="noreferrer noopener">
              {t.requestUrl}
            </a>
          </>
        )}
      </p>
    </section>
  );
}

function SourceItem({
  n,
  work,
  cited,
  saveState,
  onSave,
}: {
  n: number;
  work: Work;
  cited: boolean;
  saveState: SaveState;
  onSave: () => void;
}) {
  const link = work.doi ? `https://doi.org/${work.doi}` : work.url;
  const authors = work.authors.slice(0, 3).map((a) => a.name).join(", ") + (work.authors.length > 3 ? ` ${t.etAl}` : "");
  return (
    <li id={`${SRC_PREFIX}${n}`} className={cited ? "cited" : undefined} data-testid="topic-source">
      <div>
        <span className="src-n">[{n}]</span>{" "}
        {link ? (
          <a href={link} target="_blank" rel="noreferrer noopener">
            {work.title}
          </a>
        ) : (
          work.title
        )}
      </div>
      <div className="muted small">{[authors, work.year, work.venue].filter(Boolean).join(" · ")}</div>
      <div className="work-meta">
        {work.doi ? (
          <a className="small" href={`https://doi.org/${work.doi}`} target="_blank" rel="noreferrer noopener">
            doi:{work.doi}
          </a>
        ) : (
          <span className="muted small">{t.noDoi}</span>
        )}
        {work.cited_by !== null && <span className="muted small">{t.citedBy(work.cited_by)}</span>}
        {cited && <span className="badge badge-source">{t.citedInText}</span>}
        {saveState === "saved" ? (
          <span className="badge badge-ok" data-testid="saved">
            <IconCheck size={12} />
            {t.saved}
          </span>
        ) : (
          <button type="button" className="secondary small-button" onClick={onSave} disabled={saveState === "saving"} data-testid="save-work">
            {saveState === "saving" ? t.saving : saveState === "failed" ? `${t.saveFailed} — ${t.save}` : t.save}
          </button>
        )}
      </div>
    </li>
  );
}

/** UX-1: the «## n. Mavzu» topics of a finished proposal, each handed to the methodology tab with one click. */
function NextStep({ titles, onUse }: { titles: string[]; onUse: (title: string) => void }) {
  return (
    <div className="topic-next" data-testid="topic-next">
      <h3 className="subhead">{t.nextTitle}</h3>
      <p className="muted small">{t.nextIntro}</p>
      <ul>
        {titles.map((title) => (
          <li key={title}>
            <span>{title}</span>
            <button
              type="button"
              className="secondary small-button"
              onClick={() => onUse(title)}
              aria-label={t.toMethodologyLabel(title)}
              data-testid="topic-to-methodology"
            >
              {t.toMethodology}
            </button>
          </li>
        ))}
      </ul>
    </div>
  );
}

export function TopicsTab({ onUseTopic }: { onUseTopic?: (title: string) => void }) {
  const [area, setArea] = useState("");
  const areaRef = useRef<HTMLTextAreaElement | null>(null);
  /** Area of the last run (offered to the methodology tab when the text has no «## n.» topic headings). */
  const [ranArea, setRanArea] = useState("");
  const [yearFrom, setYearFrom] = useState("");
  const [keywords, setKeywords] = useState("");
  const [s, setS] = useState<TopicsState>(EMPTY);
  const [saveStates, setSaveStates] = useState<Record<string, SaveState>>({});
  const abort = useRef<AbortController | null>(null);
  /** Request of the last run, resent unchanged by «Qayta urinish». */
  const lastBody = useRef<TopicsBody | null>(null);

  useEffect(() => {
    api
      .library("apa")
      .then((lib) =>
        setSaveStates(Object.fromEntries(lib.items.filter((i) => i.doi).map((i) => [`doi:${i.doi}`, "saved" as const]))),
      )
      .catch(() => undefined);
    return () => abort.current?.abort();
  }, []);

  const year = yearFrom.trim() ? Number(yearFrom) : null;
  const yearBad = year !== null && (!Number.isInteger(year) || year < 1950 || year > CURRENT_YEAR);
  const canRun = area.trim().length >= 3 && !yearBad && !s.running;

  async function run(retry = false) {
    const body: TopicsBody | null = retry
      ? lastBody.current
      : {
          area: area.trim(),
          ...(year !== null ? { year_from: year } : {}),
          ...(keywords.trim() ? { search_text: keywords.trim() } : {}),
        };
    if (!body) return;
    lastBody.current = body;
    setRanArea(body.area);
    abort.current?.abort();
    const ctrl = new AbortController();
    abort.current = ctrl;
    setS({ ...EMPTY, running: true });
    try {
      await streamTopics(body, (e) => setS((x) => reduce(x, e)), ctrl.signal);
    } catch (e) {
      const aborted = ctrl.signal.aborted;
      setS((x) => ({
        ...x,
        error: failureFromError(e, {
          aborted,
          partial: !!x.text,
          stopped: uz.research.stopped,
          fallback: uz.research.loadError,
        }),
      }));
    } finally {
      setS((x) => ({ ...x, running: false }));
    }
  }

  async function save(work: Work) {
    const key = workKey(work);
    setSaveStates((m) => ({ ...m, [key]: "saving" }));
    try {
      await api.saveWork(work);
      setSaveStates((m) => ({ ...m, [key]: "saved" }));
    } catch {
      setSaveStates((m) => ({ ...m, [key]: "failed" }));
    }
  }

  const started = s.running || s.seen.length > 0 || s.error || s.query;
  // Topics from the final (checked) text only; without parsable headings the area itself is offered.
  const titles = s.finished && s.text ? topicTitles(s.text) : [];
  const nextTitles = titles.length > 0 ? titles : s.finished && s.text && ranArea ? [ranArea] : [];
  const cited = new Set(s.check?.cited ?? []);
  const labels = { invalidMarker: t.invalidMarker, unverifiedNumber: t.unverifiedNumber, citeTitle: t.citeTitle };

  return (
    <div className="tab-body">
      <section className="card" aria-labelledby="topics-title">
        <h2 id="topics-title">{t.title}</h2>
        <p className="muted small">{t.intro}</p>
        <form
          className="tool-form"
          onSubmit={(e) => {
            e.preventDefault();
            if (canRun) void run();
          }}
        >
          <label className="field">
            {t.area}
            <textarea
              ref={areaRef}
              value={area}
              onChange={(e) => setArea(e.target.value)}
              onKeyDown={submitOnModEnter}
              placeholder={t.areaPlaceholder}
              rows={2}
              minLength={3}
              maxLength={500}
              required
              aria-describedby="topic-area-hint"
              data-testid="topic-area"
            />
          </label>
          <InputAids
            hintId="topic-area-hint"
            examples={t.examples}
            disabled={s.running}
            onPick={(text) => {
              setArea(text);
              areaRef.current?.focus();
            }}
            testId="topic-examples"
          />
          <div className="row form-row">
            <label className="field narrow">
              {t.yearFrom}
              <input
                type="number"
                min={1950}
                max={CURRENT_YEAR}
                value={yearFrom}
                onChange={(e) => setYearFrom(e.target.value)}
                placeholder={String(CURRENT_YEAR - 10)}
                aria-describedby="topic-year-hint"
                aria-invalid={yearBad || undefined}
                data-testid="topic-year"
              />
              <span id="topic-year-hint" className="small">
                {yearBad ? t.yearInvalid(CURRENT_YEAR) : t.yearFromHint}
              </span>
            </label>
            <label className="field grow">
              {t.keywords}
              <input
                value={keywords}
                onChange={(e) => setKeywords(e.target.value)}
                maxLength={200}
                lang="en"
                aria-describedby="topic-kw-hint"
                data-testid="topic-keywords"
              />
              <span id="topic-kw-hint" className="small">
                {t.keywordsHint}
              </span>
            </label>
          </div>
          <div className="row">
            {s.running ? (
              <button type="button" className="secondary" onClick={() => abort.current?.abort()} data-testid="topic-stop">
                {uz.research.stop}
              </button>
            ) : (
              <button type="submit" className="ai-action" disabled={!canRun} data-testid="topic-run">
                <IconSparkle size={15} />
                {t.submit}
              </button>
            )}
            {!s.running && area.trim().length < 3 && <span className="muted small">{t.areaNeed}</span>}
          </div>
        </form>

        {started && <Stages s={s} />}
        {s.error && (
          <RetryError failure={s.error} onRetry={() => void run(true)} disabled={s.running} testId="topic-error" />
        )}

        {s.query && (
          <div className="built" data-testid="topic-query">
            <h3 className="subhead">{t.queryTitle}</h3>
            <CopyableQuery label={t.searchText} note={t.queryNote} text={s.query.search_text} testId="topic-search-text" />
            {s.query.scopus_query && (
              <CopyableQuery label={t.scopusQuery} note={t.scopusNote} text={s.query.scopus_query} testId="topic-scopus-query" />
            )}
            <p className="muted small">
              {t.periodFrom(s.query.year_from)} ·{" "}
              {s.query.llm ? (
                <>
                  {t.queryByLlm(s.query.llm.provider, s.query.llm.model)}{" "}
                  <ModelBadge locality={s.query.llm.locality} />
                </>
              ) : (
                t.queryByUser
              )}
            </p>
          </div>
        )}
      </section>

      {s.trend && <TrendCard trend={s.trend} />}

      {(s.text || (s.running && s.sources.length > 0) || s.check) && (
        <section className="card ai-card" aria-labelledby="proposal-title" aria-busy={s.running} data-testid="topic-proposal">
          <header className="ai-head">
            <AiMark size="md" />
            <h2 id="proposal-title">{t.proposalTitle}</h2>
            {s.running && s.text && <StreamingDots />}
          </header>
          {s.model && (
            <ModelLine locality={s.model.locality} text={uz.research.modelUsed(s.model.provider, s.model.model)}>
              {s.latencyMs !== null && <span>{t.latency((s.latencyMs / 1000).toFixed(1))}</span>}
            </ModelLine>
          )}
          {s.text ? (
            <div className="interpretation">
              <CitedText
                text={s.text}
                nSources={s.sources.length}
                prefix={SRC_PREFIX}
                unverified={s.check?.numbers.unverified ?? []}
                labels={labels}
              />
              {s.running && <Caret />}
            </div>
          ) : (
            s.running && <StreamingDots label={s.rewriting ? uz.research.rewriting : t.writing} />
          )}
          {s.rewriting && s.text && <p className="muted small">{uz.research.rewriting}</p>}
          {s.error?.partial && !s.running && (
            <p className="warning" role="status" data-testid="partial-mark">
              {uz.stream.partialMark}
            </p>
          )}
          <RewriteNote info={s.rewrite} />
          {s.check && <CheckSummary check={s.check} texts={t} />}
          <p className="muted small">{t.aiDisclaimer}</p>
          {onUseTopic && nextTitles.length > 0 && !s.running && <NextStep titles={nextTitles} onUse={onUseTopic} />}
        </section>
      )}

      {s.sources.length > 0 && (
        <section className="card" aria-labelledby="topic-sources-title">
          <h2 id="topic-sources-title">{t.sourcesTitle(s.sources.length)}</h2>
          <p className="muted small">
            {t.sourcesIntro}{" "}
            <Link href="/reports" className="small">
              {t.libraryLink}
            </Link>
          </p>
          <ol className="topic-sources" data-testid="topic-sources">
            {s.sources.map(({ n, work }) => (
              <SourceItem
                key={n}
                n={n}
                work={work}
                cited={cited.has(n)}
                saveState={saveStates[workKey(work)] ?? "idle"}
                onSave={() => void save(work)}
              />
            ))}
          </ol>
        </section>
      )}

      {s.running && !s.trend && !s.error && <p className="muted">{t.waiting}</p>}
    </div>
  );
}
