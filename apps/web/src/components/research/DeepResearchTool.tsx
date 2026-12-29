"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import { deepProgress, DeepStages, formatTime, liveText, StatusChip } from "@/components/research/deepParts";
import { DeepReport } from "@/components/research/DeepReport";
import { Examples } from "@/components/research/parts";
import { CheckChip } from "@/components/ui/ai";
import { IconDocument, IconMore, IconRefresh, IconStop } from "@/components/ui/icons";
import { Menu } from "@/components/ui/Menu";
import { PromptBox } from "@/components/ui/PromptBox";
import { ToolPage } from "@/components/ui/ToolPage";
import { uz } from "@/i18n/uz";
import { api, ApiError } from "@/lib/api";
import { deepApi, isActive, type DeepRun, type DeepRunSummary } from "@/lib/deepResearch";
import { setHash } from "@/lib/hash";
import { saveFile } from "@/lib/saveFile";

const t = uz.research.deep;
const HASH = "chuqur";
const MIN_LEN = 10;
const MAX_LEN = 1000;
/** Poll the open run, or every active run on the start page, while it is queued or running. */
const POLL_MS = 3000;

const normalize = (s: string) => s.split(/\s+/).filter(Boolean).join(" ");
const errorText = (e: unknown) => (e instanceof ApiError ? e.message : uz.research.loadError);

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

/** A queued or running job: what is done, what is going on and how much is left. */
function ActiveRun({
  run,
  detail,
  onStop,
  onOpen,
}: {
  run: DeepRunSummary;
  detail: DeepRun | null;
  onStop: () => void;
  onOpen?: () => void;
}) {
  const progress = detail ? deepProgress(detail) : { done: 0, of: 1 };
  return (
    <div className="rs-job" aria-busy="true">
      <div className="rs-job-head">
        {onOpen ? (
          <button
            type="button"
            className="rs-job-title"
            onClick={onOpen}
            aria-label={t.openRun(run.question)}
            data-testid="deep-run"
          >
            {run.question}
          </button>
        ) : (
          <strong className="rs-job-title">{t.status[detail?.status ?? run.status]}</strong>
        )}
        {onOpen && <StatusChip status={detail?.status ?? run.status} />}
      </div>
      {detail ? <DeepStages run={detail} /> : <p className="muted">{t.detailLoading}</p>}
      {(detail?.status ?? run.status) === "queued" && (
        <p className="muted small">
          {t.liveQueued}. {t.queuedWait}
        </p>
      )}
      <progress className="rs-job-bar" value={progress.done} max={progress.of} aria-label={t.stagesLabel} />
      <p className="sr-only" role="status" aria-live="polite" data-testid="deep-live">
        {detail && liveText(detail)}
      </p>
      <div className="rs-job-foot">
        <button type="button" className="ghost" onClick={onStop} aria-label={t.stopLabel(run.question)} data-testid="deep-remove">
          <IconStop size={16} />
          {t.stopRun}
        </button>
        {detail?.status === "running" && <span>{t.stageCount(progress.done + 1, progress.of)}</span>}
      </div>
    </div>
  );
}

/**
 * Deep research (S5-4): the start page queues a run and lists own runs, `#chuqur/<id>` opens one.
 * Requests are made only while this tool is shown and the browser tab is visible (`live`).
 */
export function DeepResearchTool({ active, runId }: { active: boolean; runId: string | null }) {
  const visible = useDocumentVisible();
  const live = active && visible;

  const [question, setQuestion] = useState("");
  const questionRef = useRef<HTMLTextAreaElement | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const [runs, setRuns] = useState<DeepRunSummary[] | null>(null);
  const [listError, setListError] = useState<string | null>(null);
  const [details, setDetails] = useState<Record<string, DeepRun>>({});
  const [detailError, setDetailError] = useState<string | null>(null);
  const [downloading, setDownloading] = useState(false);
  /** a failed download or removal */
  const [actionError, setActionError] = useState<string | null>(null);

  // What is shown about one run does not belong to the next one (state adjusted during render, not in an effect).
  const [shownId, setShownId] = useState(runId);
  if (shownId !== runId) {
    setShownId(runId);
    setDetailError(null);
    setActionError(null);
  }

  const loadList = useCallback(
    (signal?: AbortSignal) =>
      deepApi.list(signal).then(
        (list) => {
          setRuns(list);
          setListError(null);
        },
        (e: unknown) => {
          if (!signal?.aborted) setListError(errorText(e));
        },
      ),
    [],
  );

  // (Re)load the list whenever the tool becomes live: statuses may have changed while it was hidden.
  useEffect(() => {
    if (!live) return;
    const ctrl = new AbortController();
    void loadList(ctrl.signal);
    return () => ctrl.abort();
  }, [live, loadList]);

  const forget = useCallback((id: string) => {
    setRuns((rs) => rs?.filter((r) => r.id !== id) ?? rs);
    setDetails((m) => Object.fromEntries(Object.entries(m).filter(([k]) => k !== id)));
  }, []);

  // Runs to follow: the open one until it is final, or every active one of the start page.
  const openDetail = runId ? (details[runId] ?? null) : null;
  const followed = (
    runId
      ? openDetail && !isActive(openDetail.status)
        ? []
        : [runId]
      : (runs ?? []).filter((r) => isActive(r.status)).map((r) => r.id)
  ).join(" ");
  useEffect(() => {
    if (!live || !followed) return;
    const ctrl = new AbortController();
    let timer: ReturnType<typeof setTimeout> | undefined;
    const load = async (id: string): Promise<boolean> => {
      try {
        const d = await deepApi.get(id, ctrl.signal);
        if (ctrl.signal.aborted) return true;
        setDetails((m) => ({ ...m, [id]: d }));
        setRuns((rs) => rs?.map((r) => (r.id === id && r.status !== d.status ? { ...r, status: d.status } : r)) ?? rs);
        return true;
      } catch (e) {
        if (ctrl.signal.aborted) return true;
        // Deleted meanwhile, or the address holds no run id: back to the start page.
        if (e instanceof ApiError && (e.status === 404 || e.status === 422)) {
          forget(id);
          setListError(e.message);
          if (id === runId) setHash(HASH);
          return true;
        }
        setDetailError(errorText(e));
        return false;
      }
    };
    const tick = async () => {
      const ok = (await Promise.all(followed.split(" ").map(load))).every(Boolean);
      if (ctrl.signal.aborted) return;
      if (ok) setDetailError(null);
      timer = setTimeout(tick, ok ? POLL_MS : POLL_MS * 3); // back off on errors
    };
    void tick();
    return () => {
      ctrl.abort();
      if (timer) clearTimeout(timer);
    };
  }, [live, followed, runId, forget]);

  if (!active) return null;

  const normalized = normalize(question);
  const tooShort = normalized.length < MIN_LEN;

  async function submit() {
    setSubmitting(true);
    setFormError(null);
    setNotice(null);
    try {
      const r = await deepApi.create(normalized);
      const item: DeepRunSummary = { id: r.id, question: normalized, status: r.status, created_at: new Date().toISOString() };
      setRuns((rs) => [item, ...(rs ?? []).filter((x) => x.id !== r.id)]);
      setQuestion("");
      setNotice(t.queued);
    } catch (e) {
      setFormError(errorText(e));
    } finally {
      setSubmitting(false);
    }
  }

  async function remove(run: DeepRunSummary) {
    const status = details[run.id]?.status ?? run.status;
    if (!window.confirm(isActive(status) ? t.confirmRemoveActive : t.confirmRemove)) return;
    try {
      await deepApi.remove(run.id);
      forget(run.id);
      setNotice(null);
      setListError(null);
      if (runId === run.id) setHash(HASH);
    } catch (e) {
      (runId ? setActionError : setListError)(errorText(e));
    }
  }

  async function downloadWord(run: DeepRun) {
    setDownloading(true);
    setActionError(null);
    try {
      saveFile(
        await api.reportDocx({
          title: run.question.slice(0, 300),
          author: "",
          style: "apa",
          sections: [{ kind: "research", run_id: run.id, heading: "" }],
          references: [],
          include_software: true,
        }),
      );
    } catch (e) {
      setActionError(errorText(e));
    } finally {
      setDownloading(false);
    }
  }

  function retry(q: string) {
    setQuestion(q);
    setNotice(null);
    setHash(HASH, true);
    requestAnimationFrame(() => questionRef.current?.focus());
  }

  if (runId) {
    const summary = openDetail ?? runs?.find((r) => r.id === runId) ?? null;
    const done = openDetail?.status === "done" && openDetail.result ? openDetail : null;
    return (
      <ToolPage
        key="run"
        title={summary?.question ?? t.detailLoading}
        wide={done !== null}
        actions={
          <>
            <a href={`#${HASH}`} className="ghost" data-testid="deep-all">
              {t.allRuns}
            </a>
            {done && (
              <button
                type="button"
                className="ghost"
                onClick={() => void downloadWord(done)}
                disabled={downloading}
                title={t.wordLabel}
                data-testid="deep-word"
              >
                <IconDocument size={16} />
                {downloading ? t.wordWorking : t.word}
              </button>
            )}
            {summary && !isActive(summary.status) && (
              <Menu label={t.more} trigger={<IconMore size={18} />} className="menu-end" testId="deep-more">
                <button type="button" onClick={() => void remove(summary)} data-testid="deep-remove">
                  {t.remove}
                </button>
              </Menu>
            )}
          </>
        }
      >
        <div className="rs-deep-detail" data-testid="deep-detail">
          {(actionError ?? detailError) && (
            <p className="error" role="alert">
              {actionError ?? detailError}
            </p>
          )}
          {!openDetail ? (
            !detailError && <p className="muted">{t.detailLoading}</p>
          ) : done?.result ? (
            <DeepReport run={done} result={done.result} />
          ) : openDetail.status === "failed" ? (
            <>
              <div className="error" role="alert" data-testid="deep-error">
                <span>
                  <strong>{t.failedTitle}.</strong> {openDetail.error ?? uz.research.loadError}
                </span>
                <button type="button" className="secondary small-button" onClick={() => retry(openDetail.question)}>
                  {t.retry}
                </button>
              </div>
              <DeepStages run={openDetail} />
            </>
          ) : (
            <>
              <ActiveRun run={openDetail} detail={openDetail} onStop={() => void remove(openDetail)} />
              {(openDetail.progress?.sub_questions ?? []).length > 0 && (
                <section aria-labelledby="deep-sub-title">
                  <h2 className="block-title" id="deep-sub-title">
                    {t.subQuestions}
                  </h2>
                  <ol className="rs-plain-numbers">
                    {openDetail.progress?.sub_questions?.map((q, i) => (
                      <li key={i}>{q}</li>
                    ))}
                  </ol>
                </section>
              )}
              <p className="muted small">
                {t.created(formatTime(openDetail.created_at))}
                {openDetail.updated_at && `. ${t.updated(formatTime(openDetail.updated_at))}`}
              </p>
            </>
          )}
        </div>
      </ToolPage>
    );
  }

  const running = (runs ?? []).filter((r) => isActive(r.status));
  const earlier = (runs ?? []).filter((r) => !isActive(r.status));
  const composer = (
    <>
      <PromptBox
        value={question}
        onChange={setQuestion}
        onSubmit={() => void submit()}
        placeholder={t.questionPlaceholder}
        label={t.question}
        busy={submitting}
        blocked={tooShort}
        maxLength={MAX_LEN}
        sendLabel={t.submit}
        fieldRef={questionRef}
        testId="deep-question"
        sendTestId="deep-submit"
        tools={
          <span className="rs-bar-note">
            {question.length > MAX_LEN * 0.8 ? t.counter(question.length, MAX_LEN) : t.timeNote}
          </span>
        }
      />
      <p className="rs-ask-note">{question.trim() !== "" && tooShort ? t.questionNeed : t.privacyNote}</p>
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
    </>
  );

  return (
    <ToolPage key="start" title={uz.research.heads.deep} composer={composer}>
      {runs !== null && running.length === 0 && (
        <Examples
          items={t.examples}
          onPick={(text) => {
            setQuestion(text);
            questionRef.current?.focus();
          }}
          testId="deep-examples"
        />
      )}
      {listError && (
        <p className="error" role="alert">
          {listError}
        </p>
      )}
      {detailError && running.length > 0 && (
        <p className="error" role="alert">
          {detailError}
        </p>
      )}
      {runs === null && !listError && <p className="muted small">{t.runsLoading}</p>}
      {running.length > 0 && (
        <ul className="rs-jobs" aria-label={t.activeTitle} data-testid="deep-active">
          {running.map((r) => (
            <li key={r.id}>
              <ActiveRun
                run={r}
                detail={details[r.id] ?? null}
                onStop={() => void remove(r)}
                onOpen={() => setHash(`${HASH}/${r.id}`, true)}
              />
            </li>
          ))}
        </ul>
      )}
      {earlier.length > 0 && (
        <section aria-labelledby="deep-runs-title">
          <div className="rs-runs-head">
            <h2 id="deep-runs-title">{t.runsTitle}</h2>
            <button
              type="button"
              className="prompt-icon"
              onClick={() => void loadList()}
              aria-label={t.refresh}
              title={t.refresh}
              data-testid="deep-refresh"
            >
              <IconRefresh size={16} />
            </button>
          </div>
          <ul className="rs-runs" data-testid="deep-runs">
            {earlier.map((r) => (
              <li key={r.id}>
                <button
                  type="button"
                  className="rs-run-open"
                  onClick={() => setHash(`${HASH}/${r.id}`, true)}
                  aria-label={t.openRun(r.question)}
                  data-testid="deep-run"
                >
                  {r.question}
                </button>
                <StatusChip status={r.status} />
                <time dateTime={r.created_at}>{formatTime(r.created_at).slice(0, 10)}</time>
                <button
                  type="button"
                  className="link small"
                  onClick={() => void remove(r)}
                  aria-label={t.removeLabel(r.question)}
                  data-testid="deep-remove"
                >
                  {t.remove}
                </button>
              </li>
            ))}
          </ul>
        </section>
      )}
    </ToolPage>
  );
}
