"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import { DeepRunDetail } from "@/components/research/DeepRunDetail";
import { StatusChip, formatTime } from "@/components/research/deepParts";
import { workKey } from "@/components/SearchApp";
import { CheckChip } from "@/components/ui/ai";
import { InputAids } from "@/components/ui/ExampleChips";
import { IconSparkle } from "@/components/ui/icons";
import { uz } from "@/i18n/uz";
import { api, ApiError, type Work } from "@/lib/api";
import { deepApi, isActive, type DeepRun, type DeepRunSummary } from "@/lib/deepResearch";
import { submitOnModEnter } from "@/lib/submitShortcut";

import styles from "./DeepResearchTab.module.css";

const t = uz.research.deep;
const MIN_LEN = 10;
const MAX_LEN = 1000;
/** Poll the open run while it is queued or running. */
const POLL_MS = 3000;
/** Refresh the list while another (not open) run is still active, so its status chip does not go stale. */
const LIST_POLL_MS = 15000;

export type SaveState = "idle" | "saving" | "saved" | "failed";

const normalize = (s: string) => s.split(/\s+/).filter(Boolean).join(" ");

/** True while the browser tab is visible (Page Visibility API). */
function useDocumentVisible(): boolean {
  const [visible, setVisible] = useState(true);
  useEffect(() => {
    const on = () => setVisible(document.visibilityState === "visible");
    on();
    document.addEventListener("visibilitychange", on);
    return () => document.removeEventListener("visibilitychange", on);
  }, []);
  return visible;
}

/**
 * Deep research (S5-4): queue a run, list own runs, poll the open run's progress and show its checked result.
 * Requests are made only while this tab panel is shown and the browser tab is visible (`live`).
 */
export function DeepResearchTab({ active }: { active: boolean }) {
  const visible = useDocumentVisible();
  const live = active && visible;

  const [question, setQuestion] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const [runs, setRuns] = useState<DeepRunSummary[] | null>(null);
  const [listError, setListError] = useState<string | null>(null);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [detail, setDetail] = useState<DeepRun | null>(null);
  const [detailError, setDetailError] = useState<string | null>(null);
  const [saveStates, setSaveStates] = useState<Record<string, SaveState>>({});
  const libraryLoaded = useRef(false);
  const detailRef = useRef<HTMLDivElement | null>(null);
  const questionRef = useRef<HTMLTextAreaElement | null>(null);

  const loadList = useCallback(
    (signal?: AbortSignal) =>
      deepApi.list(signal).then(
        (list) => {
          setRuns(list);
          setListError(null);
          // Open the newest run the first time the list arrives.
          setSelectedId((cur) => cur ?? list[0]?.id ?? null);
        },
        (e: unknown) => {
          if (!signal?.aborted) setListError(e instanceof ApiError ? e.message : uz.research.loadError);
        },
      ),
    [],
  );

  // (Re)load the list whenever the panel becomes live: statuses may have changed while it was hidden.
  useEffect(() => {
    if (!live) return;
    const ctrl = new AbortController();
    void loadList(ctrl.signal);
    if (!libraryLoaded.current) {
      libraryLoaded.current = true;
      api
        .library("apa")
        .then((lib) =>
          setSaveStates(Object.fromEntries(lib.items.filter((i) => i.doi).map((i) => [`doi:${i.doi}`, "saved" as const]))),
        )
        .catch(() => undefined);
    }
    return () => ctrl.abort();
  }, [live, loadList]);

  // Poll the open run until it is done or failed. Stops while not live and on unmount / selection change.
  const selectedFinal = detail !== null && detail.id === selectedId && !isActive(detail.status);
  useEffect(() => {
    if (!selectedId || !live || selectedFinal) return;
    const ctrl = new AbortController();
    let timer: ReturnType<typeof setTimeout> | undefined;
    const tick = async () => {
      try {
        const d = await deepApi.get(selectedId, ctrl.signal);
        if (ctrl.signal.aborted) return;
        setDetail(d);
        setDetailError(null);
        setRuns((rs) => rs?.map((r) => (r.id === d.id && r.status !== d.status ? { ...r, status: d.status } : r)) ?? rs);
        if (isActive(d.status)) timer = setTimeout(tick, POLL_MS);
      } catch (e) {
        if (ctrl.signal.aborted) return;
        if (e instanceof ApiError && e.status === 404) {
          setRuns((rs) => rs?.filter((r) => r.id !== selectedId) ?? rs);
          setSelectedId(null);
          setDetail(null);
          setListError(e.message);
          return;
        }
        setDetailError(e instanceof ApiError ? e.message : uz.research.loadError);
        timer = setTimeout(tick, POLL_MS * 3); // back off on errors
      }
    };
    void tick();
    return () => {
      ctrl.abort();
      if (timer) clearTimeout(timer);
    };
  }, [selectedId, live, selectedFinal]);

  const othersActive = (runs ?? []).some((r) => r.id !== selectedId && isActive(r.status));
  useEffect(() => {
    if (!live || !othersActive) return;
    const ctrl = new AbortController();
    const id = setInterval(() => void loadList(ctrl.signal), LIST_POLL_MS);
    return () => {
      clearInterval(id);
      ctrl.abort();
    };
  }, [live, othersActive, loadList]);

  function select(id: string, scroll = false) {
    if (id !== selectedId) {
      setSelectedId(id);
      setDetail((d) => (d?.id === id ? d : null));
      setDetailError(null);
    }
    if (scroll && window.matchMedia("(max-width: 899px)").matches) {
      requestAnimationFrame(() => detailRef.current?.scrollIntoView({ block: "start" }));
    }
  }

  const normalized = normalize(question);
  const canSubmit = normalized.length >= MIN_LEN && normalized.length <= MAX_LEN && !submitting;

  async function submit() {
    setSubmitting(true);
    setFormError(null);
    setNotice(null);
    try {
      const r = await deepApi.create(normalized);
      const item: DeepRunSummary = { id: r.id, question: normalized, status: r.status, created_at: new Date().toISOString() };
      setRuns((rs) => [item, ...(rs ?? []).filter((x) => x.id !== r.id)]);
      select(r.id);
      setQuestion("");
      setNotice(t.queued);
    } catch (e) {
      setFormError(e instanceof ApiError ? e.message : uz.research.loadError);
    } finally {
      setSubmitting(false);
    }
  }

  async function remove(run: DeepRunSummary) {
    const status = run.id === detail?.id ? detail.status : run.status;
    if (!window.confirm(isActive(status) ? t.confirmRemoveActive : t.confirmRemove)) return;
    try {
      await deepApi.remove(run.id);
      setRuns((rs) => rs?.filter((r) => r.id !== run.id) ?? rs);
      if (selectedId === run.id) {
        setSelectedId(null);
        setDetail(null);
      }
      setListError(null);
    } catch (e) {
      setListError(e instanceof ApiError ? e.message : uz.research.loadError);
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

  function retry(q: string) {
    setQuestion(q);
    setNotice(null);
    questionRef.current?.focus();
    questionRef.current?.scrollIntoView({ block: "center" });
  }

  const selected = runs?.find((r) => r.id === selectedId) ?? null;
  const shownDetail = detail && detail.id === selectedId ? detail : null;

  return (
    <div className="tab-body">
      <section className="card" aria-labelledby="deep-title">
        <h2 id="deep-title">{t.title}</h2>
        <p className="muted small">{t.intro}</p>
        <form
          className="tool-form"
          onSubmit={(e) => {
            e.preventDefault();
            if (canSubmit) void submit();
          }}
        >
          <label className="field">
            {t.question}
            <textarea
              ref={questionRef}
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              placeholder={t.questionPlaceholder}
              rows={3}
              maxLength={MAX_LEN}
              required
              onKeyDown={submitOnModEnter}
              aria-describedby="deep-question-note deep-question-count deep-question-hint"
              data-testid="deep-question"
            />
          </label>
          <InputAids
            hintId="deep-question-hint"
            examples={t.examples}
            disabled={submitting}
            onPick={(text) => {
              setQuestion(text);
              questionRef.current?.focus();
            }}
            testId="deep-examples"
          />
          <div className={styles.formNotes}>
            <p id="deep-question-note" className={styles.bgNote}>
              <span aria-hidden="true">⏱</span> {t.backgroundNote} {t.privacyNote}
            </p>
            <span id="deep-question-count" className="muted small">
              {t.counter(normalized.length, MAX_LEN)}
            </span>
          </div>
          <div className={styles.formActions}>
            <button type="submit" className="ai-action" disabled={!canSubmit} data-testid="deep-submit">
              <IconSparkle size={15} />
              {submitting ? t.submitting : t.submit}
            </button>
            {!submitting && normalized.length < MIN_LEN && <span className="muted small">{t.questionNeed}</span>}
          </div>
        </form>
        {formError && (
          <p className="error" role="alert" data-testid="deep-form-error">
            {formError}
          </p>
        )}
        {notice && (
          <CheckChip kind="ok" role="status">
            {notice}
          </CheckChip>
        )}
      </section>

      <div className={styles.layout}>
        <section className={`card ${styles.runsCard}`} aria-labelledby="deep-runs-title">
          <div className={styles.runsHead}>
            <h2 id="deep-runs-title">{t.runsTitle}</h2>
            <button type="button" className="secondary small-button" onClick={() => void loadList()} data-testid="deep-refresh">
              {t.refresh}
            </button>
          </div>
          {listError && (
            <p className="error small" role="alert">
              {listError}
            </p>
          )}
          {runs === null ? (
            !listError && <p className="muted small">{t.runsLoading}</p>
          ) : runs.length === 0 ? (
            <p className="muted small">{t.runsEmpty}</p>
          ) : (
            <ul className={styles.runList} data-testid="deep-runs">
              {runs.map((r) => {
                const status = r.id === shownDetail?.id ? shownDetail.status : r.status;
                const isSel = r.id === selectedId;
                return (
                  <li key={r.id} className={isSel ? `${styles.runItem} ${styles.runSelected}` : styles.runItem}>
                    <button
                      type="button"
                      className={styles.runOpen}
                      onClick={() => select(r.id, true)}
                      aria-current={isSel ? "true" : undefined}
                      aria-label={t.openRun(r.question)}
                      data-testid="deep-run"
                    >
                      <span className={styles.runQuestion}>{r.question}</span>
                      <span className={styles.runMeta}>
                        <StatusChip status={status} />
                        <span className={styles.runDate}>{formatTime(r.created_at)}</span>
                      </span>
                    </button>
                    <button
                      type="button"
                      className={`link small danger-link ${styles.runRemove}`}
                      onClick={() => void remove(r)}
                      aria-label={t.removeLabel(r.question)}
                      data-testid="deep-remove"
                    >
                      {t.remove}
                    </button>
                  </li>
                );
              })}
            </ul>
          )}
        </section>

        <div className={styles.detailCol} ref={detailRef}>
          {!selectedId ? (
            runs && runs.length > 0 && <p className={`muted ${styles.placeholder}`}>{t.selectHint}</p>
          ) : shownDetail ? (
            <DeepRunDetail
              run={shownDetail}
              detailError={detailError}
              saveStates={saveStates}
              onSave={(w) => void save(w)}
              onRetry={retry}
            />
          ) : (
            <section className="card" aria-busy="true">
              {selected && <h2 className={styles.detailTitle}>{selected.question}</h2>}
              {detailError ? (
                <p className="error" role="alert">
                  {detailError}
                </p>
              ) : (
                <p className="muted">{t.detailLoading}</p>
              )}
            </section>
          )}
        </div>
      </div>
    </div>
  );
}
