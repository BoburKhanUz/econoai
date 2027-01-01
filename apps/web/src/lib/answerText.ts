// What «Nusxa» copies: the answer as plain text with its [n], then the sources it cites with the same numbers. Pure.

import { uz } from "@/i18n/uz";
import type { SearchToolData, Work } from "@/lib/api";
import { plainMath } from "@/lib/plainMath";
import { uzbekLetters } from "@/lib/uzbekLetters";
import { answerBlocks } from "@/lib/answerBlocks";
import { checkOf, type UIMessage } from "@/lib/turnView";
import { sourceName } from "@/lib/sourceName";

/** Tables with tabs between the cells: they become tables again in a spreadsheet, columns in a letter. */
const tabbed = (text: string) =>
  answerBlocks(text)
    .map((b) => (b.kind === "text" ? b.text : [b.header, ...b.rows].map((r) => r.join("\t")).join("\n")))
    .join("\n\n");

/** Light Markdown (headings, bold, * lists, tables, links) as plain text. */
const plain = (text: string) =>
  uzbekLetters(plainMath(tabbed(text)))
    .replace(/\[([^\]\n]+)\]\((https?:\/\/[^\s)]+)\)/g, "$1 ($2)")
    .replace(/^#{1,6}\s+/gm, "")
    .replace(/\*\*([^*\n]+?)\*\*/g, "$1")
    .replace(/^(\s*)\*\s+/gm, "$1- ")
    .trim();

function workLine({ n, work }: { n: number; work: Work }): string {
  const authors = work.authors.slice(0, 3).map((a) => a.name).join(", ") + (work.authors.length > 3 ? ` ${uz.search.etAl}` : "");
  const link = work.doi ? `https://doi.org/${work.doi}` : work.url;
  const parts = [authors && `${authors}${work.year ? ` (${work.year})` : ""}`, work.title, work.venue, !authors && work.year, link];
  return `[${n}] ${parts.filter(Boolean).join(". ")}`;
}

/** Works the text cites; when it cites none, those the AI read. */
const usedWorks = (d: SearchToolData, cited: number[]) => d.works.filter((w) => (cited.length ? cited.includes(w.n) : w.n <= d.summarized));

function sourceLines(m: UIMessage): string[] {
  const data = m.tool_data;
  const cited = checkOf(m)?.cited ?? [];
  switch (data?.kind) {
    case "search":
      return usedWorks(data, cited).map(workLine);
    case "documents":
      return data.sources
        .filter((s) => cited.length === 0 || cited.includes(s.n))
        .map((s) => `[${s.n}] ${[s.deleted ? uz.chat.deletedDocument : sourceName(s), s.page_label].filter(Boolean).join(", ")}`);
    case "data":
      return data.indicators.map((i) => [`${uz.chat.indicatorSources[i.source] ?? i.source}: ${i.name}`, i.url].filter(Boolean).join(". "));
    default:
      return [];
  }
}

export function answerText(m: UIMessage): string {
  const text = m.analysis?.live?.text || m.analysis?.run?.interpretation || m.content;
  const sources = sourceLines(m);
  return [plain(text), ...(sources.length ? [[uz.chat.copySources, ...sources].join("\n")] : [])].join("\n\n");
}
