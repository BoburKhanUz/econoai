"use client";

import { useEffect, useId, useRef, useState } from "react";

import { IconClose, IconSearch } from "@/components/ui/icons";
import { RetryError } from "@/components/ui/RetryError";
import { uz } from "@/i18n/uz";
import { api, ApiError, type DatasetInfo, type ImfIndicator, type ImfIndicatorDetails, type ImfSearchResult } from "@/lib/api";
import {
  countriesProblem,
  IMF_DATASET_URL,
  IMF_TERMS_URL,
  imfImportBody,
  isImfQuery,
  MAX_IMF_COUNTRIES,
  MAX_IMF_INDICATORS,
  parseCountries,
  yearsProblem,
} from "@/lib/imf";

const t = uz.imf;
const SEARCH_DEBOUNCE_MS = 350;
const SEARCH_LIMIT = 20;

const errorText = (e: unknown) => (e instanceof ApiError ? e.message : uz.analysis.loadError);
const day = (iso: string | null | undefined) => (iso ? iso.slice(0, 10) : "");

type SearchState =
  | { status: "idle" }
  | { status: "loading"; key: string; last?: ImfSearchResult }
  | { status: "done"; key: string; result: ImfSearchResult }
  | { status: "error"; key: string; message: string };

type DetailsState = { status: "loading" } | { status: "done"; data: ImfIndicatorDetails } | { status: "error"; message: string };

/**
 * IMF World Economic Outlook import (ADR-021), laid out like the SIAT block: search → tick → «Import qilish».
 * Countries default to UZB; years are optional; IMF staff projections are left out unless the box is ticked.
 * Every list item is a real WEO codelist entry returned by the API; nothing is shown before the API answers.
 */
export function ImfImport({ onCreated }: { onCreated: (d: DatasetInfo) => void }) {
  const ids = useId();
  const [query, setQuery] = useState("");
  const [countriesText, setCountriesText] = useState("UZB");
  const [search, setSearch] = useState<SearchState>({ status: "idle" });
  const [searchRun, setSearchRun] = useState(0);
  const [picked, setPicked] = useState<ImfIndicator[]>([]);
  const [details, setDetails] = useState<Record<string, DetailsState>>({});
  const [yearFrom, setYearFrom] = useState("");
  const [yearTo, setYearTo] = useState("");
  const [projections, setProjections] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [imported, setImported] = useState<string | null>(null);
  const searchRef = useRef<HTMLInputElement | null>(null);
  const requested = useRef(new Set<string>());

  const q = query.trim();
  const countries = parseCountries(countriesText);
  const cProblem = countriesProblem(countries);
  const countriesKey = cProblem ? "" : countries.join(",");
  // The availability mark is for the first country (Uzbekistan by default).
  const markCountry = cProblem ? "UZB" : countries[0];
  const searchable = isImfQuery(q);
  const searchKey = `${q}|${markCountry}`;

  // Debounced search; a newer query aborts the older request, so results never arrive out of order.
  useEffect(() => {
    if (!searchable) return;
    const controller = new AbortController();
    const key = `${q}|${markCountry}`;
    const timer = window.setTimeout(() => {
      setSearch((s) => ({ status: "loading", key, last: s.status === "done" ? s.result : s.status === "loading" ? s.last : undefined }));
      api
        .imfSearch(q, markCountry, SEARCH_LIMIT, controller.signal)
        .then((result) => setSearch({ status: "done", key, result }))
        .catch((e) => {
          if (!controller.signal.aborted) setSearch({ status: "error", key, message: errorText(e) });
        });
    }, SEARCH_DEBOUNCE_MS);
    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [q, markCountry, searchable, searchRun]);

  // Per-country coverage of each picked indicator for the current countries (also warms the import cache).
  // Requests are not aborted: a key is asked once; a failed one is asked again on the next change.
  useEffect(() => {
    if (!countriesKey) return;
    const timer = window.setTimeout(() => {
      for (const p of picked) {
        const key = `${p.code}|${countriesKey}`;
        if (requested.current.has(key)) continue;
        requested.current.add(key);
        setDetails((m) => ({ ...m, [key]: { status: "loading" } }));
        api
          .imfIndicator(p.code, countriesKey.split(","))
          .then((data) => setDetails((m) => ({ ...m, [key]: { status: "done", data } })))
          .catch((e) => {
            requested.current.delete(key);
            setDetails((m) => ({ ...m, [key]: { status: "error", message: errorText(e) } }));
          });
      }
    }, SEARCH_DEBOUNCE_MS);
    return () => window.clearTimeout(timer);
  }, [picked, countriesKey]);

  function toggle(item: ImfIndicator, on: boolean) {
    setError(null);
    setImported(null);
    if (!on) {
      setPicked((p) => p.filter((x) => x.code !== item.code));
      return;
    }
    if (picked.length >= MAX_IMF_INDICATORS || picked.some((x) => x.code === item.code)) return;
    setPicked((p) => [...p, item]);
  }

  const yProblem = yearsProblem(yearFrom, yearTo);
  const canImport = picked.length > 0 && !busy && !cProblem && !yProblem;

  async function submit() {
    if (!picked.length) {
      setError(t.needIndicator);
      return;
    }
    if (!canImport) return;
    setBusy(true);
    setError(null);
    setImported(null);
    try {
      const ds = await api.importImf(imfImportBody(picked.map((p) => p.code), countries, yearFrom, yearTo, projections));
      setPicked([]);
      setQuery("");
      setImported(ds.title);
      onCreated(ds);
    } catch (e) {
      setError(errorText(e));
    } finally {
      setBusy(false);
    }
  }

  // While the user types (debounce) or a request runs, the previous results stay visible, marked as busy.
  const current = searchable && search.status !== "idle" ? search : null;
  const loading = searchable && (!current || current.key !== searchKey || current.status === "loading");
  const searchError = current?.status === "error" && current.key === searchKey ? current.message : null;
  const result = current?.status === "done" ? current.result : current?.status === "loading" ? current.last : undefined;
  const catalog = result?.catalog;
  const countriesError =
    cProblem === "empty" ? t.countriesEmpty : cProblem === "invalid" ? t.countriesInvalid : cProblem === "tooMany" ? t.countriesTooMany(MAX_IMF_COUNTRIES) : null;

  return (
    <form
      className="wb-form siat-form"
      onSubmit={(e) => {
        e.preventDefault();
        void submit();
      }}
      data-testid="imf-import"
    >
      {/* The title is the <summary> of the collapsible block around this form (AnalysisApp). */}
      <p className="muted small">{t.intro}</p>
      <div className="row">
        <label className="field">
          {t.countries}
          <input
            value={countriesText}
            onChange={(e) => setCountriesText(e.target.value)}
            placeholder={t.countriesHint}
            aria-invalid={cProblem !== null || undefined}
            disabled={busy}
            data-testid="imf-countries"
          />
        </label>
      </div>
      {countriesError && (
        <p className="error small" role="alert">
          {countriesError}
        </p>
      )}
      <label className="field" htmlFor={`${ids}-q`}>
        {t.searchLabel}
      </label>
      <div className="siat-search">
        <IconSearch size={16} aria-hidden="true" />
        <input
          id={`${ids}-q`}
          ref={searchRef}
          type="search"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          onKeyDown={(e) => {
            // Enter in the search box must not submit the import.
            if (e.key === "Enter") e.preventDefault();
          }}
          placeholder={t.searchPlaceholder}
          aria-describedby={`${ids}-hint`}
          autoComplete="off"
          maxLength={200}
          data-testid="imf-search"
        />
      </div>
      <p id={`${ids}-hint`} className="muted small">
        {t.searchHint}
      </p>
      <div className="chips" role="group" aria-label={t.suggestionsLabel} data-testid="imf-suggestions">
        {t.suggestions.map((s) => (
          <button
            key={s.label}
            type="button"
            className="chip"
            aria-pressed={q === s.query}
            onClick={() => {
              setQuery(s.query);
              searchRef.current?.focus();
            }}
          >
            {s.label}
          </button>
        ))}
      </div>

      {searchError && (
        <RetryError
          failure={{ message: searchError, retryable: true, partial: false }}
          onRetry={() => setSearchRun((n) => n + 1)}
          testId="imf-search-error"
        />
      )}
      {catalog?.stale && (
        <p className="warning" data-testid="imf-stale">
          {t.staleCatalog(day(catalog.retrieved_at))}
        </p>
      )}
      {!searchError && (loading || result) && (
        <div className="siat-results-wrap" aria-busy={loading}>
          <p className="muted small" role="status" data-testid="imf-found">
            {loading ? t.searching : result && (result.total ? t.found(result.total, result.items.length) : t.nothing)}
            {catalog && (
              <>
                {" · "}
                {t.catalog(catalog.count, day(catalog.retrieved_at))}
                {catalog.cached ? ` · ${uz.analysis.cached}` : ""}
              </>
            )}
          </p>
          {result && result.items.length > 0 && (
            <ul className="siat-results" aria-label={t.results} data-testid="imf-results">
              {result.items.map((item) => {
                const on = picked.some((p) => p.code === item.code);
                const full = !on && picked.length >= MAX_IMF_INDICATORS;
                return (
                  <li key={item.code} data-testid="imf-result" data-code={item.code} className={on ? "on" : undefined}>
                    <label className="check">
                      <input
                        type="checkbox"
                        checked={on}
                        disabled={full || busy}
                        onChange={(e) => toggle(item, e.target.checked)}
                        title={full ? t.max(MAX_IMF_INDICATORS) : undefined}
                      />
                      <span className="siat-name">{item.name}</span>
                    </label>
                    <span className="muted small siat-meta">
                      <code>{item.code}</code>
                      {item.available === true && ` · ${t.available(result.country)}`}
                      {item.available === false && ` · ${t.notAvailable(result.country)}`}
                    </span>
                  </li>
                );
              })}
            </ul>
          )}
        </div>
      )}

      {picked.length > 0 && (
        <div className="siat-picked-wrap">
          <p className="field">{t.picked(picked.length, MAX_IMF_INDICATORS)}</p>
          <ul className="siat-picked" data-testid="imf-picked">
            {picked.map((p) => {
              const d = countriesKey ? details[`${p.code}|${countriesKey}`] : undefined;
              return (
                <li key={p.code} data-code={p.code}>
                  <span>
                    <span>
                      <strong>{p.name}</strong> <code className="muted small">{p.code}</code>
                    </span>
                    <span className="muted small siat-tag-meta">
                      {d?.status === "done"
                        ? d.data.countries.map((c) => t.countryYears(c.iso3, c.first_year, c.last_year, c.latest_actual)).join(" · ")
                        : d?.status === "loading"
                          ? t.detailsLoading
                          : ""}
                    </span>
                    {d?.status === "error" && <span className="error small">{d.message}</span>}
                    {d?.status === "done" && d.data.stale && (
                      <span className="small siat-stale-note">{t.staleDetails(p.code, day(d.data.retrieved_at))}</span>
                    )}
                  </span>
                  <button
                    type="button"
                    className="icon-button"
                    onClick={() => toggle(p, false)}
                    aria-label={t.remove(p.name)}
                    title={t.remove(p.name)}
                    disabled={busy}
                  >
                    <IconClose size={14} />
                  </button>
                </li>
              );
            })}
          </ul>
          <div className="row">
            <label className="field narrow">
              {t.yearFrom}
              <input
                type="number"
                min={1980}
                max={2100}
                inputMode="numeric"
                value={yearFrom}
                onChange={(e) => setYearFrom(e.target.value)}
                aria-invalid={yProblem !== null || undefined}
                data-testid="imf-year-from"
              />
            </label>
            <label className="field narrow">
              {t.yearTo}
              <input
                type="number"
                min={1980}
                max={2100}
                inputMode="numeric"
                value={yearTo}
                onChange={(e) => setYearTo(e.target.value)}
                aria-invalid={yProblem !== null || undefined}
                data-testid="imf-year-to"
              />
            </label>
          </div>
          <p className="muted small">{t.yearsHint}</p>
          {yProblem && (
            <p className="error small" role="alert">
              {yProblem === "year" ? t.yearInvalid : t.yearOrder}
            </p>
          )}
          <label className="check">
            <input
              type="checkbox"
              checked={projections}
              onChange={(e) => setProjections(e.target.checked)}
              disabled={busy}
              aria-describedby={`${ids}-proj`}
              data-testid="imf-projections"
            />
            {t.projections}
          </label>
          <p id={`${ids}-proj`} className="muted small">
            {t.projectionsHint}
          </p>
        </div>
      )}

      <div className="row">
        <button type="submit" disabled={!canImport} data-testid="imf-import-submit">
          {busy ? t.importing : t.import(picked.length)}
        </button>
        {picked.length === 0 && !busy && <span className="muted small siat-next">{t.needIndicator}</span>}
      </div>
      {error && <RetryError failure={{ message: error, retryable: true, partial: false }} onRetry={() => void submit()} disabled={busy} testId="imf-error" />}
      {imported && (
        <p className="ok small" role="status" data-testid="imf-imported">
          {t.imported(imported)}
        </p>
      )}
      <p className="muted small siat-attribution" data-testid="imf-attribution">
        {t.attribution}: {t.publisher},{" "}
        <a href={IMF_DATASET_URL} target="_blank" rel="noreferrer noopener">
          {t.database}
        </a>{" "}
        ·{" "}
        <a href={IMF_TERMS_URL} target="_blank" rel="noreferrer noopener">
          {t.terms}
        </a>
      </p>
    </form>
  );
}
