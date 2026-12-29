"use client";

import { useId, useState, type ReactNode } from "react";

import { formatValue } from "@/components/analysis/RunCard";
import { IconInfo, IconLock, IconMore, IconTable } from "@/components/ui/icons";
import { Menu } from "@/components/ui/Menu";
import { uz } from "@/i18n/uz";
import type { DatasetInfo } from "@/lib/api";
import { reportWarnings } from "@/lib/runNotes";

const t = uz.analysis;

type WbProvenance = {
  source?: string;
  retrieved_at?: string;
  license?: string;
  cached?: boolean;
  endpoints?: string[];
  request_urls?: string[];
  indicators?: Record<string, string>;
};

/**
 * SIAT provenance (CC BY 4.0): an uploaded workbook that declares SIAT in a «Manba» sheet (R-5,
 * datasets/declared_source.py: `declared_in`), or an import through the SIAT connector (ADR-019: `via: "siat_api"`,
 * `request_urls`, `cached`, `stale`).
 */
type SiatProvenance = {
  source: "siat";
  via?: string;
  declared_in?: string;
  request_urls?: string[];
  cached?: boolean;
  stale?: boolean;
  publisher?: string;
  title?: string;
  url?: string;
  license?: string;
  license_url?: string;
  retrieved_at?: string;
  indicators?: Record<string, string>;
  pages?: string[];
  prepared_note?: string;
};

/** IMF WEO provenance (ADR-021): source, database link, terms, retrieval date, projection years, request URLs. */
type ImfProvenance = {
  source: "imf";
  publisher?: string;
  title?: string;
  url?: string;
  license_url?: string;
  retrieved_at?: string;
  cached?: boolean;
  stale?: boolean;
  indicators?: Record<string, string>;
  request_urls?: string[];
  include_projections?: boolean;
  indicator_meta?: Record<string, { projection_years_included?: Record<string, string> }>;
};

/** Name of a dataset's source; the IMF label lives in its own i18n block, an uploaded file is named by its format. */
export function sourceLabel(ds: DatasetInfo): string {
  if (ds.source === "imf") return uz.imf.sourceLabel;
  if (ds.source === "upload" && ds.filename) return /\.xlsx$/i.test(ds.filename) ? t.excelFile : t.textFile;
  return t.sources[ds.source] ?? ds.source;
}

function ExternalLink({ href, children }: { href: string; children: ReactNode }) {
  return (
    <a href={href} target="_blank" rel="noreferrer noopener">
      {children}
    </a>
  );
}

function Indicators({ items }: { items: Record<string, string> | undefined }) {
  const list = Object.entries(items ?? {});
  if (list.length === 0) return null;
  return (
    <p className="muted small">
      {t.indicatorNames}:{" "}
      {list.map(([code, name], i) => (
        <span key={code}>
          {i > 0 && "; "}
          <code>{code}</code>
          {name ? ` — ${name}` : ""}
        </span>
      ))}
    </p>
  );
}

function UrlList({ urls, summary }: { urls: string[]; summary: string }) {
  if (urls.length === 0) return null;
  return (
    <details className="small">
      <summary>{summary}</summary>
      <ul className="notes request-urls">
        {urls.map((u) => (
          <li key={u}>
            <ExternalLink href={u}>{u}</ExternalLink>
          </li>
        ))}
      </ul>
    </details>
  );
}

const joined = (parts: ReactNode[]) =>
  parts.filter(Boolean).map((part, i) => (
    <span key={i}>
      {i > 0 && " · "}
      {part}
    </span>
  ));

/** Where the data comes from and its licence, on one line that is always visible, with a warning when there is one. */
function SourceLine({ ds }: { ds: DatasetInfo }) {
  const p = ds.provenance;
  if (p?.source === "siat") {
    const s = p as SiatProvenance;
    const viaApi = s.via === "siat_api";
    return (
      <div data-testid="provenance" data-source="siat" data-via={s.via ?? "upload"}>
        <p>
          {joined([
            <>
              {s.publisher}, {s.url ? <ExternalLink href={s.url}>{s.title}</ExternalLink> : s.title}
            </>,
            s.license_url ? <ExternalLink href={s.license_url}>{s.license}</ExternalLink> : s.license,
            !viaApi && s.declared_in && t.siatDeclaredIn(s.declared_in),
            s.retrieved_at && `${t.retrieved} ${s.retrieved_at.slice(0, 10)}`,
          ])}
        </p>
        {viaApi && s.stale && (
          <p className="warning small" data-testid="provenance-stale">
            {t.siatStaleImport}
          </p>
        )}
      </div>
    );
  }
  if (p?.source === "imf") {
    const s = p as ImfProvenance;
    const projected = projections(s);
    return (
      <div data-testid="provenance" data-source="imf">
        <p>
          {joined([
            <>
              {s.publisher}, {s.url ? <ExternalLink href={s.url}>{s.title}</ExternalLink> : s.title}
            </>,
            s.license_url && <ExternalLink href={s.license_url}>{uz.imf.terms}</ExternalLink>,
            s.retrieved_at && `${t.retrieved} ${s.retrieved_at.slice(0, 10)}`,
          ])}
        </p>
        {s.stale && (
          <p className="warning small" data-testid="provenance-stale">
            {uz.imf.staleImport}
          </p>
        )}
        {projected.length > 0 && (
          <p className="warning small" data-testid="provenance-projections">
            {uz.imf.projectionsIncluded(projected.join("; "))}
          </p>
        )}
      </div>
    );
  }
  if (p && ds.source === "worldbank") {
    const s = p as WbProvenance;
    return (
      <div data-testid="provenance">
        <p>{joined(["World Bank WDI", s.license, s.retrieved_at && `${t.retrieved} ${s.retrieved_at.slice(0, 10)}`])}</p>
      </div>
    );
  }
  return null;
}

const projections = (p: ImfProvenance) =>
  Object.entries(p.indicator_meta ?? {})
    .filter(([, m]) => m && Object.keys(m.projection_years_included ?? {}).length > 0)
    .map(([code, m]) => `${code}: ${Object.entries(m.projection_years_included ?? {}).map(([c, y]) => `${c} ${y}`).join(", ")}`);

/** The rest of the provenance: indicator names, how the file was read, pages and request addresses. */
function SourceDetails({ ds }: { ds: DatasetInfo }) {
  const p = ds.provenance as (Omit<SiatProvenance, "source"> & Omit<WbProvenance, "source"> & { source?: string }) | null;
  const how =
    p?.source === "siat"
      ? p.via === "siat_api" && t.siatViaApi
      : p?.source === "imf"
        ? uz.imf.viaApi
        : p?.endpoints && `API ${p.endpoints.join(", ")}`;
  const noProjections = ds.provenance?.source === "imf" && projections(ds.provenance as ImfProvenance).length === 0;
  const pages = p?.pages ?? [];
  const urls = p?.request_urls ?? [];
  return (
    <>
      {(how || p?.cached) && <p className="muted small">{[how, p?.cached && t.cached].filter(Boolean).join(" · ")}</p>}
      {noProjections && (
        <p className="muted small" data-testid="provenance-projections">
          {uz.imf.projectionsExcluded}
        </p>
      )}
      <Indicators items={p?.indicators} />
      {p?.prepared_note && (
        <p className="muted small">
          {t.siatNote}: {p.prepared_note}
        </p>
      )}
      <UrlList urls={pages} summary={t.siatPages(pages.length)} />
      <UrlList urls={urls} summary={t.requestUrls(urls.length)} />
    </>
  );
}

function Preview({ ds }: { ds: DatasetInfo }) {
  if (!ds.preview?.length) return null;
  return (
    <div className="table-wrap">
      <table className="data-table" data-testid="preview">
        <caption>{t.preview(ds.preview.length)}</caption>
        <thead>
          <tr>
            {ds.columns.map((c) => (
              <th key={c.name} scope="col">
                {c.name}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {ds.preview.map((row, i) => (
            <tr key={i}>
              {row.map((v, j) => (
                <td key={j} className={typeof v === "number" ? "num" : undefined}>
                  {formatValue(v)}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function Columns({ ds }: { ds: DatasetInfo }) {
  return (
    <details>
      <summary>{t.columns}</summary>
      <div className="table-wrap">
        <table className="data-table">
          <thead>
            <tr>
              {[t.colName, t.colOriginal, t.colType, t.colMissing, t.colInvalid, t.colNote].map((h) => (
                <th key={h} scope="col">
                  {h}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {ds.columns.map((c) => (
              <tr key={c.name}>
                <td>{c.name}</td>
                <td>{c.original}</td>
                <td>{t.types[c.type] ?? c.type}</td>
                <td className="num">{c.missing}</td>
                <td className="num">{c.invalid ?? "—"}</td>
                <td>{c.note ?? ""}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </details>
  );
}

export function ConfidentialBadge({ ds }: { ds: DatasetInfo }) {
  if (!ds.confidential) return null;
  return (
    <span className="badge badge-local" title={ds.confidential_reason ? t.confidentialReasons[ds.confidential_reason] : undefined}>
      <IconLock size={12} />
      {t.confidentialBadge}
    </span>
  );
}

/** «Maxfiy deb belgilash» and «O‘chirish» of one dataset, in the list and on the open dataset. */
export function DatasetMenu({
  ds,
  onConfidential,
  onDelete,
}: {
  ds: DatasetInfo;
  onConfidential: (ds: DatasetInfo) => void;
  onDelete: (ds: DatasetInfo) => void;
}) {
  return (
    <Menu label={t.moreFor(ds.title)} trigger={<IconMore size={18} />} testId="dataset-more">
      {!ds.confidential && (
        <button type="button" onClick={() => onConfidential(ds)}>
          <IconLock size={16} />
          {t.markConfidential}
        </button>
      )}
      <button type="button" className="danger" onClick={() => onDelete(ds)}>
        {t.delete}
      </button>
    </Menu>
  );
}

/** The chosen data: one line with its source and licence; the table and the rest of the source behind a click. */
export function DatasetView({ ds, menu }: { ds: DatasetInfo; menu: ReactNode }) {
  const id = useId();
  const [open, setOpen] = useState<"table" | "source" | null>(null);
  const toggle = (what: "table" | "source") => setOpen((v) => (v === what ? null : what));
  const hasSource = Boolean(ds.provenance?.source);
  return (
    <section className="dataset-view" data-testid="dataset-detail">
      <div className="dataset-head">
        <div>
          <h2>{ds.title}</h2>
          <p>
            {[sourceLabel(ds), t.rows(ds.rows), t.cols(ds.columns.length), ds.sheet].filter(Boolean).join(" · ")} <ConfidentialBadge ds={ds} />
          </p>
          <SourceLine ds={ds} />
        </div>
        <div className="dataset-actions">
          <button
            type="button"
            className="ghost"
            aria-expanded={open === "table"}
            aria-controls={`${id}-table`}
            onClick={() => toggle("table")}
            data-testid="dataset-table"
          >
            <IconTable size={16} />
            {t.showTable}
          </button>
          {hasSource && (
            <button
              type="button"
              className="ghost"
              aria-expanded={open === "source"}
              aria-controls={`${id}-source`}
              onClick={() => toggle("source")}
              data-testid="dataset-source"
            >
              <IconInfo size={16} />
              {t.showSource}
            </button>
          )}
          {menu}
        </div>
      </div>
      {reportWarnings(ds.report).map((line) => (
        <p key={line} className="warning small" data-testid="report-warning">
          {line}
        </p>
      ))}
      <div id={`${id}-table`} className="dataset-panel" hidden={open !== "table"}>
        <Preview ds={ds} />
        <Columns ds={ds} />
        {ds.report.length > 0 && (
          <details open>
            <summary>{t.report}</summary>
            <ul className="notes" data-testid="report">
              {ds.report.map((line, i) => (
                <li key={i}>{line}</li>
              ))}
            </ul>
          </details>
        )}
      </div>
      {hasSource && (
        <div id={`${id}-source`} className="dataset-panel" hidden={open !== "source"} data-testid="provenance-details">
          <SourceDetails ds={ds} />
        </div>
      )}
    </section>
  );
}
