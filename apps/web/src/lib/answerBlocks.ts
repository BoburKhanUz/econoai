// An answer as text and Markdown tables, for display and copying. Pure.

export type AnswerBlock =
  | { kind: "text"; text: string }
  | { kind: "table"; header: string[]; rows: string[][]; /** columns aligned to the right (numbers) */ right: boolean[] };

const RULE = /^\|?(\s*:?-{3,}:?\s*\|)+(\s*:?-{3,}:?\s*)?$/;

function cells(line: string): string[] {
  return line
    .trim()
    .replace(/^\||\|$/g, "")
    .split("|")
    .map((c) => c.trim());
}

/** A table needs its rule line («|---|---:|»): until it has arrived the lines stay text. */
export function answerBlocks(text: string): AnswerBlock[] {
  const lines = text.split("\n");
  const out: AnswerBlock[] = [];
  let plain: string[] = [];
  const flush = () => {
    const joined = plain.join("\n").replace(/^\n+|\n+$/g, "");
    if (joined) out.push({ kind: "text", text: joined });
    plain = [];
  };
  for (let i = 0; i < lines.length; i++) {
    if (!lines[i].trim().startsWith("|") || !RULE.test(lines[i + 1]?.trim() ?? "")) {
      plain.push(lines[i]);
      continue;
    }
    const header = cells(lines[i]);
    const right = cells(lines[i + 1]).map((c) => /^-+:$/.test(c));
    const rows: string[][] = [];
    for (i += 2; i < lines.length && lines[i].trim().startsWith("|"); i++) {
      const row = cells(lines[i]);
      rows.push(header.map((_, j) => row[j] ?? ""));
    }
    i--;

    flush();
    out.push({ kind: "table", header, rows, right });
  }
  // A text without tables is left exactly as it is.
  if (out.length === 0) return [{ kind: "text", text }];
  flush();
  return out;
}
