"use client";

import { useEffect, useId, useRef, useState } from "react";

import { IconClose, IconSearch, IconUpload } from "@/components/ui/icons";
import { RetryError } from "@/components/ui/RetryError";
import { uz } from "@/i18n/uz";
import {
  api,
  ApiError,
  type DatasetInfo,
  type SiatIndicator,
  type SiatIndicatorDetails,
  type SiatSearchResult,
} from "@/lib/api";
import {
  CC_BY_4_URL,
  DEFAULT_FILTERS,
  filtersProblem,
  frequencyConflict,
  isSiatQuery,
  MAX_SIAT_INDICATORS,
  periodYear,
  REPUBLIC,
  SIAT_PORTAL_URL,
  siatImportBody,
  type SiatFilters,
} from "@/lib/siat";

const t = uz.analysis;
const INDICATORS = Object.keys(t.indicators);
const MAX_INDICATORS = 5;

export function UploadDataset({ onCreated }: { onCreated: (d: DatasetInfo) => void }) {
  const [confidential, setConfidential] = useState(false);
  const [longFormat, setLongFormat] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const fileRef = useRef<HTMLInputElement | null>(null);

  async function upload(file: File) {
    setUploading(true);
    setError(null);
    try {
      onCreated(await api.uploadDataset(file, confidential, longFormat));
    } catch (e) {
      setError(e instanceof ApiError ? e.message : t.loadError);
    } finally {
      setUploading(false);
      if (fileRef.current) fileRef.current.value = "";
    }
  }

  return (
    <div>
      <div className="row upload-row">
        <label className="button file-button">
          <IconUpload size={16} />
          {uploading ? t.uploading : t.upload}
          <input
            ref={fileRef}
            type="file"
            accept=".csv,.tsv,.txt,.xlsx,text/csv,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            disabled={uploading}
            onChange={(e) => {
              const file = e.target.files?.[0];
              if (file) void upload(file);
            }}
            data-testid="dataset-upload"
          />
        </label>
        <label className="check">
          <input type="checkbox" checked={confidential} onChange={(e) => setConfidential(e.target.checked)} />
          {t.confidentialUpload}
        </label>
        <label className="check">
          <input
            type="checkbox"
            checked={longFormat}
            onChange={(e) => setLongFormat(e.target.checked)}
            disabled={uploading}
            aria-describedby="long-format-hint"
            data-testid="dataset-long-format"
          />
          {t.longFormat}
        </label>
      </div>
      <p id="long-format-hint" className="muted small">
        {t.longFormatHint}
      </p>
      {error && (
        <p className="error" role="alert" data-testid="upload-error">
          {error}
        </p>
      )}
    </div>
  );
}

export function WorldBankImport({ onCreated }: { onCreated: (d: DatasetInfo) => void }) {
  const [picked, setPicked] = useState<string[]>(["FP.CPI.TOTL.ZG"]);
  const [custom, setCustom] = useState("");
  const [countries, setCountries] = useState("UZB");
  const [from, setFrom] = useState(2000);
  const [to, setTo] = useState(2024);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit() {
    const indicators = [...picked, ...custom.split(/[\s,;]+/).filter(Boolean).map((c) => c.toUpperCase())];
    if (!indicators.length) {
      setError(t.wbNeedIndicator);
      return;
    }
    setBusy(true);
    setError(null);
    try {
      onCreated(
        await api.importWorldBank({
          indicators: [...new Set(indicators)],
          countries: countries.split(/[\s,;]+/).filter(Boolean).map((c) => c.toUpperCase()),
          year_from: from,
          year_to: to,
        }),
      );
    } catch (e) {
      setError(e instanceof ApiError ? e.message : t.loadError);
    } finally {
      setBusy(false);
    }
  }

  return (
    <form
      className="wb-form"
      onSubmit={(e) => {
        e.preventDefault();
        void submit();
      }}
    >
      {/* The title is the <summary> of the collapsible block around this form (AnalysisApp). */}
      <p className="muted small">{t.wbIntro}</p>
      <fieldset className="checks">
        <legend>{t.wbIndicators}</legend>
        {INDICATORS.map((code) => (
          <label key={code} className="check">
            <input
              type="checkbox"
              checked={picked.includes(code)}
              disabled={!picked.includes(code) && picked.length >= MAX_INDICATORS}
              onChange={(e) => setPicked(e.target.checked ? [...picked, code] : picked.filter((c) => c !== code))}
            />
            <span>
              {t.indicators[code]} <code className="muted small">{code}</code>
            </span>
          </label>
        ))}
      </fieldset>
      <div className="row">
        <label className="field">
          {t.wbCustom}
          <input value={custom} onChange={(e) => setCustom(e.target.value)} placeholder={t.wbCustomHint} />
        </label>
        <label className="field">
          {t.wbCountries}
          <input value={countries} onChange={(e) => setCountries(e.target.value)} placeholder={t.wbCountriesHint} data-testid="wb-countries" />
        </label>
        <label className="field narrow">
          {t.wbFrom}
          <input type="number" min={1960} max={2100} value={from} onChange={(e) => setFrom(Number(e.target.value))} />
        </label>
        <label className="field narrow">
          {t.wbTo}
          <input type="number" min={1960} max={2100} value={to} onChange={(e) => setTo(Number(e.target.value))} />
        </label>
      </div>
      <div className="row">
        <button type="submit" disabled={busy} data-testid="wb-import">
          {busy ? t.wbImporting : t.wbImport}
        </button>
      </div>
      {error && (
        <p className="error" role="alert" data-testid="wb-error">
          {error}
        </p>
      )}
    </form>
  );
}

const SEARCH_DEBOUNCE_MS = 350;
const SEARCH_LIMIT = 20;

const errorText = (e: unknown) => (e instanceof ApiError ? e.message : t.loadError);
const day = (iso: string | null | undefined) => (iso ? iso.slice(0, 10) : "");

type SearchState =
  | { status: "idle" }
  | { status: "loading"; q: string; last?: SiatSearchResult }
  | { status: "done"; q: string; result: SiatSearchResult }
  | { status: "error"; q: string; message: string };

type DetailsState = { status: "loading" } | { status: "done"; data: SiatIndicatorDetails } | { status: "error"; message: string };

/** One line under an indicator tag: unit, period range and regions / categories (from the indicator card). */
function detailsLine(d: SiatIndicatorDetails): string {
  const regions = d.items.filter((i) => i.code !== REPUBLIC).length;
  return [
    d.unit,
    d.first_period && d.last_period ? `${d.first_period}–${d.last_period}` : null,
    d.territorial ? (regions ? t.siatRegionsCount(regions) : null) : t.siatCategoriesCount(d.items.length),
  ]
    .filter(Boolean)
    .join(" · ");
}

/**
 * SIAT import (ADR-019): search → tick → «Import qilish». Years and regions are optional and start at the server's
 * defaults (all available years, the 14 regions without the Republic row). Every list item is a real SIAT
 * catalogue entry returned by the API; nothing is shown before the API answers.
 */
export function SiatImport({ onCreated }: { onCreated: (d: DatasetInfo) => void }) {
  const ids = useId();
  const [query, setQuery] = useState("");
  const [search, setSearch] = useState<SearchState>({ status: "idle" });
  const [searchRun, setSearchRun] = useState(0);
  const [picked, setPicked] = useState<SiatIndicator[]>([]);
  const [details, setDetails] = useState<Record<number, DetailsState>>({});
  const [filters, setFilters] = useState<SiatFilters>(DEFAULT_FILTERS);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [imported, setImported] = useState<string | null>(null);
  const searchRef = useRef<HTMLInputElement | null>(null);

  const q = query.trim();
  const searchable = isSiatQuery(q);

  // Debounced search; a newer query aborts the older request, so results never arrive out of order.
  useEffect(() => {
    if (!searchable) return;
    const controller = new AbortController();
    const timer = window.setTimeout(() => {
      setSearch((s) => ({ status: "loading", q, last: s.status === "done" ? s.result : s.status === "loading" ? s.last : undefined }));
      api
        .siatSearch(q, SEARCH_LIMIT, controller.signal)
        .then((result) => setSearch({ status: "done", q, result }))
        .catch((e) => {
          if (!controller.signal.aborted) setSearch({ status: "error", q, message: errorText(e) });
        });
    }, SEARCH_DEBOUNCE_MS);
    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [q, searchable, searchRun]);

  function loadDetails(id: number) {
    setDetails((m) => ({ ...m, [id]: { status: "loading" } }));
    api
      .siatIndicator(id)
      .then((data) => setDetails((m) => ({ ...m, [id]: { status: "done", data } })))
      .catch((e) => setDetails((m) => ({ ...m, [id]: { status: "error", message: errorText(e) } })));
  }

  function toggle(item: SiatIndicator, on: boolean) {
    setError(null);
    setImported(null);
    if (!on) {
      setPicked((p) => p.filter((x) => x.id !== item.id));
      return;
    }
    if (picked.length >= MAX_SIAT_INDICATORS || picked.some((x) => x.id === item.id)) return;
    setPicked((p) => [...p, item]);
    // The indicator card (unit, years, regions) also warms the server cache that the import reads.
    const known = details[item.id];
    if (!known || known.status === "error") loadDetails(item.id);
  }

  const card = (id: number) => {
    const d = details[id];
    return d?.status === "done" ? d.data : null;
  };
  const conflict = frequencyConflict(picked.map((p) => card(p.id)?.frequency ?? p.frequency));
  const nonTerritorial = picked.map((p) => card(p.id)).find((d) => d && !d.territorial) ?? null;
  const first = picked.length ? card(picked[0].id) : null;
  const regionList = first?.territorial ? first.items : [];
  const regionCount = regionList.filter((i) => i.code !== REPUBLIC).length || null;
  // A classifier indicator has no regions: the region choice is not sent for it.
  const effective: SiatFilters = nonTerritorial ? { ...filters, regions: { kind: "default" } } : filters;
  const problem = filtersProblem(effective);
  const mixedClassifier = nonTerritorial !== null && picked.length > 1;
  const cards = picked.map((p) => card(p.id)).filter((d): d is SiatIndicatorDetails => d !== null);
  const firstYears = cards.map((d) => periodYear(d.first_period)).filter((y): y is number => y !== null);
  const lastYears = cards.map((d) => periodYear(d.last_period)).filter((y): y is number => y !== null);
  const firstYear = firstYears.length ? Math.min(...firstYears) : null;
  const lastYear = lastYears.length ? Math.max(...lastYears) : null;
  const canImport = picked.length > 0 && !busy && !conflict && !problem && !mixedClassifier;

  async function submit() {
    if (!picked.length) {
      setError(t.siatNeedIndicator);
      return;
    }
    if (!canImport) return;
    setBusy(true);
    setError(null);
    setImported(null);
    try {
      const ds = await api.importSiat(siatImportBody(picked.map((p) => p.id), effective));
      // The flow ends here: the result list is closed so the new dataset (below) is close at hand.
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
  const loading = searchable && (!current || current.q !== q || current.status === "loading");
  const searchError = current?.status === "error" && current.q === q ? current.message : null;
  const result = current?.status === "done" ? current.result : current?.status === "loading" ? current.last : undefined;
  const catalog = result?.catalog;
  const yearsLabel =
    effective.yearFrom || effective.yearTo ? t.siatYearsRange(effective.yearFrom, effective.yearTo) : t.siatYearsAll;
  const regionsLabel = nonTerritorial
    ? null
    : effective.regions.kind === "default"
      ? t.siatRegionsDefaultShort
      : effective.regions.kind === "republic"
        ? t.siatRegionsRepublicShort
        : t.siatRegionsPicked(effective.regions.codes.length);

  return (
    <form
      className="wb-form siat-form"
      onSubmit={(e) => {
        e.preventDefault();
        void submit();
      }}
      data-testid="siat-import"
    >
      {/* The title is the <summary> of the collapsible block around this form (AnalysisApp). */}
      <p className="muted small">{t.siatIntro}</p>
      <label className="field" htmlFor={`${ids}-q`}>
        {t.siatSearchLabel}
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
          placeholder={t.siatSearchPlaceholder}
          aria-describedby={`${ids}-hint`}
          autoComplete="off"
          maxLength={200}
          data-testid="siat-search"
        />
      </div>
      <p id={`${ids}-hint`} className="muted small">
        {t.siatSearchHint}
      </p>
      <div className="chips" role="group" aria-label={t.siatSuggestionsLabel} data-testid="siat-suggestions">
        {t.siatSuggestions.map((s) => (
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
          testId="siat-search-error"
        />
      )}
      {catalog?.stale && (
        <p className="warning" data-testid="siat-stale">
          {t.siatStaleCatalog(day(catalog.retrieved_at))}
        </p>
      )}
      {!searchError && (loading || result) && (
        <div className="siat-results-wrap" aria-busy={loading}>
          <p className="muted small" role="status" data-testid="siat-found">
            {loading ? t.siatSearching : result && (result.total ? t.siatFound(result.total, result.items.length) : t.siatNothing)}
            {catalog && (
              <>
                {" · "}
                {t.siatCatalog(catalog.count, day(catalog.retrieved_at))}
                {catalog.cached ? ` · ${t.cached}` : ""}
              </>
            )}
          </p>
          {result && result.items.length > 0 && (
            <ul className="siat-results" aria-label={t.siatResults} data-testid="siat-results">
              {result.items.map((item) => {
                const on = picked.some((p) => p.id === item.id);
                const full = !on && picked.length >= MAX_SIAT_INDICATORS;
                return (
                  <li key={item.id} data-testid="siat-result" data-id={item.id} className={on ? "on" : undefined}>
                    <label className="check">
                      <input
                        type="checkbox"
                        checked={on}
                        disabled={full || busy}
                        onChange={(e) => toggle(item, e.target.checked)}
                        title={full ? t.siatMax(MAX_SIAT_INDICATORS) : undefined}
                      />
                      <span className="siat-name">{item.name}</span>
                    </label>
                    <span className="muted small siat-meta">
                      {[item.periodicity, `${t.siatCode} ${item.code}`, `id ${item.id}`, item.updated_at ? t.siatUpdated(day(item.updated_at)) : null]
                        .filter(Boolean)
                        .join(" · ")}
                      {" · "}
                      <a href={item.page_url} target="_blank" rel="noreferrer noopener">
                        {t.siatPage} ↗
                      </a>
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
          <p className="field">{t.siatPicked(picked.length, MAX_SIAT_INDICATORS)}</p>
          <ul className="siat-picked" data-testid="siat-picked">
            {picked.map((p) => {
              const d = details[p.id];
              return (
                <li key={p.id} data-id={p.id}>
                  <span>
                    <span>
                      <strong>{p.name}</strong> <code className="muted small">{p.id}</code>
                    </span>
                    <span className="muted small siat-tag-meta">
                      {d?.status === "done" ? detailsLine(d.data) : d?.status === "loading" ? t.siatDetailsLoading : (p.periodicity ?? "")}
                    </span>
                    {d?.status === "error" && <span className="error small">{d.message}</span>}
                    {d?.status === "done" && d.data.stale && (
                      <span className="small siat-stale-note">{t.siatStaleDetails(p.id, day(d.data.retrieved_at))}</span>
                    )}
                  </span>
                  <button
                    type="button"
                    className="icon-button"
                    onClick={() => toggle(p, false)}
                    aria-label={t.siatRemove(p.name)}
                    title={t.siatRemove(p.name)}
                    disabled={busy}
                  >
                    <IconClose size={14} />
                  </button>
                </li>
              );
            })}
          </ul>
          {conflict && (
            <p className="warning" role="alert" data-testid="siat-conflict">
              {t.siatFreqConflict(conflict.map((f) => t.siatFreq[f]).join(", "))}
            </p>
          )}
          {nonTerritorial && (
            <p className={mixedClassifier ? "warning" : "notice"} data-testid="siat-classifier">
              {t.siatNotTerritorial(nonTerritorial.id)}
            </p>
          )}

          <details className="siat-filters" data-testid="siat-filters">
            <summary>
              {t.siatFilters}: <span className="muted">{[yearsLabel, regionsLabel].filter(Boolean).join(" · ")}</span>
            </summary>
            <div className="row">
              <label className="field narrow">
                {t.siatYearFrom}
                <input
                  type="number"
                  min={1900}
                  max={2100}
                  inputMode="numeric"
                  value={filters.yearFrom}
                  placeholder={firstYear ? String(firstYear) : ""}
                  onChange={(e) => setFilters((f) => ({ ...f, yearFrom: e.target.value }))}
                  aria-invalid={problem === "year" || problem === "order" || undefined}
                  data-testid="siat-year-from"
                />
              </label>
              <label className="field narrow">
                {t.siatYearTo}
                <input
                  type="number"
                  min={1900}
                  max={2100}
                  inputMode="numeric"
                  value={filters.yearTo}
                  placeholder={lastYear ? String(lastYear) : ""}
                  onChange={(e) => setFilters((f) => ({ ...f, yearTo: e.target.value }))}
                  aria-invalid={problem === "year" || problem === "order" || undefined}
                  data-testid="siat-year-to"
                />
              </label>
            </div>
            <p className="muted small">{t.siatYearsHint(firstYear, lastYear)}</p>
            {(problem === "year" || problem === "order") && (
              <p className="error small" role="alert">
                {problem === "year" ? t.siatYearInvalid : t.siatYearOrder}
              </p>
            )}
            {!nonTerritorial && (
              <fieldset className="field siat-regions" data-testid="siat-regions">
                <legend>{t.siatRegions}</legend>
                <label className="check">
                  <input
                    type="radio"
                    name={`${ids}-regions`}
                    checked={filters.regions.kind === "default"}
                    onChange={() => setFilters((f) => ({ ...f, regions: { kind: "default" } }))}
                  />
                  {t.siatRegionsDefault(regionCount)}
                </label>
                <label className="check">
                  <input
                    type="radio"
                    name={`${ids}-regions`}
                    checked={filters.regions.kind === "republic"}
                    onChange={() => setFilters((f) => ({ ...f, regions: { kind: "republic" } }))}
                  />
                  {t.siatRegionsRepublic}
                </label>
                <label className="check">
                  <input
                    type="radio"
                    name={`${ids}-regions`}
                    checked={filters.regions.kind === "custom"}
                    disabled={regionList.length === 0}
                    onChange={() => setFilters((f) => ({ ...f, regions: { kind: "custom", codes: [] } }))}
                  />
                  {t.siatRegionsCustom}
                </label>
                {filters.regions.kind === "custom" && regionList.length > 0 && (
                  <>
                    <div className="checks siat-region-list">
                      {regionList.map((r) => {
                        const codes = filters.regions.kind === "custom" ? filters.regions.codes : [];
                        return (
                          <label key={r.code} className="check">
                            <input
                              type="checkbox"
                              checked={codes.includes(r.code)}
                              onChange={(e) =>
                                setFilters((f) => ({
                                  ...f,
                                  regions: {
                                    kind: "custom",
                                    codes: e.target.checked ? [...codes, r.code] : codes.filter((c) => c !== r.code),
                                  },
                                }))
                              }
                            />
                            {r.name}
                          </label>
                        );
                      })}
                    </div>
                    {first && <p className="muted small">{t.siatRegionsFrom(first.name)}</p>}
                    {problem === "regions" && (
                      <p className="error small" role="alert">
                        {t.siatRegionsNeedPick}
                      </p>
                    )}
                  </>
                )}
              </fieldset>
            )}
          </details>
        </div>
      )}

      <div className="row">
        <button type="submit" disabled={!canImport} data-testid="siat-import-submit">
          {busy ? t.siatImporting : t.siatImport(picked.length)}
        </button>
        {picked.length === 0 && !busy && <span className="muted small siat-next">{t.siatNeedIndicator}</span>}
      </div>
      {error && <RetryError failure={{ message: error, retryable: true, partial: false }} onRetry={() => void submit()} disabled={busy} testId="siat-error" />}
      {imported && (
        <p className="ok small" role="status" data-testid="siat-imported">
          {t.siatImported(imported)}
        </p>
      )}
      <p className="muted small siat-attribution" data-testid="siat-attribution">
        {t.siatAttribution}: {t.siatPublisher},{" "}
        <a href={SIAT_PORTAL_URL} target="_blank" rel="noreferrer noopener">
          {t.siatPortal}
        </a>{" "}
        ·{" "}
        <a href={CC_BY_4_URL} target="_blank" rel="noreferrer noopener">
          CC BY 4.0
        </a>
      </p>
    </form>
  );
}
