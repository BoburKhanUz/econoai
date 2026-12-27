"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { AppNav, PageState, useRequireUser } from "@/components/AppNav";
import { AiMark, ModelBadge, StreamingDots } from "@/components/ui/ai";
import { IconSearch, IconSparkle } from "@/components/ui/icons";
import { useSavedWorks } from "@/components/useSavedWorks";
import { WorkCard } from "@/components/WorkCard";
import { uz } from "@/i18n/uz";
import { api, ApiError, type BuiltQuery, type SearchResult, type SourceInfo } from "@/lib/api";

const t = uz.search;

function stateClass(status: string): string {
  if (status === "ok" || status === "configured") return "ok";
  if (status === "not_configured") return "idle";
  return "error";
}

export function SearchApp() {
  const { user, failed } = useRequireUser();
  const [sources, setSources] = useState<SourceInfo[]>([]);
  const [text, setText] = useState("");
  const [yearFrom, setYearFrom] = useState("");
  const [yearTo, setYearTo] = useState("");
  const [limit, setLimit] = useState(10);
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<SearchResult | null>(null);
  const [error, setError] = useState<string | null>(null);

  const [question, setQuestion] = useState("");
  const [building, setBuilding] = useState(false);
  const [built, setBuilt] = useState<BuiltQuery | null>(null);
  const [builderError, setBuilderError] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);
  const saved = useSavedWorks(!!user);

  useEffect(() => {
    if (!user) return;
    api.searchSources().then(setSources).catch(() => setSources([]));
  }, [user]);

  async function runSearch(q = text, from = yearFrom) {
    if (q.trim().length < 2) return;
    setBusy(true);
    setError(null);
    try {
      setResult(
        await api.search({
          text: q.trim(),
          limit,
          ...(from ? { year_from: Number(from) } : {}),
          ...(yearTo ? { year_to: Number(yearTo) } : {}),
        }),
      );
    } catch (e) {
      setError(e instanceof ApiError ? e.message : uz.chat.loadError);
    } finally {
      setBusy(false);
    }
  }

  async function buildQuery() {
    setBuilding(true);
    setBuilderError(null);
    setBuilt(null);
    try {
      setBuilt(await api.queryBuilder(question.trim()));
    } catch (e) {
      setBuilderError(e instanceof ApiError ? e.message : uz.chat.loadError);
    } finally {
      setBuilding(false);
    }
  }

  if (!user) return <PageState failed={failed} />;

  return (
    <>
      <AppNav user={user} />
      <main className="container wide">
        <header className="page-header">
          <p className="eyebrow">
            <span className="module-letter">A</span>
            {uz.shell.moduleA}
          </p>
          <h1>{t.title}</h1>
          <p className="muted">{t.intro}</p>
        </header>

        <section className="card">
          <h2 className="ai-head">
            <AiMark />
            {t.builderTitle}
          </h2>
          <p className="muted small">{t.builderIntro}</p>
          <form
            className="row"
            onSubmit={(e) => {
              e.preventDefault();
              void buildQuery();
            }}
          >
            <textarea
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              placeholder={t.builderPlaceholder}
              aria-label={t.builderTitle}
              rows={2}
              maxLength={1000}
              data-testid="builder-input"
            />
            <button type="submit" className="ai-action" disabled={building || question.trim().length < 3}>
              <IconSparkle size={15} />
              {t.builderSubmit}
            </button>
          </form>
          {building && <StreamingDots label={t.builderWorking} />}
          {builderError && (
            <p className="error" role="alert">
              {builderError}
            </p>
          )}
          {built && (
            <div className="built" data-testid="built">
              <p className="small">
                <strong>{t.concepts}:</strong>{" "}
                {built.concepts.map((c) => `${c.name} (${c.synonyms_en.join(", ")})`).join("; ")}
              </p>
              <div className="row">
                <code className="query">{built.search_text}</code>
                <button
                  type="button"
                  onClick={() => {
                    setText(built.search_text);
                    const from = built.years_from ? String(built.years_from) : yearFrom;
                    setYearFrom(from);
                    void runSearch(built.search_text, from);
                  }}
                >
                  {t.useQuery}
                </button>
              </div>
              <p className="small">
                <strong>{t.scopusQuery}</strong> — <span className="muted">{t.scopusNote}</span>
              </p>
              <div className="row">
                <code className="query" data-testid="scopus-query">
                  {built.scopus_query}
                </code>
                <button
                  type="button"
                  className="secondary"
                  onClick={() => {
                    void navigator.clipboard?.writeText(built.scopus_query).then(() => setCopied(true));
                  }}
                >
                  {copied ? t.copied : t.copy}
                </button>
              </div>
              <p className="muted small">
                {t.llmUsed(built.llm.provider, built.llm.model)}{" "}
                <ModelBadge locality={built.llm.locality} />
              </p>
            </div>
          )}
        </section>

        <section className="card">
          <form
            className="search-form"
            onSubmit={(e) => {
              e.preventDefault();
              void runSearch();
            }}
          >
            <input
              value={text}
              onChange={(e) => setText(e.target.value)}
              placeholder={t.placeholder}
              aria-label={t.title}
              maxLength={500}
              data-testid="search-input"
            />
            <label>
              {t.yearFrom}
              <input type="number" min={1900} max={2100} value={yearFrom} onChange={(e) => setYearFrom(e.target.value)} />
            </label>
            <label>
              {t.yearTo}
              <input type="number" min={1900} max={2100} value={yearTo} onChange={(e) => setYearTo(e.target.value)} />
            </label>
            <label>
              {t.limit}
              <select value={limit} onChange={(e) => setLimit(Number(e.target.value))}>
                {[5, 10, 20].map((n) => (
                  <option key={n} value={n}>
                    {n}
                  </option>
                ))}
              </select>
            </label>
            <button type="submit" disabled={busy || text.trim().length < 2} data-testid="search-submit">
              <IconSearch size={16} />
              {busy ? t.searching : t.submit}
            </button>
          </form>
          <div className="source-row" aria-label={t.sourcesTitle}>
            {(result?.sources ?? sources).map((s) => (
              <span key={s.source} className="source-chip" title={s.detail ?? undefined} data-testid={`source-${s.source}`}>
                <span className={`dot dot-${stateClass(s.status)}`} aria-hidden="true" /> {t.sourceNames[s.source]}:{" "}
                {t.sourceStates[s.status] ?? s.status}
                {"returned" in s && s.status === "ok" && ` (${s.returned}${s.stale ? `, ${t.staleCache}` : s.cached ? `, ${t.cached}` : ""})`}
              </span>
            ))}
          </div>
          {result && (
            // Uzbek reasons (stale cache, source not configured) visible without a hover tooltip; the technical
            // detail of a failed request (HTTP code, exception name) stays in the chip's tooltip.
            <ul className="source-notes muted small" data-testid="source-notes">
              {result.sources
                .filter((s) => s.detail && (s.stale || s.status === "not_configured"))
                .map((s) => (
                  <li key={s.source}>
                    <strong>{t.sourceNames[s.source] ?? s.source}:</strong> {s.detail}
                  </li>
                ))}
              {result.sources
                .filter((s) => s.status === "ok" && s.total !== null)
                .map((s) => (
                  <li key={`${s.source}-total`}>
                    {t.sourceNames[s.source] ?? s.source}: {t.totalAt(s.total ?? 0)}
                  </li>
                ))}
            </ul>
          )}
        </section>

        {error && (
          <p className="error" role="alert">
            {error}
          </p>
        )}
        {result && (
          <section aria-live="polite">
            <p className="muted results-head">
              <span>{result.works.length ? t.found(result.works.length) : t.noResults}</span>
              <Link href="/reports" className="small">
                {t.libraryLink}
              </Link>
            </p>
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
      </main>
    </>
  );
}
