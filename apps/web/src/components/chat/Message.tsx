import { AiSteps } from "@/components/chat/AiSteps";
import { AnalysisAnswer } from "@/components/chat/AnalysisAnswer";
import { AnswerActions } from "@/components/chat/AnswerActions";
import { MarketChart } from "@/components/chat/MarketChart";
import { DocumentsAnswer, SearchAnswer } from "@/components/chat/SourcedAnswer";
import { Caret, ModelBadge } from "@/components/ui/ai";
import { IconChart, IconDocument } from "@/components/ui/icons";
import type { SavedWorks } from "@/components/useSavedWorks";
import { uz } from "@/i18n/uz";
import { answerBlocks } from "@/lib/answerBlocks";
import { answerSteps } from "@/lib/answerSteps";
import { plainMath } from "@/lib/plainMath";
import { uzbekLetters } from "@/lib/uzbekLetters";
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

/** A plain answer. Display only: LaTeX becomes plain text, headings and **bold** are bold, | tables | are tables; the
 * stored text is unchanged. */
function AnswerText({ text }: { text: string }) {
  return answerBlocks(text).map((b, i) =>
    b.kind === "text" ? (
      <Inline key={i} text={b.text} />
    ) : (
      <div key={i} className="table-wrap answer-table">
        <table className="data-table">
          <thead>
            <tr>
              {b.header.map((c, j) => (
                <th key={j} scope="col" className={b.right[j] ? "num" : undefined}>
                  <Inline text={c} />
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {b.rows.map((r, k) => (
              <tr key={k}>
                {r.map((c, j) => (
                  <td key={j} className={b.right[j] ? "num" : undefined}>
                    <Inline text={c} />
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    ),
  );
}

function Inline({ text }: { text: string }) {
  const parts = uzbekLetters(plainMath(text))
    .replace(/^#{1,6}\s+(.+?)\s*#*$/gm, (_, title: string) => `**${title.replaceAll("**", "")}**`)
    .replace(/^(\s*)[*-]\s+/gm, "$1•\u00a0")
    .split(/\*\*([^*\n]+?)\*\*/); // odd indexes are the bold contents
  return parts.map((part, i) => (i % 2 ? <strong key={i}>{part}</strong> : <Linked key={i} text={part} />));
}

/** Links of the program to an indicator it used. A link a model wrote may be invented, so it stays text. */
function Linked({ text }: { text: string }) {
  return text.split(/\[([^\]\n]+\]\((?:https:\/\/siat\.stat\.uz\/data\/\d+\/|https:\/\/lex\.uz\/docs\/-\d+))\)/).map((part, i) => {
    if (i % 2 === 0) return part;
    const [label, href] = part.split("](");
    return (
      <a key={i} href={href} target="_blank" rel="noreferrer">
        {label}
      </a>
    );
  });
}

/** Why the answer is not complete. An analysis says it in its own place. */
function Problem({ m }: { m: UIMessage }) {
  if (m.streaming || m.status === "complete") return null;
  const reason = m.errorMessage ?? (m.error_code && t.errorCodes[m.error_code]);
  return (
    <p className="error msg-error" role="alert">
      {t.status[m.status]}
      {reason && `: ${reason}`}
    </p>
  );
}

/** What wrote the text (on this computer or in the cloud) and how long it took. A run shows its model itself. */
function Meta({ m }: { m: UIMessage }) {
  if (!m.provider || m.streaming || m.analysis) return null;
  return (
    <p className="msg-meta">
      {m.locality && <ModelBadge locality={m.locality} testId="msg-locality" />}
      <span>
        {m.provider} · {m.model}
      </span>
      {m.latency_ms !== null && <span>{(m.latency_ms / 1000).toFixed(1)} s</span>}
    </p>
  );
}

interface Props {
  m: UIMessage;
  saved: SavedWorks;
  /** Answers the AI's clarifying question; given only for the last message. */
  onOption?: (option: string) => void;
  /** null until the conversation is stored */
  conversationId: string | null;
  /** Has this answer written again; given only for the last one. */
  onRewrite?: () => void;
}

function Answer({ m, saved, onOption }: Pick<Props, "m" | "saved" | "onOption">) {
  // Targets of the [n] links: unique per answer, so [1] never jumps to another answer's source.
  const prefix = `src-${m.key ?? m.id}-`;
  switch (toolOf(m)) {
    case "data":
      return <AnalysisAnswer m={m} onOption={onOption} />;
    case "search":
      return (
        <>
          <SearchAnswer m={m} prefix={prefix} saved={saved} />
          <Problem m={m} />
        </>
      );
    case "documents":
      return (
        <>
          <DocumentsAnswer m={m} prefix={prefix} />
          <Problem m={m} />
        </>
      );
    case "chat":
    case "market":
    case "practice":
      return (
        <>
          <AiSteps steps={answerSteps(m)} running={!!m.streaming} />
          {m.tool_data?.kind === "market" && m.tool_data.curves && <MarketChart data={m.tool_data} curves={m.tool_data.curves} />}
          {/* e.g. why a confidential conversation does not search the web */}
          {m.route?.note && (
            <p className="muted small" data-testid="route-note">
              {m.route.note}
            </p>
          )}
          {(m.content || m.streaming) && (
            <div className="msg-body">
              {m.content ? <AnswerText text={m.content} /> : <Working label={t.thinking} />}
              {m.streaming && m.content && <Caret />}
            </div>
          )}
          {/* A model wrote it and no document, article or statistics stands behind it. */}
          {toolOf(m) === "chat" && m.provider && m.content && !m.streaming && (
            <p className="muted small" data-testid="unsourced">
              {t.unsourced}
            </p>
          )}
          <Problem m={m} />
        </>
      );
    case null:
      return (
        <>
          {m.streaming && (
            <div className="msg-body" data-testid="choosing">
              <Working label={t.choosing} />
            </div>
          )}
          <Problem m={m} />
        </>
      );
  }
}

/** The first line of an answer, before there is any step or text. */
function Working({ label }: { label: string }) {
  return (
    <span className="working" role="status">
      <span className="spinner" aria-hidden="true" />
      {label}
    </span>
  );
}

export function Message({ m, saved, onOption, conversationId, onRewrite }: Props) {
  const question = m.role === "user";
  // the AI asked back: the answer is still to come, there is nothing to copy or to write again
  const finished = !question && !m.streaming && m.tool_data?.kind !== "clarify";
  return (
    <article className={`msg msg-${m.role}`} data-testid={`msg-${m.role}`}>
      <div className="msg-inner">
        <div className="sr-only">{question ? t.you : t.assistant}</div>
        {question ? <Question m={m} /> : <Answer m={m} saved={saved} onOption={onOption} />}
        {finished && (
          <footer className="answer-foot">
            <AnswerActions m={m} conversationId={conversationId} onRewrite={toolOf(m) === "market" ? undefined : onRewrite} />
            <Meta m={m} />
          </footer>
        )}
      </div>
    </article>
  );
}
