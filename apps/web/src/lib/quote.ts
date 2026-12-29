// Finds, in a passage of a document, the sentence an answer took its claim from. Only what is really in both texts
// counts: the numbers of the claim, or most of its words when both are in one language. No clear match: nothing is
// marked, because a wrongly marked sentence would be worse than none. Pure functions.

const MARKER = /\[\d{1,3}(?:\s*[,;–-]\s*\d{1,3})*\]/g;
const SENTENCE_END = /(?<=[.!?…][»”")\]]?(?:\s*\[[\d,;–\s-]+\])*)\s+(?=[\p{Lu}\d«“"(])|\n+/u;
const NUMBER = /\d{1,3}(?:[  \u202f]\d{3})+(?:[.,]\d+)?|\d+(?:[.,]\d+)*/g;

export interface Part {
  text: string;
  marked: boolean;
}

/** One spelling for «2,1», «2.1», «1 200» and «1,200». */
function canonical(n: string): string {
  const joined = n.replace(/[  \u202f]/g, "");
  if (/^\d{1,3}(?:[.,]\d{3})+$/.test(joined)) return joined.replace(/[.,]/g, "");
  return joined.replace(",", ".").replace(/(\.\d*?)0+$/, "$1").replace(/\.$/, "");
}

const PERCENT = /^[\s-]*(?:%|foiz|percent|per cent|процент)/i;

/** Numbers that tell sentences apart: a single digit or a year is in too many of them, unless it is a percentage. */
function numbers(text: string): Set<string> {
  const found = new Set<string>();
  for (const m of text.matchAll(NUMBER)) {
    const n = canonical(m[0]);
    if (PERCENT.test(text.slice(m.index + m[0].length))) found.add(`${n}%`);
    if (!/^\d$/.test(n) && !/^(?:19|20)\d\d$/.test(n)) found.add(n);
  }
  return found;
}

/** Beginnings of the longer words: endings differ from sentence to sentence. */
function words(text: string): Set<string> {
  const plain = text.toLowerCase().replace(/[ʻʼ‘’'`]/g, "");
  return new Set((plain.match(/\p{L}{5,}/gu) ?? []).map((w) => w.slice(0, 5)));
}

const shared = (a: Set<string>, b: Set<string>) => [...a].filter((x) => b.has(x)).length;

const withoutMarkers = (s: string) => s.replace(MARKER, " ").replace(/\*/g, "");

/** The sentence a marker closes; `upTo`: the line of the answer up to and including the marker. */
export function claimAt(upTo: string): string {
  const said = upTo.split(SENTENCE_END).map(withoutMarkers).filter((s) => s.trim());
  return said.at(-1) ?? "";
}

/** The sentences of the answer that carry the marker [n]. */
export function claimOf(text: string, n: number): string {
  const has = (s: string) =>
    [...s.matchAll(MARKER)].some((m) => {
      const [from, to] = m[0].slice(1, -1).split(/[–-]/).map(Number);
      return to ? n >= from && n <= to : m[0].match(/\d+/g)!.map(Number).includes(n);
    });
  const claim = text.split(SENTENCE_END).filter((s) => s && has(s));
  return withoutMarkers(claim.join(" "));
}

/** The passage cut into parts; the sentences the claim rests on are marked. */
export function markClaim(passage: string, claim: string): Part[] {
  const parts: string[] = [];
  let last = 0;
  for (const m of passage.matchAll(new RegExp(SENTENCE_END.source, "gu"))) {
    parts.push(passage.slice(last, m.index + m[0].length));
    last = m.index + m[0].length;
  }
  parts.push(passage.slice(last));

  const wanted = numbers(claim);
  let scores = parts.map((p) => shared(wanted, numbers(p)));
  let best = Math.max(...scores);
  if (best === 0) {
    const topic = words(claim);
    scores = parts.map((p) => shared(topic, words(p)));
    best = Math.max(...scores);
    if (best < 3 || best < topic.size / 2) best = 0;
  }
  // the same number in many sentences does not say which one was meant
  const clear = best > 0 && scores.filter((x) => x === best).length <= 2;
  return parts.filter((p) => p).map((text) => ({ text, marked: clear && scores[parts.indexOf(text)] === best }));
}
