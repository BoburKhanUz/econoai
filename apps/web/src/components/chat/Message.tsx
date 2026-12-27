import { AnalysisAnswer } from "@/components/chat/AnalysisAnswer";
import { DocumentsAnswer, SearchAnswer } from "@/components/chat/SourcedAnswer";
import { AiMark, Caret, ModelBadge, StreamingDots } from "@/components/ui/ai";
import { IconAlert, IconChart, IconDocument } from "@/components/ui/icons";
import type { SavedWorks } from "@/components/useSavedWorks";
import { uz } from "@/i18n/uz";
import { plainMath } from "@/lib/plainMath";
import { toolOf, type UIMessage } from "@/lib/turnView";

const t = uz.chat;

/** The user's question with what was attached to it. */
function Question({ m }: { m: UIMessage }) {
  return (
    <>
      {m.dataset && (
        <div className="msg-dataset" data-testid="msg-dataset">
          <IconChart size={13} />
          <span className="sr-only">{t.attachedLabel}: </span>
          <span className="attachment-title">{m.dataset.title}</span>
        </div>
      )}
      {m.documents?.map((d) => (
        <div key={d.id} className="msg-dataset" data-testid="msg-doc">
          <IconDocument size={13} />
          <span className="sr-only">{t.attachedLabel}: </span>
          <span className="attachment-title">{d.title}</span>
        </div>
      ))}
      <div className="msg-body">{m.content}</div>
    </>
  );
}

/** Model, time and (for an incomplete answer) the reason. An analysis shows these in its own steps and card. */
function Meta({ m }: { m: UIMessage }) {
  if (!m.provider && m.status === "complete") return null;
  return (
    <div className="msg-meta">
      {m.locality && <ModelBadge locality={m.locality} testId="msg-locality" />}
      {m.provider && (
        <span>
          {m.provider} · {m.model}
        </span>
      )}
      {m.latency_ms !== null && <span>{(m.latency_ms / 1000).toFixed(1)} s</span>}
      {m.status !== "complete" && !m.streaming && (
        <span className="error msg-error" role="alert">
          <IconAlert size={13} />
          {t.status[m.status]}
          {": "}
          {m.errorMessage ?? (m.error_code && t.errorCodes[m.error_code]) ?? ""}
        </span>
      )}
    </div>
  );
}

interface Props {
  m: UIMessage;
  saved: SavedWorks;
  /** Answers the AI's clarifying question; given only for the last message. */
  onOption?: (option: string) => void;
}

function Answer({ m, saved, onOption }: Props) {
  // Targets of the [n] links: unique per answer, so [1] never jumps to another answer's source.
  const prefix = `src-${m.key ?? m.id}-`;
  switch (toolOf(m)) {
    case "data":
      return <AnalysisAnswer m={m} onOption={onOption} />;
    case "search":
      return (
        <>
          <SearchAnswer m={m} prefix={prefix} saved={saved} />
          <Meta m={m} />
        </>
      );
    case "documents":
      return (
        <>
          <DocumentsAnswer m={m} prefix={prefix} />
          <Meta m={m} />
        </>
      );
    case "chat":
      return (
        <>
          {/* e.g. why a confidential conversation does not search the web */}
          {m.route?.note && (
            <p className="muted small" data-testid="route-note">
              {m.route.note}
            </p>
          )}
          <div className="msg-body">
            {/* display only: LaTeX the model wrote is shown as plain text; the stored message is unchanged */}
            {plainMath(m.content)}
            {m.streaming && (m.content ? <Caret /> : <StreamingDots label={t.thinking} />)}
          </div>
          <Meta m={m} />
        </>
      );
    case null:
      return (
        <>
          {m.streaming && (
            <div className="msg-body" data-testid="choosing">
              <StreamingDots label={t.choosing} />
            </div>
          )}
          <Meta m={m} />
        </>
      );
  }
}

export function Message({ m, saved, onOption }: Props) {
  return (
    <article className={`msg msg-${m.role}`} data-testid={`msg-${m.role}`}>
      {m.role === "assistant" && <AiMark size="md" />}
      <div className="msg-inner">
        <div className="msg-who">{m.role === "user" ? t.you : t.assistant}</div>
        {m.role === "user" ? <Question m={m} /> : <Answer m={m} saved={saved} onOption={onOption} />}
      </div>
    </article>
  );
}
