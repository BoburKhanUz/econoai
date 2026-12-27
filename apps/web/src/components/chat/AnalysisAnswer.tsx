import { RunCard } from "@/components/analysis/RunCard";
import { AiSteps } from "@/components/chat/AiSteps";
import { uz } from "@/i18n/uz";
import type { ClarifyData, DataToolData } from "@/lib/api";
import { answerSteps } from "@/lib/answerSteps";
import type { UIMessage } from "@/lib/turnView";

const t = uz.chat;

/** Official statistics the program loaded for the question, each linked to its source. */
function Indicators({ data }: { data: DataToolData }) {
  if (data.indicators.length === 0) return null;
  return (
    <section aria-label={t.indicators}>
      <p className="answer-sub">{t.indicators}</p>
      <ul className="indicators">
        {data.indicators.map((i) => (
          <li key={`${i.source}:${i.id}`} data-testid="indicator">
            <span className="badge badge-source">{t.indicatorSources[i.source] ?? i.source}</span>{" "}
            {i.url ? (
              <a href={i.url} target="_blank" rel="noreferrer noopener">
                {i.name}
              </a>
            ) : (
              i.name
            )}
            {i.unit && <span className="muted">, {i.unit}</span>}
          </li>
        ))}
      </ul>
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
              <button type="button" className="chip-button" onClick={() => onOption(o)} data-testid="clarify-option">
                {o}
              </button>
            </li>
          ))}
        </ul>
      )}
    </>
  );
}

/** An analysis: the steps, the statistics that were loaded for it (if any), then the run card — the computed table and
 * chart and the checked interpretation. When the run was deleted, only the stored text is left. */
export function AnalysisAnswer({ m, onOption }: { m: UIMessage; onOption?: (option: string) => void }) {
  const view = m.analysis;
  if (m.tool_data?.kind === "clarify")
    return (
      <div className="tool-answer" data-testid="analysis-answer">
        <AiSteps steps={answerSteps(m)} />
        <Clarify data={m.tool_data} onOption={onOption} />
      </div>
    );
  const data = m.tool_data?.kind === "data" ? m.tool_data : null;
  return (
    <div className="tool-answer" data-testid="analysis-answer">
      {view && <AiSteps steps={answerSteps(m)} />}
      {data && <Indicators data={data} />}
      {view?.run && <RunCard run={view.run} live={view.live ?? undefined} busy={view.streaming} inChat />}
      {!view && (
        <>
          <div className="msg-body">{m.content}</div>
          <p className="muted small">{t.runDeleted}</p>
        </>
      )}
    </div>
  );
}
