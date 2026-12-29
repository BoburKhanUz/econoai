"use client";

import { useEffect, useRef, useState } from "react";

import { PageState, useRequireUser } from "@/components/AppShell";
import { ModelBadge, StreamingDots } from "@/components/ui/ai";
import {
  IconAlert,
  IconCalendar,
  IconCheck,
  IconChevronDown,
  IconCopy,
  IconDatabase,
  IconSearch,
  IconSparkle,
} from "@/components/ui/icons";
import { Menu } from "@/components/ui/Menu";
import { PromptBox } from "@/components/ui/PromptBox";
import { ToolPage } from "@/components/ui/ToolPage";
import { useSavedWorks } from "@/components/useSavedWorks";
import { WorkCard } from "@/components/WorkCard";
import { uz } from "@/i18n/uz";
import { api, ApiError, type BuiltQuery, type SearchResult, type SourceInfo, type SourceName } from "@/lib/api";
import { MAX_SEARCH, yearProblem, yearText } from "@/lib/searchForm";
import { sourceProblems } from "@/lib/works";

const t = uz.search;
const nameOf = (s: SourceName) => t.sourceNames[s] ?? s;

function YearMenu({ from, to, onChange }: { from: string; to: string; onChange: (from: string, to: string) => void }) {
  const last = (n: number) => onChange(String(new Date().getFullYear() - n + 1), "");
  return (
    <Menu
      className="bar-menu"
      testId="year-menu"
      trigger={
        <>
          <IconCalendar size={16} />
          {yearText(from, to, { from: t.yearFromText, to: t.yearToText }) ?? t.year}
          <IconChevronDown size={14} />
        </>
      }
    >
      <button type="button" onClick={() => onChange("", "")}>
        {t.yearAll}
      </button>
      {[5, 10].map((n) => (
        <button key={n} type="button" onClick={() => last(n)}>
          {t.yearLast(n)}
        </button>
      ))}
      <div className="menu-fields">
        <label>
          {t.yearFrom}
          <input type="number" inputMode="numeric" value={from} onChange={(e) => onChange(e.target.value, to)} />
        </label>
        <label>
          {t.yearTo}
          <input type="number" inputMode="numeric" value={to} onChange={(e) => onChange(from, e.target.value)} />
        </label>
      </div>
    </Menu>
  );
}

function SourcesMenu({
  sources,
  off,
  onToggle,
  limit,
  onLimit,
}: {
  sources: SourceInfo[];
  /** databases the user left out */
  off: SourceName[];
  onToggle: (s: SourceName) => void;
  limit: number;
  onLimit: (n: number) => void;
}) {
  const chosen = sources.filter((s) => s.status === "configured" && !off.includes(s.source)).length;
  return (
    <Menu
      className="bar-menu"
      testId="sources-menu"
      trigger={
        <>
          <IconDatabase size={16} />
          {off.length ? t.sourcesChosen(chosen) : t.sources}
          <IconChevronDown size={14} />
        </>
      }
    >
      <ul className="menu-checks">
        {sources.map((s) => (
          <li key={s.source}>
            <label>
              <input
                type="checkbox"
                checked={s.status === "configured" && !off.includes(s.source)}
                disabled={s.status !== "configured"}
                onChange={() => onToggle(s.source)}
              />
              <span>{nameOf(s.source)}</span>
              {s.status !== "configured" && <span className="menu-state">{t.sourceStates[s.status] ?? s.status}</span>}
            </label>
          </li>
        ))}
      </ul>
      <div className="menu-fields">
        <label>
          {t.limit}
          <select value={limit} onChange={(e) => onLimit(Number(e.target.value))}>
            {[5, 10, 20].map((n) => (
              <option key={n} value={n}>
                {t.limitOption(n)}
              </option>
            ))}
          </select>
        </label>
      </div>
    </Menu>
  );
}

/** Search words the AI made from a question: to search with, or to copy into Scopus. */
function BuiltBlock({ built, used, onUse }: { built: BuiltQuery; used: boolean; onUse: () => void }) {
  const [copied, setCopied] = useState(false);
  return (
    <details className="built-query" open={!used} data-testid="built">
      <summary>
        <IconSparkle size={16} />
        {t.builderTitle}
        <IconChevronDown size={14} />
      </summary>
      <code className="built-text">{built.search_text}</code>
      <p className="built-note">
        {t.concepts}: {built.concepts.map((c) => `${c.name} (${c.synonyms_en.join(", ")})`).join("; ")}
      </p>
      <button type="button" onClick={onUse}>
        <IconSearch size={16} />
        {t.useQuery}
      </button>
      <details>
        <summary>
          {t.scopusQuery}
          <IconChevronDown size={14} />
        </summary>
        <p className="built-note">{t.scopusNote}</p>
        <code className="built-text" data-testid="scopus-query">
          {built.scopus_query}
        </code>
        <button
          type="button"
          className="ghost"
          onClick={() => void navigator.clipboard?.writeText(built.scopus_query).then(() => setCopied(true))}
        >
          {copied ? <IconCheck size={16} /> : <IconCopy size={16} />}
          {copied ? t.copied : t.copy}
        </button>
      </details>
      <p className="built-note">
        {t.llmUsed(built.llm.provider, built.llm.model)} <ModelBadge locality={built.llm.locality} />
      </p>
    </details>
  );
}

/** How many works were found; opens to what each database answered. A database that failed is named without a click. */
function ResultLine({ result }: { result: SearchResult }) {
  const { sources, works } = result;
  const asked = sources.filter((s) => s.status !== "not_configured");
  const answered = asked.filter((s) => s.status === "ok").length;
  const problems = sourceProblems(sources);
  return (
    <>
      <details className="source-report" data-testid="source-report">
        <summary>
          {problems.length ? <IconAlert size={17} className="icon warn" /> : <IconCheck size={17} className="icon ok" />}
          <span>{works.length ? t.found(works.length) : t.noResults}</span>
          <IconChevronDown size={14} />
        </summary>
        <p>{answered === asked.length ? t.allAnswered(asked.length) : t.someAnswered(answered, asked.length)}</p>
        <ul aria-label={t.sourcesTitle} data-testid="source-notes">
          {sources.map((s) => (
            <li key={s.source} title={s.detail ?? undefined} data-testid={`source-${s.source}`}>
              {nameOf(s.source)}: {t.sourceStates[s.status] ?? s.status}
              {s.status === "ok" && ` (${s.returned}${s.stale ? `, ${t.staleCache}` : s.cached ? `, ${t.cached}` : ""})`}
              {s.status === "ok" && s.total !== null && ` · ${t.totalAt(s.total)}`}
              {s.status === "not_configured" && s.detail && ` — ${s.detail}`}
            </li>
          ))}
        </ul>
      </details>
      {problems.length > 0 && (
        <p className="source-warning" role="status" data-testid="source-problems">
          {t.sourceProblems}{" "}
          {/* The reason of a stale copy is Uzbek; the technical detail of a failed request stays in the tooltip. */}
          {problems.map((s, i) => (
            <span key={s.source} title={s.detail ?? undefined}>
              {i > 0 && "; "}
              {nameOf(s.source)} — {s.stale ? (s.detail ?? t.staleCache) : (t.sourceStates[s.status] ?? s.status)}
            </span>
          ))}
        </p>
      )}
    </>
  );
}

export function SearchApp() {
  const { user, failed } = useRequireUser();
  const [sources, setSources] = useState<SourceInfo[]>([]);
  const [off, setOff] = useState<SourceName[]>([]);
  const [text, setText] = useState("");
  const [yearFrom, setYearFrom] = useState("");
  const [yearTo, setYearTo] = useState("");
  const [limit, setLimit] = useState(10);
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<SearchResult | null>(null);
  const [error, setError] = useState<string | null>(null);

  const [building, setBuilding] = useState(false);
  const [built, setBuilt] = useState<BuiltQuery | null>(null);
  const [builtUsed, setBuiltUsed] = useState(false);
  const fieldRef = useRef<HTMLTextAreaElement | null>(null);
  const saved = useSavedWorks(!!user);

  useEffect(() => {
    if (!user) return;
    api
      .searchSources()
      .then(setSources)
      .catch(() => setSources([]));
  }, [user]);

  async function runSearch(words = text, from = yearFrom) {
    const q = words.trim().replace(/\s+/g, " ");
    if (q.length < 2 || busy) return;
    const chosen = sources.filter((s) => s.status === "configured" && !off.includes(s.source)).map((s) => s.source);
    const years = yearProblem(from, yearTo);
    const problem = years
      ? t.yearProblems[years]
      : q.length > MAX_SEARCH
        ? t.tooLong
        : off.length && !chosen.length
          ? t.sourcesNone
          : null;
    setError(problem);
    if (problem) return;
    setBusy(true);
    window.scrollTo({ top: 0 });
    try {
      setResult(
        await api.search({
          text: q,
          limit,
          ...(from ? { year_from: Number(from) } : {}),
          ...(yearTo ? { year_to: Number(yearTo) } : {}),
          ...(off.length ? { sources: chosen } : {}),
        }),
      );
    } catch (e) {
      setError(e instanceof ApiError ? e.message : uz.chat.loadError);
    } finally {
      setBusy(false);
    }
  }

  function restart() {
    setResult(null);
    setBuilt(null);
    setError(null);
    setText("");
    fieldRef.current?.focus();
  }

  async function buildQuery() {
    window.scrollTo({ top: 0 });
    setBuilding(true);
    setError(null);
    setBuilt(null);
    try {
      setBuilt(await api.queryBuilder(text.trim()));
      setBuiltUsed(false);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : uz.chat.loadError);
    } finally {
      setBuilding(false);
    }
  }

  /** The AI's words go into the text field, where they can still be changed, and are searched with. */
  function searchBuilt(b: BuiltQuery) {
    const from = b.years_from ? String(b.years_from) : yearFrom;
    setText(b.search_text);
    setYearFrom(from);
    setBuiltUsed(true);
    void runSearch(b.search_text, from);
  }

  if (!user) return <PageState failed={failed} />;

  // The words stay in the field: a search is usually repeated with other years or one word changed.
  const composer = (
    <div className="search-box">
      <PromptBox
        value={text}
        onChange={setText}
        onSubmit={() => void runSearch()}
        placeholder={t.placeholder}
        label={t.fieldLabel}
        busy={busy}
        blocked={building || text.trim().length < 2}
        maxLength={1000}
        sendLabel={t.submit}
        fieldRef={fieldRef}
        testId="search-input"
        sendTestId="search-submit"
        tools={
          <>
            <YearMenu
              from={yearFrom}
              to={yearTo}
              onChange={(from, to) => {
                setYearFrom(from);
                setYearTo(to);
              }}
            />
            <SourcesMenu
              sources={sources}
              off={off}
              onToggle={(s) => setOff((l) => (l.includes(s) ? l.filter((x) => x !== s) : [...l, s]))}
              limit={limit}
              onLimit={setLimit}
            />
            {text.trim().length >= 3 && (
              <button
                type="button"
                className="ghost bar-ai"
                aria-label={t.builderSubmit}
                title={t.builderHint}
                disabled={building || busy}
                onClick={() => void buildQuery()}
                data-testid="builder-submit"
              >
                <IconSparkle size={16} />
                <span>{t.builderSubmit}</span>
              </button>
            )}
          </>
        }
      />
    </div>
  );
  const status = (
    <>
      {building && <StreamingDots label={t.builderWorking} />}
      {busy && <StreamingDots label={t.searching} />}
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      {built && <BuiltBlock key={built.search_text} built={built} used={builtUsed} onUse={() => searchBuilt(built)} />}
    </>
  );

  return (
    <ToolPage
      title={t.title}
      started={!!result}
      composer={composer}
      onRestart={restart}
      result={
        <>
          {status}
          {result && (
            <section className="search-results" aria-live="polite" aria-busy={busy}>
              <ResultLine result={result} />
              <div className="works">
                {result.works.map((w) => (
                  <WorkCard
                    key={`${w.work.provenance.source}:${w.work.source_id}`}
                    work={w.work}
                    sources={w.sources}
                    {...saved.cardProps(w.work)}
                  />
                ))}
              </div>
            </section>
          )}
        </>
      }
    >
      {!built && !building && !busy && (
        <ul className="chips" data-testid="search-examples">
          {t.examples.map((ex) => (
            <li key={ex}>
              <button
                type="button"
                className="chip-start"
                onClick={() => {
                  setText(ex);
                  fieldRef.current?.focus();
                }}
              >
                {ex}
              </button>
            </li>
          ))}
        </ul>
      )}
      {status}
    </ToolPage>
  );
}
