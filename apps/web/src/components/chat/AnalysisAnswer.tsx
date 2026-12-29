import { RunCard } from "@/components/analysis/RunCard";
import { AiSteps } from "@/components/chat/AiSteps";
import { uz } from "@/i18n/uz";
import type { ClarifyData, DataToolData } from "@/lib/api";
import { answerSteps } from "@/lib/answerSteps";
import type { UIMessage } from "@/lib/turnView";

const t = uz.chat;

/** Official statistics the program loaded for the question, each linked to its source, and what to know about them. */
function Indicators({ data }: { data: DataToolData }) {
  if (data.indicators.length === 0 && data.notes.length === 0) return null;
  return (
    <section aria-label={t.indicators} className="answer-sources">
      {data.indicators.length > 0 && (
        <ul className="source-cards">
          {data.indicators.map((i) => {
            const card = (
              <>
                <span className="source-card-title">{i.name}</span>
                <span className="source-card-sub">
                  {[t.indicatorSources[i.source] ?? i.source, i.unit].filter(Boolean).join(" · ")}
                </span>
              </>
            );
            return (
              <li key={`${i.source}:${i.id}`} data-testid="indicator">
                {i.url ? (
                  <a className="source-card" href={i.url} target="_blank" rel="noreferrer noopener" title={i.name}>
                    {card}
                  </a>
                ) : (
                  <div className="source-card">{card}</div>
                )}
              </li>
            );
          })}
        </ul>
      )}
      {data.notes.map((n) => (
        <p key={n} className="answer-note" data-testid="data-note">
          {n}
        </p>
      ))}
    </section>
  );
}

/** The AI's question back to the user. The options are buttons only while the question waits for an answer. */
function Clarify({ data, onOption }: { data: ClarifyData; onOption?: (option: string) => void }) {
  return (
    <>
      <div className="msg-body" data-testid="clarify">
        {data.question}
      </div>
      {onOption && data.options.length > 0 && (
        <ul className="clarify-options" aria-label={t.clarifyOptions}>
          {data.options.map((o) => (
            <li key={o}>
              <button type="button" className="chip-start" onClick={() => onOption(o)} data-testid="clarify-option">
                {o}
              </button>
            </li>
          ))}
        </ul>
      )}
    </>
  );
}

/** An analysis: the steps, the run — the computed table and chart and the checked interpretation — and the statistics
 * that were loaded for it (if any). When the run was deleted, only the stored text is left. */
export function AnalysisAnswer({ m, onOption }: { m: UIMessage; onOption?: (option: string) => void }) {
  const view = m.analysis;
  const steps = <AiSteps steps={answerSteps(m)} running={!!m.streaming} />;
  if (m.tool_data?.kind === "clarify")
    return (
      <div className="tool-answer" data-testid="analysis-answer">
        {steps}
        <Clarify data={m.tool_data} onOption={onOption} />
      </div>
    );
  const data = m.tool_data?.kind === "data" ? m.tool_data : null;
  return (
    <div className="tool-answer" data-testid="analysis-answer">
      {view && steps}
      {/* the run shows the error of a live interpretation itself */}
      {view?.error && !view.streaming && !view.live?.error && (
        <p className="error msg-error" role="alert">
          {view.error}
        </p>
      )}
      {view?.run && <RunCard run={view.run} live={view.live ?? undefined} busy={view.streaming} inChat />}
      {!view && (
        <>
          <div className="msg-body">{m.content}</div>
          <p className="muted small">{t.runDeleted}</p>
        </>
      )}
      {data && <Indicators data={data} />}
    </div>
  );
}
