"use client";

import { useEffect, useRef, useState } from "react";

import { Highlighted } from "@/components/analysis/RunCard";
import { CheckSummary } from "@/components/CheckSummary";
import { Caret, ModelLine, PrivacyNotice, StreamingDots } from "@/components/ui/ai";
import { IconEdit, IconPlus } from "@/components/ui/icons";
import { RetryError } from "@/components/ui/RetryError";
import { uz } from "@/i18n/uz";
import type { ReportSection, ReviewCheck } from "@/lib/api";
import { streamReview, type ReviewEvent } from "@/lib/reviewStream";
import { failureFromError, failureFromEvent, type StreamFailure } from "@/lib/streamFailure";

const t = uz.reports;
/** Same limits as the server's review endpoint. */
const MIN_WORKS = 2;
const MAX_WORKS = 20;

type ReviewState = {
  running: boolean;
  text: string;
  sources: Extract<ReviewEvent, { type: "meta" }>["sources"];
  localOnly: boolean;
  model: string | null;
  locality: "local" | "cloud" | null;
  check: ReviewCheck | null;
  error: StreamFailure | null;
  workIds: string[];
  topic: string;
};

const EMPTY_REVIEW: ReviewState = {
  running: false,
  text: "",
  sources: [],
  localOnly: false,
  model: null,
  locality: null,
  check: null,
  error: null,
  workIds: [],
  topic: "",
};

/** The literature review of the ticked works: written by the model, checked by the server, added to the report. */
export function ReviewPanel({
  workIds,
  allTicked,
  onTickAll,
  onAdd,
}: {
  /** ticked works, in the order of the library */
  workIds: string[];
  allTicked: boolean;
  onTickAll: () => void;
  onAdd: (section: ReportSection) => void;
}) {
  const [open, setOpen] = useState(false);
  const [topic, setTopic] = useState("");
  const [review, setReview] = useState<ReviewState>(EMPTY_REVIEW);
  const abort = useRef<AbortController | null>(null);
  const enough = workIds.length >= MIN_WORKS && workIds.length <= MAX_WORKS;

  useEffect(() => () => abort.current?.abort(), []);

  /** With `retry` the failed review is requested again with the same works and topic (kept in the state). */
  async function run(retry = false) {
    const ids = retry ? review.workIds : workIds;
    const about = retry ? review.topic : topic.trim();
    abort.current?.abort();
    const ctrl = new AbortController();
    abort.current = ctrl;
    setReview({ ...EMPTY_REVIEW, running: true, workIds: ids, topic: about });
    try {
      await streamReview(
        { work_ids: ids, topic: about },
        (e) => {
          setReview((r) => {
            switch (e.type) {
              case "meta":
                return { ...r, sources: e.sources, localOnly: e.local_only };
              case "start":
                return { ...r, model: `${e.provider} · ${e.model}`, locality: e.locality };
              case "delta":
                return { ...r, text: r.text + e.text };
              case "done":
                return { ...r, check: e.check, running: false };
              case "error":
                return { ...r, error: failureFromEvent(e.message, !!r.text), running: false };
              default:
                return r;
            }
          });
        },
        ctrl.signal,
      );
    } catch (e) {
      // Only the current request may update the state (an older, replaced one is aborted silently).
      if (abort.current === ctrl) {
        const aborted = ctrl.signal.aborted;
        setReview((r) => ({
          ...r,
          error: failureFromError(e, { aborted, partial: !!r.text, stopped: uz.chat.stopped, fallback: t.loadError }),
        }));
      }
    } finally {
      if (abort.current === ctrl) setReview((r) => ({ ...r, running: false }));
    }
  }

  const flagged = review.check ? [...review.check.invalid_markers, ...review.check.numbers.unverified] : [];
  return (
    <div className="review-panel">
      <div className="review-bar">
        {enough ? (
          <button type="button" className="ghost" aria-expanded={open} onClick={() => setOpen(!open)} data-testid="review-open">
            <IconEdit size={16} />
            {t.reviewOpen(workIds.length)}
          </button>
        ) : (
          <span className="muted">{t.reviewNeed}</span>
        )}
        <button type="button" className="ghost" onClick={onTickAll}>
          {allTicked ? t.selectNone : t.selectAll}
        </button>
      </div>
      {open && enough && !review.running && (
        <form
          className="review-form soft-fields"
          onSubmit={(e) => {
            e.preventDefault();
            void run();
          }}
        >
          <input
            value={topic}
            onChange={(e) => setTopic(e.target.value)}
            placeholder={t.topic}
            aria-label={t.topic}
            maxLength={500}
            autoFocus
          />
          <button type="submit" className="pill" data-testid="review-run">
            {t.reviewRun}
          </button>
          <p className="muted">{t.reviewIntro}</p>
        </form>
      )}
      {review.localOnly && <PrivacyNotice>{uz.analysis.localOnly}</PrivacyNotice>}
      {review.running && (
        <div className="review-bar">
          {!review.text && <StreamingDots label={t.reviewWorking} />}
          <button type="button" className="ghost" onClick={() => abort.current?.abort()}>
            {t.stop}
          </button>
        </div>
      )}
      {review.error && (
        <RetryError failure={review.error} onRetry={() => void run(true)} disabled={review.running} testId="review-error" />
      )}
      {(review.text || review.check) && (
        <article className="review-answer" data-testid="review">
          <h3>{t.names.review}</h3>
          {review.model && <ModelLine locality={review.locality} text={review.model} />}
          <div className="review-text">
            <Highlighted text={review.text} unverified={flagged} title={() => t.checkNumbers("")} />
            {review.running && <Caret />}
          </div>
          {review.check && <CheckSummary check={review.check} />}
          {review.sources.length > 0 && (
            <details className="sources">
              <summary>{t.sourcesUsed}</summary>
              <ol>
                {review.sources.map((s) => (
                  <li key={s.n} className={review.check?.cited.includes(s.n) ? "cited" : undefined}>
                    [{s.n}] {s.title} {s.year ? `(${s.year})` : ""}{" "}
                    {!s.has_abstract && <span className="muted small">({t.noAbstract})</span>}
                  </li>
                ))}
              </ol>
            </details>
          )}
          <p className="muted small">{t.aiDisclaimer}</p>
          {review.check && !review.running && review.text && (
            <button
              type="button"
              className="secondary pill"
              data-testid="review-add"
              onClick={() =>
                onAdd({
                  kind: "review",
                  heading: t.names.review,
                  text: review.text,
                  topic: review.topic,
                  work_ids: review.workIds,
                })
              }
            >
              <IconPlus size={16} />
              {t.addReview}
            </button>
          )}
        </article>
      )}
    </div>
  );
}
