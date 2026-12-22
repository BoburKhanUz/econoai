"""Text cleaning for scholarly metadata (titles, venues, author names, abstracts).

Crossref, OpenAlex and Semantic Scholar return titles with HTML/JATS/MathML markup (`<i>`, `<sub>`,
`<scp>`, `<jats:p>`) and HTML entities, sometimes escaped twice (`&amp;amp;`). `clean_text` turns that into
plain text and is idempotent, so it is applied both when a connector builds a `Work` and again when a saved
reference is read back for formatting (old library rows stored before this cleaner render cleanly too).
"""

import re
from html import unescape

# Only well-formed entities (with the trailing ';'). html.unescape alone also decodes legacy entities
# without ';' ("&para", "&not", "&copy"), which would corrupt titles such as "R&D &notation".
_ENTITY = re.compile(r"&(?:#[0-9]{1,7}|#[xX][0-9a-fA-F]{1,6}|[A-Za-z][A-Za-z0-9]{1,31});")
# A tag starts with a letter (or '/'+letter) right after '<', so "p < 0.05" or "<0.1" are not tags.
_TAG = re.compile(r"</?([A-Za-z][\w.:-]*)(?:\s[^<>]*)?/?>")
# Inline formatting: removed without a space ("CO<sub>2</sub>" -> "CO2"). Anything else (paragraphs,
# titles, line breaks) is replaced with a space so words of adjacent blocks do not run together.
_INLINE = {
    "i", "b", "em", "strong", "sub", "sup", "scp", "sc", "span", "u", "tt", "font", "a", "small", "big",
    "s", "strike", "italic", "bold", "underline", "monospace", "roman", "sans-serif", "overline",
    "inline-formula", "math", "mi", "mo", "mn", "ms", "mtext", "mrow", "msub", "msup", "msubsup",
}  # fmt: skip
_INVISIBLE = re.compile(r"[\u0000-\u0008\u000b\u000c\u000e-\u001f\u007f\u00ad\u200b-\u200d\u2060\ufeff]")
MAX_UNESCAPE_PASSES = 3


def _unescape(text: str) -> str:
    """Decode entities until stable (double-escaped '&amp;amp;' -> '&'), at most a few passes."""
    for _ in range(MAX_UNESCAPE_PASSES):
        decoded = _ENTITY.sub(lambda m: unescape(m.group(0)), text)
        if decoded == text:
            break
        text = decoded
    return text


def _strip_tags(text: str) -> str:
    def repl(m: re.Match[str]) -> str:
        local = m.group(1).rsplit(":", 1)[-1].lower()
        return "" if local in _INLINE else " "

    return _TAG.sub(repl, text)


def clean_text(raw: str | None) -> str | None:
    """Plain text from metadata markup: entities decoded, tags dropped (their text kept), whitespace
    collapsed. Empty result -> None. clean_text(clean_text(x)) == clean_text(x)."""
    if not raw:
        return None
    text = _strip_tags(raw)
    # Escaped markup ("&lt;i&gt;Title&lt;/i&gt;") becomes real tags only after decoding: strip again.
    text = _strip_tags(_unescape(text))
    text = _INVISIBLE.sub("", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text or None


def clean_value(v: object) -> object:
    """Pydantic `mode="before"` helper: clean strings, pass anything else through unchanged."""
    return clean_text(v) if isinstance(v, str) else v
