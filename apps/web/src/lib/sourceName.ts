import type { AskSource, SourceArticle } from "@/lib/askStream";
import { uz } from "@/i18n/uz";

const SHOWN_AUTHORS = 3;

export function authorsOf(a: SourceArticle): string {
  const shown = a.authors.slice(0, SHOWN_AUTHORS).join(", ");
  return a.authors.length > SHOWN_AUTHORS ? `${shown} ${uz.documents.andOthers}` : shown;
}

type Named = Pick<AskSource, "document_title" | "article">;

/** «Karimov A. Title // Collection» for a part of a collection of papers, else the title of the document. */
export function sourceName(s: Named): string {
  return s.article ? `${authorsOf(s.article)}. ${s.article.title} // ${s.document_title}` : s.document_title;
}
