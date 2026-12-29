import { Fragment, type ReactNode } from "react";

import { Highlighted } from "@/components/analysis/RunCard";

/** Same marker syntax as the backend checker (`app/references/review.py`): [1], [2, 3], [3–5]. */
const MARKER = /\[(\d{1,3}(?:\s*[,;–-]\s*\d{1,3})*)\]/g;

export interface OpenMarker {
  n: number;
  /** the line of the answer up to and including the marker: tells it from the other markers of the source */
  upTo: string;
}

export interface CitedTextLabels {
  invalidMarker: string;
  unverifiedNumber: string;
  citeTitle: (n: number) => string;
  /** Title of the [R] marker (computed analysis result); only used when `resultHref` is given. */
  resultTitle?: string;
  /** Text of that marker («R» when omitted). */
  resultMarker?: string;
  /** What to show for source n instead of its number, e.g. its page. */
  citeText?: (n: number) => string;
}

const RESULT = /\[R\]/; // not global: .test() must not keep state between calls
const BOLD = /\*\*([^*\n]+?)\*\*/; // a closed **bold** pair; an unclosed one (while streaming) stays as typed
// A closed *italic* pair (not part of **bold**, not "2*3" or "4 * 5"); unclosed ones stay as typed.
const ITALIC = /(?<![*\p{L}\p{N}])\*(?![\s*])([^*\n]+?)(?<![\s*])\*(?![*\p{L}\p{N}])/u;
const BOLD_LINE = /^\s*\*\*([^*\n]+?)\*\*:?\s*$/; // a whole line in bold, used by models as a heading

function Marker({
  body,
  upTo,
  nSources,
  prefix,
  labels,
  onCite,
  current,
}: {
  body: string;
  /** the line of the answer up to and including this marker */
  upTo: string;
  nSources: number;
  prefix: string;
  labels: CitedTextLabels;
  onCite?: (n: number, upTo: string) => void;
  /** the marker whose source is open beside the page */
  current?: OpenMarker | null;
}) {
  // Keep separators as written; link each number that is in the source list, flag the others.
  const parts = body.split(/(\d+)/);
  const { citeText } = labels;
  if (citeText) {
    const numbers = parts.filter((p) => /^\d+$/.test(p)).map(Number);
    // a range [2–4] names the sources between its ends too
    const all = /^\d+\s*[–-]\s*\d+$/.test(body) ? Array.from({ length: Math.max(0, numbers[1] - numbers[0]) + 1 }, (_, i) => numbers[0] + i) : numbers;
    const seen = new Set<string>();
    return (
      <span className="cite-group">
        {all.map((n) => {
          const known = n >= 1 && n <= nSources;
          const text = known ? citeText(n) : `[${n}]`;
          // two passages of one page are one place for the reader
          if (seen.has(text)) return null;
          seen.add(text);
          return known ? (
            <a
              key={n}
              href={`#${prefix}${n}`}
              className="cite-link cite-page"
              title={labels.citeTitle(n)}
              aria-expanded={current?.n === n && current.upTo === upTo}
              onClick={(e) => {
                e.preventDefault();
                onCite?.(n, upTo);
              }}
              data-testid="cite"
            >
              {text}
            </a>
          ) : (
            <mark key={n} className="unverified" title={labels.invalidMarker} data-testid="cite-invalid">
              {text}
            </mark>
          );
        })}
      </span>
    );
  }
  return (
    <span className="cite-group">
      {/* brackets stay in the text for screen readers and copy-paste; numbers render as pills */}
      <span className="sr-only">[</span>
      {parts.map((p, i) => {
        if (!/^\d+$/.test(p)) return <Fragment key={i}>{p}</Fragment>;
        const n = Number(p);
        return n >= 1 && n <= nSources ? (
          <a
            key={i}
            href={`#${prefix}${n}`}
            className="cite-link"
            title={labels.citeTitle(n)}
            onClick={
              onCite &&
              ((e) => {
                e.preventDefault();
                onCite(n, upTo);
              })
            }
            data-testid="cite"
          >
            {p}
          </a>
        ) : (
          <mark key={i} className="unverified" title={labels.invalidMarker} data-testid="cite-invalid">
            {p}
          </mark>
        );
      })}
      <span className="sr-only">]</span>
    </span>
  );
}

function Inline(props: {
  text: string;
  /** what stands before `text` in the same line */
  before?: string;
  nSources: number;
  prefix: string;
  unverified: string[];
  labels: CitedTextLabels;
  resultHref?: string;
  onCite?: (n: number, upTo: string) => void;
  /** the marker whose source is open beside the page */
  current?: OpenMarker | null;
}) {
  const { text, resultHref, labels, before = "" } = props;
  const upToPart = (parts: string[], i: number) => before + parts.slice(0, i).join("");
  if (BOLD.test(text)) {
    const parts = text.split(new RegExp(BOLD.source, "g")); // odd indexes are the bold contents
    return (
      <>
        {parts.map((part, i) =>
          !part ? null : i % 2 ? (
            <strong key={i}>
              <Inline {...props} text={part} before={upToPart(parts, i)} />
            </strong>
          ) : (
            <Inline key={i} {...props} text={part} before={upToPart(parts, i)} />
          ),
        )}
      </>
    );
  }
  if (ITALIC.test(text)) {
    const parts = text.split(new RegExp(ITALIC.source, "gu")); // odd indexes are the italic contents
    return (
      <>
        {parts.map((part, i) =>
          !part ? null : i % 2 ? (
            <em key={i}>
              <Inline {...props} text={part} before={upToPart(parts, i)} />
            </em>
          ) : (
            <Inline key={i} {...props} text={part} before={upToPart(parts, i)} />
          ),
        )}
      </>
    );
  }
  if (resultHref && RESULT.test(text)) {
    const parts = text.split(RESULT);
    return (
      <>
        {parts.map((part, i) => (
          <Fragment key={i}>
            {i > 0 && (
              <a href={resultHref} className="cite-link cite-result" title={labels.resultTitle} data-testid="cite-result">
                <span className="sr-only">[</span>
                {labels.resultMarker ?? "R"}
                <span className="sr-only">]</span>
              </a>
            )}
            {part && <Inline {...props} text={part} before={upToPart(parts, i)} resultHref={undefined} />}
          </Fragment>
        ))}
      </>
    );
  }
  return <MarkedInline {...props} />;
}

function MarkedInline({
  text,
  before = "",
  nSources,
  prefix,
  unverified,
  labels,
  onCite,
  current,
}: {
  text: string;
  before?: string;
  nSources: number;
  prefix: string;
  unverified: string[];
  labels: CitedTextLabels;
  onCite?: (n: number, upTo: string) => void;
  /** the marker whose source is open beside the page */
  current?: OpenMarker | null;
}) {
  const out: ReactNode[] = [];
  let last = 0;
  for (const m of text.matchAll(MARKER)) {
    if (m.index > last) {
      out.push(<Highlighted key={`t${last}`} text={text.slice(last, m.index)} unverified={unverified} title={() => labels.unverifiedNumber} />);
    }
    last = m.index + m[0].length;
    const upTo = `${before}${text.slice(0, last)}`;
    out.push(<Marker key={`m${m.index}`} body={m[1]} upTo={upTo} nSources={nSources} prefix={prefix} labels={labels} onCite={onCite} current={current} />);
  }
  if (last < text.length) {
    out.push(<Highlighted key={`t${last}`} text={text.slice(last)} unverified={unverified} title={() => labels.unverifiedNumber} />);
  }
  return <>{out}</>;
}

/**
 * AI text with `## ` headings (and whole-line `**bold**` headings) rendered as headings, inline `**bold**` and `*italic*`, [n] markers linked to `#{prefix}{n}` (numbers outside
 * the source list flagged) and unverified numbers highlighted. Works on partial (streaming) text too.
 */
export function CitedText({
  text,
  nSources,
  prefix,
  unverified = [],
  labels,
  resultHref,
  onCite,
  current,
}: {
  text: string;
  nSources: number;
  prefix: string;
  unverified?: string[];
  labels: CitedTextLabels;
  resultHref?: string;
  /** Handles a click on [n] instead of the plain anchor (e.g. the target is folded away). */
  onCite?: (n: number, upTo: string) => void;
  /** the marker whose source is open beside the page */
  current?: OpenMarker | null;
}) {
  const blocks = text.split(/\n\s*\n/).filter((b) => b.trim());
  return (
    <div className="cited-text">
      {blocks.map((block, bi) => {
        const lines = block.split("\n");
        const nodes: ReactNode[] = [];
        let para: string[] = [];
        let items: string[] = [];
        const inline = (s: string) => (
          <Inline
            text={s}
            nSources={nSources}
            prefix={prefix}
            unverified={unverified}
            labels={labels}
            resultHref={resultHref}
            onCite={onCite}
            current={current}
          />
        );
        const flushList = (key: string) => {
          if (items.length) {
            nodes.push(
              <ul key={key}>
                {items.map((s, i) => (
                  <li key={i}>{inline(s)}</li>
                ))}
              </ul>,
            );
          }
          items = [];
        };
        const flush = (key: string) => {
          flushList(`u${key}`);
          if (!para.length) return;
          nodes.push(
            <p key={key}>{inline(para.join("\n"))}</p>,
          );
          para = [];
        };
        lines.forEach((line, li) => {
          const bullet = /^\s*[*•-]\s+(\S.*)$/.exec(line);
          const h = /^\s*#{1,6}\s+(.*)$/.exec(line) ?? BOLD_LINE.exec(line);
          if (h) {
            flush(`p${bi}-${li}`);
            nodes.push(
              <h3 key={`h${bi}-${li}`}>{inline(h[1].replace(/\*\*/g, ""))}</h3>,
            );
          } else if (bullet) {
            if (!items.length) flush(`p${bi}-${li}`);
            items.push(bullet[1]);
          } else {
            flushList(`l${bi}-${li}`);
            para.push(line);
          }
        });
        flush(`p${bi}-end`);
        return <Fragment key={bi}>{nodes}</Fragment>;
      })}
    </div>
  );
}
