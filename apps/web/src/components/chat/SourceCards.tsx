import { uz } from "@/i18n/uz";

const f = uz.chat.found;

export interface SourceCard {
  n: number;
  title: string;
  sub: string;
  /** the place in the document, above the title */
  place?: string;
}

/** Cards on a row; with more sources than that the last card opens the full list. */
const ROW = 3;

/** The sources of an answer as compact cards, the cited ones first. A card opens the full list at its source. */
export function SourceCards({
  cards,
  cited,
  label,
  onOpen,
  onMore = onOpen,
}: {
  cards: SourceCard[];
  cited: number[];
  label: string;
  /** the source to show in the full list */
  onOpen: (n: number) => void;
  /** the last card of a longer list; it opens the list, too, when a card itself opens something else */
  onMore?: (n: number) => void;
}) {
  const first = [...cards.filter((c) => cited.includes(c.n)), ...cards.filter((c) => !cited.includes(c.n))];
  const more = cards.length > ROW ? cards.length - ROW + 1 : 0;
  return (
    <ul className="source-cards" aria-label={label}>
      {first.slice(0, ROW).map((c, i) => {
        const last = more > 0 && i === ROW - 1;
        return (
          <li key={c.n}>
            <button
              type="button"
              className="source-card"
              onClick={() => (last ? onMore : onOpen)(c.n)}
              title={c.title}
              data-testid={last ? "sources-more" : "source-card"}
            >
              {c.place && <span className="source-card-place">{c.place}</span>}
              <span className="source-card-title">{c.title}</span>
              <span className="source-card-sub">{last ? f.more(more) : [!c.place && c.n, c.sub].filter(Boolean).join(" · ")}</span>
            </button>
          </li>
        );
      })}
    </ul>
  );
}
