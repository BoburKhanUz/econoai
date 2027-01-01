"""Does the cited source really say it? (ADR-045)

The check of [n] markers tells that a source exists, not that it holds the claim: on 2026-12-31 gemma4:e4b
gave two findings of the article about Nigeria to the one about Nepal, and the answer still passed. Here every
cited claim is compared by meaning (the local embedding model, any language) with the sentences of all sources
the model read. A marker is moved only when the cited work is far from the claim and another one is clearly
closer; a claim far from the work it cites is reported. The text of the claim is never changed.

A paragraph often opens with a general sentence («raqamli texnologiyalar logistikani yaxshilaydi [6]») that
many works are close to. When the same work surely supports the rest of the paragraph, it stays there unless
the work is far from the sentence too.

This is closeness of meaning, not proof: a wrong direction («oshiradi» for «kamaytiradi») or a dropped
condition is not seen. The limits below come from 83 cited claims of 13 real answers, see the ADR."""

import re
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from typing import Any

import numpy as np

from app.references.review import MARKER, expand_marker

WEAK = 0.52  # below it the source does not seem to speak about the claim
ENOUGH = 0.65  # the cited source speaks about the claim: another one may be closer only by its language
FOUND = 0.58  # needed from the source a marker is moved to
MARGIN = 0.05  # ...and how much closer it must be
MIN_CLAIM = 25  # characters
CLAIM_SHOWN = 160
BATCH = 16

Embed = Callable[[list[str]], list[list[float]]]

_SENTENCE_END = re.compile(r"(?<=[.!?…])\s+(?=[\"«“(*]*[A-ZА-ЯЎҚҒҲ0-9])")
_MARKUP = re.compile(r"\*+|^\s*(?:[•-]|#{1,6}|\d+[.)])\s+")


class TooSlow(Exception):
    pass


@dataclass
class Claim:
    text: str
    cited: list[int]
    start: int  # of the marker in the answer
    end: int


@dataclass
class Support:
    checked: int = 0
    moved: list[dict[str, Any]] = field(default_factory=list)  # claim, from, to
    weak: list[dict[str, Any]] = field(default_factory=list)  # claim, cited

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def sentences(text: str) -> list[str]:
    return [s for line in text.splitlines() for s in _SENTENCE_END.split(line.strip()) if s.strip()]


def claims(answer: str, known: set[int]) -> list[Claim]:
    """What stands before each marker, back to the previous marker or the beginning of the sentence."""
    out = []
    for line in re.finditer(r"[^\n]+", answer):
        begin = 0
        for m in MARKER.finditer(line[0]):
            before = line[0][begin : m.start()].rstrip()
            text = _MARKUP.sub("", _SENTENCE_END.split(before)[-1]).strip(" ,;:")
            begin = m.end()
            cited = sorted(set(expand_marker(m[1])))
            if len(text) >= MIN_CLAIM and cited and known.issuperset(cited):
                out.append(Claim(text, cited, line.start() + m.start(), line.start() + m.end()))
    return out


def _embed(embed: Embed, texts: list[str], deadline: float) -> np.ndarray:
    out: list[list[float]] = []
    for i in range(0, len(texts), BATCH):
        if time.monotonic() > deadline:
            raise TooSlow
        out += embed(texts[i : i + BATCH])
    v = np.asarray(out, dtype=float)
    return v / np.maximum(np.linalg.norm(v, axis=1, keepdims=True), 1e-12)


def check_support(
    answer: str, sources: dict[int, list[str]], embed: Embed, seconds: float
) -> tuple[str, Support]:
    """The answer with misplaced markers moved, and what was found. `sources`: texts of each numbered source.
    Raises TooSlow when the time is over (the answer then stays as it is and is not called checked)."""
    found = claims(answer, set(sources))
    report = Support(checked=len(found))
    if not found:
        return answer, report
    parts = [(n, s) for n, texts in sources.items() for t in texts for s in _units(t)]
    vectors = _embed(embed, [c.text for c in found] + [s for _, s in parts], time.monotonic() + seconds)
    near = vectors[: len(found)] @ vectors[len(found) :].T
    owner = np.array([n for n, _ in parts])
    scores = [{n: float(row[owner == n].max(initial=0.0)) for n in sources} for row in near]
    held = {  # (paragraph, source): this source surely speaks here
        (answer.count("\n", 0, c.start), n)
        for c, score in zip(found, scores, strict=True)
        for n in c.cited
        if score[n] >= ENOUGH
    }
    edits = []
    for c, score in zip(found, scores, strict=True):
        own = max(score[n] for n in c.cited)
        best = max(score, key=lambda n: score[n])
        shown = c.text if len(c.text) <= CLAIM_SHOWN else c.text[:CLAIM_SHOWN].rsplit(" ", 1)[0] + "…"
        line = answer.count("\n", 0, c.start)
        stays = own >= ENOUGH or (own >= WEAK and any((line, n) in held for n in c.cited))
        if not stays and score[best] >= FOUND and score[best] - own >= MARGIN:
            report.moved.append({"claim": shown, "from": c.cited, "to": best})
            edits.append((c.start, c.end, f"[{best}]"))
        elif own < WEAK:
            report.weak.append({"claim": shown, "cited": c.cited})
    for start, end, marker in reversed(edits):
        answer = answer[:start] + marker + answer[end:]
    return answer, report


def _units(text: str) -> list[str]:
    """Sentences, and pairs of neighbours: a claim often joins two of them."""
    s = sentences(text)
    return [*s, *(f"{a} {b}" for a, b in zip(s, s[1:], strict=False))]
