"use client";

import { useEffect, useRef, useState } from "react";

import { PageState, useRequireUser } from "@/components/AppShell";
import { LibrarySection } from "@/components/reports/LibrarySection";
import { ReadArticlesList } from "@/components/reports/ReadArticlesList";
import { ReviewPanel } from "@/components/reports/ReviewPanel";
import { SectionList } from "@/components/reports/SectionList";
import { IconDocument } from "@/components/ui/icons";
import { uz } from "@/i18n/uz";
import {
  api,
  ApiError,
  type AnalysisRun,
  type CitationStyle,
  type DatasetInfo,
  type SavedWork,
} from "@/lib/api";
import { deepApi, type DeepRunSummary } from "@/lib/deepResearch";
import { EMPTY_REPORT, loadReport, saveReport, type SavedReport } from "@/lib/reportStore";
import { saveFile } from "@/lib/saveFile";

const t = uz.reports;
/** /reports?research=<run id> (from the deep research tab) adds that run as a section. */
const RUN_ID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

/** The report as it was left in this browser, with the run of the `research` link added to it. */
function restore(): { report: SavedReport; researchAdded: boolean } {
  const report = { ...EMPTY_REPORT, ...loadReport() };
  if (!Array.isArray(report.sections)) report.sections = [];
  if (!Array.isArray(report.selected)) report.selected = [];
  const id = new URLSearchParams(window.location.search).get("research");
  if (id === null || !RUN_ID.test(id)) return { report, researchAdded: false };
  if (!report.sections.some((x) => x.kind === "research" && x.run_id === id)) {
    report.sections = [...report.sections, { kind: "research", run_id: id, heading: "" }];
  }
  return { report, researchAdded: true };
}

export function ReportsApp() {
  const { user, failed } = useRequireUser();
  // The session is only known in the browser, so the workspace may read localStorage while it is created.
  return user ? <Workspace /> : <PageState failed={failed} />;
}

/** «Kutubxona va hisobotlar»: the saved works with their literature review, and beside them the Word report. */
function Workspace() {
  const [start] = useState(restore);
  const [style, setStyle] = useState<CitationStyle>(start.report.style);
  const [items, setItems] = useState<SavedWork[] | null>(null);
  const [libError, setLibError] = useState<string | null>(null);
  const [selected, setSelected] = useState(start.report.selected);

  const [title, setTitle] = useState(start.report.title);
  const [author, setAuthor] = useState(start.report.author);
  const [sections, setSections] = useState(start.report.sections);
  const [includeSoftware, setIncludeSoftware] = useState(start.report.includeSoftware);
  const [runs, setRuns] = useState<AnalysisRun[]>([]);
  const [datasets, setDatasets] = useState<Record<string, DatasetInfo>>({});
  const [downloading, setDownloading] = useState(false);
  const [reportError, setReportError] = useState<string | null>(null);
  const [deepRuns, setDeepRuns] = useState<Record<string, DeepRunSummary> | null>(null);
  const [note, setNote] = useState<string | null>(start.researchAdded ? t.researchAdded : null);
  const builderRef = useRef<HTMLElement | null>(null);

  // The report is kept in this browser; once the linked run is in it, the link has done its work.
  useEffect(() => {
    saveReport({ title, author, style, sections, includeSoftware, selected });
    if (window.location.search) window.history.replaceState(null, "", window.location.pathname);
  }, [title, author, style, sections, includeSoftware, selected]);

  useEffect(() => {
    let stale = false; // a slow answer for the other style must not replace the newer one
    api
      .library(style)
      .then((lib) => {
        if (stale) return;
        setItems(lib.items);
        setLibError(null);
        const ids = new Set(lib.items.map((i) => i.id));
        setSelected((sel) => sel.filter((id) => ids.has(id)));
      })
      .catch(() => !stale && setLibError(t.loadError));
    return () => {
      stale = true;
    };
  }, [style]);

  useEffect(() => {
    api.allRuns().then(setRuns).catch(() => setRuns([]));
    api
      .datasets()
      .then((ds) => setDatasets(Object.fromEntries(ds.map((d) => [d.id, d]))))
      .catch(() => setDatasets({}));
    deepApi
      .list()
      .then((rs) => setDeepRuns(Object.fromEntries(rs.map((r) => [r.id, r]))))
      .catch(() => setDeepRuns(null));
  }, []);

  // On a phone the report is below the library: show where the new section went.
  useEffect(() => {
    if (note) builderRef.current?.scrollIntoView({ block: "nearest" });
  }, [note]);

  async function download() {
    setDownloading(true);
    setReportError(null);
    try {
      const file = await api.reportDocx({
        title: title.trim(),
        author: author.trim(),
        style,
        sections,
        references: chosen,
        include_software: includeSoftware,
      });
      saveFile(file);
    } catch (e) {
      setReportError(e instanceof ApiError ? e.message : t.loadError);
    } finally {
      setDownloading(false);
    }
  }

  const works = items ?? [];
  const chosen = works.filter((i) => selected.includes(i.id)).map((i) => i.id);
  const allTicked = works.length > 0 && chosen.length === works.length;
  const complete = title.trim() !== "" && sections.length > 0;

  return (
    <main id="main" className="library-page">
      <h1>{t.title}</h1>
      <div className="library-columns">
        <div>
          <LibrarySection
            items={items}
            loadError={libError}
            style={style}
            onStyle={setStyle}
            selected={selected}
            onSelect={setSelected}
            onAdded={(work) => setItems((xs) => [work, ...(xs ?? [])])}
            onRemoved={(id) => {
              setItems((xs) => xs?.filter((x) => x.id !== id) ?? null);
              setSelected((sel) => sel.filter((x) => x !== id));
            }}
          />
          {works.length > 0 && (
            <ReviewPanel
              workIds={chosen}
              allTicked={allTicked}
              onTickAll={() => setSelected(allTicked ? [] : works.map((i) => i.id))}
              onAdd={(s) => {
                setSections((xs) => [...xs, s]);
                setNote(t.reviewAdded);
              }}
            />
          )}
          <ReadArticlesList />
        </div>

        <section ref={builderRef} className="report-builder" aria-labelledby="builder-title">
          <h2 id="builder-title">{t.builderTitle}</h2>
          <div className="soft-fields">
            <input
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder={t.reportTitle}
              aria-label={t.reportTitle}
              maxLength={300}
              data-testid="report-title"
            />
          </div>
          <SectionList
            sections={sections}
            onChange={(next) => {
              setSections(next);
              setNote(null);
            }}
            runs={runs}
            datasets={datasets}
            deepRuns={deepRuns}
          />
          <p className="ok report-note" role="status">
            {note}
          </p>
          <details className="report-more">
            <summary>{t.more}</summary>
            <div className="soft-fields">
              <label>
                {t.author}
                <input value={author} onChange={(e) => setAuthor(e.target.value)} maxLength={300} />
              </label>
              <label className="check">
                <input type="checkbox" checked={includeSoftware} onChange={(e) => setIncludeSoftware(e.target.checked)} />
                {t.includeSoftware}
              </label>
            </div>
          </details>
          <p className="report-hint">
            <span data-testid="report-references">{t.references(chosen.length, t.styles[style])}</span> {t.referencesAuto}
          </p>
          <button type="button" className="pill" onClick={() => void download()} disabled={downloading || !complete} data-testid="download">
            <IconDocument size={16} />
            {downloading ? t.downloading : t.download}
          </button>
          {!complete && <p className="report-hint">{t.needTitle}</p>}
          {reportError && (
            <p className="error" role="alert">
              {reportError}
            </p>
          )}
        </section>
      </div>
    </main>
  );
}
