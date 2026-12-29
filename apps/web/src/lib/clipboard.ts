const escapeHtml = (s: string) => s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");

/** Copies plain text; false when the browser refuses (no permission, or a page without HTTPS). */
export async function copyText(text: string): Promise<boolean> {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    return false;
  }
}

/** Copies [text, italic] segments, so the italics of a reference survive pasting into Word. */
export async function copySegments(segments: [string, boolean][]): Promise<boolean> {
  const plain = segments.map(([s]) => s).join("");
  const html = segments.map(([s, italic]) => (italic ? `<i>${escapeHtml(s)}</i>` : escapeHtml(s))).join("");
  try {
    const item = new ClipboardItem({
      "text/plain": new Blob([plain], { type: "text/plain" }),
      "text/html": new Blob([html], { type: "text/html" }),
    });
    await navigator.clipboard.write([item]);
    return true;
  } catch {
    return copyText(plain); // browsers without rich clipboard support
  }
}
