import { Fragment, type ReactNode } from "react";

import { Highlighted } from "@/components/analysis/RunCard";

/** Same marker syntax as the backend checker (`app/references/review.py`): [1], [2, 3], [3–5]. */
const MARKER = /\[(\d{1,3}(?:\s*[,;–-]\s*\d{1,3})*)\]/g;

export interface CitedTextLabels {
  invalidMarker: string;
  unverifiedNumber: string;
  citeTitle: (n: number) => string;
}

function Marker({ body, nSources, prefix, labels }: { body: string; nSources: number; prefix: string; labels: CitedTextLabels }) {
  // Keep separators as written; link each number that is in the source list, flag the others.
  const parts = body.split(/(\d+)/);
  return (
    <span className="cite-group">
      [
      {parts.map((p, i) => {
        if (!/^\d+$/.test(p)) return <Fragment key={i}>{p}</Fragment>;
        const n = Number(p);
        return n >= 1 && n <= nSources ? (
          <a key={i} href={`#${prefix}${n}`} className="cite-link" title={labels.citeTitle(n)} data-testid="cite">
            {p}
          </a>
        ) : (
          <mark key={i} className="unverified" title={labels.invalidMarker} data-testid="cite-invalid">
            {p}
          </mark>
        );
      })}
      ]
    </span>
  );
}

function Inline({
  text,
  nSources,
  prefix,
  unverified,
  labels,
}: {
  text: string;
  nSources: number;
  prefix: string;
  unverified: string[];
  labels: CitedTextLabels;
}) {
  const out: ReactNode[] = [];
  let last = 0;
  for (const m of text.matchAll(MARKER)) {
    if (m.index > last) {
      out.push(<Highlighted key={`t${last}`} text={text.slice(last, m.index)} unverified={unverified} title={() => labels.unverifiedNumber} />);
    }
    out.push(<Marker key={`m${m.index}`} body={m[1]} nSources={nSources} prefix={prefix} labels={labels} />);
    last = m.index + m[0].length;
  }
  if (last < text.length) {
    out.push(<Highlighted key={`t${last}`} text={text.slice(last)} unverified={unverified} title={() => labels.unverifiedNumber} />);
  }
  return <>{out}</>;
}

/**
 * AI text with `## ` headings rendered as headings, [n] markers linked to `#{prefix}{n}` (numbers outside
 * the source list flagged) and unverified numbers highlighted. Works on partial (streaming) text too.
 */
export function CitedText({
  text,
  nSources,
  prefix,
  unverified = [],
  labels,
}: {
  text: string;
  nSources: number;
  prefix: string;
  unverified?: string[];
  labels: CitedTextLabels;
}) {
  const blocks = text.split(/\n\s*\n/).filter((b) => b.trim());
  return (
    <div className="cited-text">
      {blocks.map((block, bi) => {
        const lines = block.split("\n");
        const nodes: ReactNode[] = [];
        let para: string[] = [];
        const flush = (key: string) => {
          if (!para.length) return;
          nodes.push(
            <p key={key}>
              <Inline text={para.join("\n")} nSources={nSources} prefix={prefix} unverified={unverified} labels={labels} />
            </p>,
          );
          para = [];
        };
        lines.forEach((line, li) => {
          const h = /^\s*#{1,6}\s+(.*)$/.exec(line);
          if (h) {
            flush(`p${bi}-${li}`);
            nodes.push(
              <h3 key={`h${bi}-${li}`}>
                <Inline text={h[1].replace(/\*\*/g, "")} nSources={nSources} prefix={prefix} unverified={unverified} labels={labels} />
              </h3>,
            );
          } else {
            para.push(line);
          }
        });
        flush(`p${bi}-end`);
        return <Fragment key={bi}>{nodes}</Fragment>;
      })}
    </div>
  );
}
