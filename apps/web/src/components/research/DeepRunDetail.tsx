import Link from "next/link";

import { CitedText } from "@/components/research/CitedText";
import type { SaveState } from "@/components/research/DeepResearchTab";
import { PartCheck, Stages, StatusChip, formatTime, liveText, markers } from "@/components/research/deepParts";
import { workKey } from "@/components/SearchApp";
import { AiMark, ModelBadge } from "@/components/ui/ai";
import { uz } from "@/i18n/uz";
import type { Work } from "@/lib/api";
import type { DeepResult, DeepRun, DeepSource } from "@/lib/deepResearch";

import styles from "./DeepResearchTab.module.css";

const t = uz.research.deep;
const tt = uz.research.topics; // shared source-list strings (save to library, DOI, citations)
const SRC_PREFIX = "deep-src-";

interface Props {
  run: DeepRun;
  detailError: string | null;
  saveStates: Record<string, SaveState>;
  onSave: (w: Work) => void;
  onRetry: (question: string) => void;
}

export function DeepRunDetail({ run, detailError, saveStates, onSave, onRetry }: Props) {
  const p = run.progress;
  const active = run.status === "queued" || run.status === "running";
  const subQuestions = p?.sub_questions ?? [];
  return (
    <>
      <section className="card" aria-labelledby="deep-detail-title" aria-busy={active} data-testid="deep-detail">
        <div className={styles.detailHead}>
          <h2 id="deep-detail-title" className={styles.detailTitle}>
            {run.question}
          </h2>
          <StatusChip status={run.status} />
        </div>
        <p className="muted small">
          {t.created(formatTime(run.created_at))}
          {run.updated_at ? ` · ${t.updated(formatTime(run.updated_at))}` : ""}
        </p>
        <p className={styles.live} role="status" aria-live="polite" data-testid="deep-live">
          {liveText(run)}
        </p>
        {detailError && (
          <p className="error small" role="alert">
            {detailError}
          </p>
        )}
        {run.status === "failed" && (
          <div className={styles.failed} data-testid="deep-error">
            <p className="error" role="alert">
              <strong>{t.failedTitle}:</strong> {run.error ?? uz.research.loadError}
            </p>
            <div>
              <button type="button" className="secondary" onClick={() => onRetry(run.question)}>
                {t.retry}
              </button>
            </div>
          </div>
        )}

        {run.status === "done" ? (
          <details className={styles.doneStages}>
            <summary>{t.progressTitle}</summary>
            <Stages run={run} />
          </details>
        ) : (
          <>
            <Stages run={run} />
            {run.status === "queued" && <p className="muted small">{t.queuedWait}</p>}
            {p && (p.completed?.length ?? 0) > 0 && (
              <dl className={`summary ${styles.facts}`} data-testid="deep-facts">
                <div>
                  <dt>{t.facts.sources}</dt>
                  <dd>{p.sources ?? 0}</dd>
                </div>
                <div>
                  <dt>{t.facts.sections}</dt>
                  <dd>{p.sections ?? 0}</dd>
                </div>
                <div>
                  <dt>{t.facts.revisionRound}</dt>
                  <dd>{p.revision_round ?? 0}</dd>
                </div>
                <div>
                  <dt>{t.facts.failingParts}</dt>
                  <dd>{p.failing_parts ?? 0}</dd>
                </div>
              </dl>
            )}
            {subQuestions.length > 0 && (
              <div className={styles.block}>
                <h3 className="subhead">{t.facts.subQuestions}</h3>
                <ol className="rq-list">
                  {subQuestions.map((q, i) => (
                    <li key={i}>{q}</li>
                  ))}
                </ol>
              </div>
            )}
          </>
        )}

      </section>

      {run.status === "done" && run.result && <DeepResultView id={run.id} result={run.result} saveStates={saveStates} onSave={onSave} />}
    </>
  );
}

function CheckBanner({ result }: { result: DeepResult }) {
  const c = result.check;
  return (
    <div className={`${styles.banner} ${c.ok ? styles.bannerOk : styles.bannerFail}`} data-testid="deep-check" data-ok={c.ok}>
      <p className={styles.bannerTitle}>
        <span aria-hidden="true">{c.ok ? "✓" : "⚠"}</span> {c.ok ? t.checkOkTitle : t.checkFailTitle}
      </p>
      {c.ok && <p className="small">{t.checkOkBody}</p>}
      <ul className={styles.bannerList}>
        {!c.ok && c.failed_parts.length > 0 && <li>{t.checkFailedParts(c.failed_parts.map((h) => `«${h}»`).join(", "))}</li>}
        {c.invalid_markers.length > 0 && <li>{t.checkInvalid(c.invalid_markers.join(", "))}</li>}
        {c.unverified_numbers.length > 0 && <li>{t.checkNumbers(c.unverified_numbers.join(", "))}</li>}
        {c.uncited_sources.length > 0 && <li className="muted">{t.checkUnused(markers(c.uncited_sources))}</li>}
        <li className="muted">{t.checkRounds(c.revision_rounds)}</li>
      </ul>
    </div>
  );
}

function SourceItem({
  source,
  subQuestions,
  cited,
  saveState,
  onSave,
}: {
  source: DeepSource;
  subQuestions: string[];
  cited: boolean;
  saveState: SaveState;
  onSave: () => void;
}) {
  const { n, work } = source;
  const link = work.doi ? `https://doi.org/${work.doi}` : work.url;
  const authors = work.authors.slice(0, 3).map((a) => a.name).join(", ") + (work.authors.length > 3 ? ` ${tt.etAl}` : "");
  const served = source.sub_questions.map((i) => i + 1);
  return (
    <li id={`${SRC_PREFIX}${n}`} className={cited ? "cited" : undefined} data-testid="deep-source">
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
      {served.length > 0 && (
        <div className="small" title={source.sub_questions.map((i) => subQuestions[i]).filter(Boolean).join("\n")}>
          {t.servedSub(served.join(", "))}
        </div>
      )}
      <div className="work-meta">
        {work.doi ? (
          <a className="small" href={`https://doi.org/${work.doi}`} target="_blank" rel="noreferrer noopener">
            doi:{work.doi}
          </a>
        ) : (
          <span className="muted small">{tt.noDoi}</span>
        )}
        <span className="muted small">{t.via(uz.search.sourceNames[work.provenance.source] ?? work.provenance.source)}</span>
        {work.cited_by !== null && <span className="muted small">{tt.citedBy(work.cited_by)}</span>}
        {cited ? <span className="badge badge-source">{tt.citedInText}</span> : <span className="badge badge-muted">{t.notCited}</span>}
        {saveState === "saved" ? (
          <span className="badge badge-ok" data-testid="saved">
            ✓ {tt.saved}
          </span>
        ) : (
          <button type="button" className="secondary small-button" onClick={onSave} disabled={saveState === "saving"} data-testid="save-work">
            {saveState === "saving" ? tt.saving : saveState === "failed" ? `${tt.saveFailed} — ${tt.save}` : tt.save}
          </button>
        )}
      </div>
    </li>
  );
}

function DeepResultView({
  id,
  result,
  saveStates,
  onSave,
}: {
  id: string;
  result: DeepResult;
  saveStates: Record<string, SaveState>;
  onSave: (w: Work) => void;
}) {
  const nSources = result.sources.length;
  const uncited = new Set(result.check.uncited_sources);
  const subQuestions = result.sub_questions.map((s) => s.question);
  const labels = { invalidMarker: t.invalidMarker, unverifiedNumber: t.unverifiedNumber, citeTitle: t.citeTitle };
  return (
    <>
      <section className="card ai-card" aria-labelledby="deep-result-title" data-testid="deep-result">
        <div className={styles.detailHead}>
          <h2 id="deep-result-title" className="ai-head">
            <AiMark size="md" />
            {t.resultTitle}
          </h2>
          <div className={styles.reportAction}>
            <Link href={`/reports?research=${encodeURIComponent(id)}`} className="button" data-testid="deep-add-report">
              {t.addToReport}
            </Link>
          </div>
        </div>
        <p className="muted small">{t.addToReportNote}</p>
        <CheckBanner result={result} />

        {result.warnings.length > 0 && (
          <div className={styles.block}>
            <h3 className="subhead">{t.warningsTitle}</h3>
            <ul className={styles.warnings}>
              {result.warnings.map((w) => (
                <li key={w} className="warning">
                  {w}
                </li>
              ))}
            </ul>
          </div>
        )}

        {result.llm.length > 0 && (
          <p className="msg-meta" data-testid="deep-llm">
            <span>{t.llmTitle}:</span>
            {result.llm.map((m) => (
              <span key={`${m.provider}/${m.model}`} className={styles.llmItem}>
                <ModelBadge locality={m.locality} />{" "}
                {m.provider} · {m.model}
              </span>
            ))}
          </p>
        )}

        <div className={styles.parts}>
          {result.parts.map((part) => (
            <article
              key={part.key}
              className={part.check.ok ? styles.part : `${styles.part} ${styles.partFail}`}
              aria-labelledby={`deep-part-${part.key}`}
              data-testid="deep-part"
            >
              <div className={styles.partHead}>
                {part.heading !== t.partKinds[part.kind] && <span className="badge">{t.partKinds[part.kind] ?? part.kind}</span>}
                <h3 id={`deep-part-${part.key}`}>{part.heading}</h3>
              </div>
              <div className="interpretation">
                <CitedText
                  text={part.text}
                  nSources={nSources}
                  prefix={SRC_PREFIX}
                  unverified={part.check.numbers?.unverified ?? []}
                  labels={labels}
                />
              </div>
              <PartCheck check={part.check} revisions={part.revisions} sources={part.sources} />
            </article>
          ))}
        </div>
        <p className="muted small">{t.aiDisclaimer}</p>
      </section>

      <section className="card" aria-labelledby="deep-sources-title">
        <h2 id="deep-sources-title">{t.sourcesTitle(nSources)}</h2>
        {subQuestions.length > 0 && (
          <div className={styles.block}>
            <h3 className="subhead">{t.subQuestionsTitle}</h3>
            <ol className="rq-list" data-testid="deep-subquestions">
              {subQuestions.map((q, i) => (
                <li key={i}>{q}</li>
              ))}
            </ol>
          </div>
        )}
        <p className="muted small">
          {t.sourcesIntro}{" "}
          <Link href="/reports" className="small">
            {tt.libraryLink}
          </Link>
        </p>
        <ol className="topic-sources" data-testid="deep-sources">
          {result.sources.map((s) => (
            <SourceItem
              key={s.n}
              source={s}
              subQuestions={subQuestions}
              cited={!uncited.has(s.n)}
              saveState={saveStates[workKey(s.work)] ?? "idle"}
              onSave={() => onSave(s.work)}
            />
          ))}
        </ol>
      </section>

      {result.searches.length > 0 && (
        <section className="card" aria-labelledby="deep-searches-title">
          <h2 id="deep-searches-title">{t.searchesTitle}</h2>
          <p className="muted small">{t.searchesNote}</p>
          <ol className={styles.searches} data-testid="deep-searches">
            {result.searches.map((s, i) => (
              <li key={i}>
                <div>{s.question}</div>
                <dl className={`summary ${styles.searchFacts}`}>
                  <div className={styles.searchQuery}>
                    <dt>{t.colQuery}</dt>
                    <dd>
                      <code lang="en">{s.search_text}</code>
                    </dd>
                  </div>
                  <div>
                    <dt>{t.colFound}</dt>
                    <dd>{s.found}</dd>
                  </div>
                  <div>
                    <dt>{t.colAbstract}</dt>
                    <dd>{s.with_abstract}</dd>
                  </div>
                  <div>
                    <dt>{t.colNew}</dt>
                    <dd>{s.new}</dd>
                  </div>
                  <div>
                    <dt>{t.colUsed}</dt>
                    <dd>{s.used.length ? markers(s.used) : "—"}</dd>
                  </div>
                </dl>
              </li>
            ))}
          </ol>
        </section>
      )}
    </>
  );
}
