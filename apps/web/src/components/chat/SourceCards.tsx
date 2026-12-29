import { uz } from "@/i18n/uz";

const f = uz.chat.found;

export interface SourceCard {
  n: number;
  title: string;
  sub: string;
}

/** Cards on a row; with more sources than that the last card opens the full list. */
const ROW = 3;

/** The sources of an answer as compact cards, the cited ones first. A card opens the full list at its source. */
export function SourceCards({
  cards,
  cited,
  label,
  onOpen,
}: {
  cards: SourceCard[];
  cited: number[];
  label: string;
  /** the source to show in the full list */
  onOpen: (n: number) => void;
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
              onClick={() => onOpen(c.n)}
              title={c.title}
              data-testid={last ? "sources-more" : "source-card"}
            >
              <span className="source-card-title">{c.title}</span>
              <span className="source-card-sub">{last ? f.more(more) : [c.n, c.sub].filter(Boolean).join(" · ")}</span>
            </button>
          </li>
        );
      })}
    </ul>
  );
}
