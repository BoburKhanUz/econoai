// Topic titles of a topic proposal (research/topics.py asks for «## 1. Mavzu nomi» headings), UX-1.

/** Titles of the numbered «## n. …» headings, without markdown emphasis or [n] citation markers. */
export function topicTitles(text: string): string[] {
  const out: string[] = [];
  for (const line of text.split("\n")) {
    const m = /^\s{0,3}#{2,4}\s*\d{1,2}\s*[.)]\s*(.+?)\s*#*\s*$/.exec(line);
    if (!m) continue;
    const title = m[1]
      .replace(/\[\d+(?:\s*[,–-]\s*\d+)*\]/g, "")
      .replace(/[*_`]+/g, "")
      .replace(/^[«"“]+|[»"”]+$/g, "")
      .replace(/\s+/g, " ")
      .trim();
    if (title.length >= 3 && !out.includes(title)) out.push(title);
  }
  return out;
}
