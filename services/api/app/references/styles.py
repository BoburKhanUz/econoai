"""Citation styles: APA 7 and GOST R 7.0.100-2018 (reference list entries).

Each formatter returns segments `(text, italic)` so the same output can be rendered as plain text, HTML or
DOCX runs. Titles keep the capitalization of the source metadata (case conversion is not reliable).
GOST labels follow the language of the cited work: Cyrillic titles get Russian labels (Т., №, С., [Б. м.]),
others Latin ones (Vol., No., P., [S. l.]). The access-date label is Uzbek ("murojaat sanasi"), matching
reference lists of Uzbek dissertations and the report language.
"""

import re
from datetime import date
from typing import Literal

from pydantic import BaseModel

from app.references.model import Name, Reference

Style = Literal["apa", "gost"]
STYLES: tuple[Style, ...] = ("apa", "gost")
Segment = tuple[str, bool]
DASH = ". – "


class Formatted(BaseModel):
    text: str
    segments: list[tuple[str, bool]]


def _join(segments: list[Segment]) -> Formatted:
    merged: list[Segment] = []
    for text, italic in segments:
        if not text:
            continue
        if merged and merged[-1][1] == italic:
            merged[-1] = (merged[-1][0] + text, italic)
        else:
            merged.append((text, italic))
    return Formatted(text="".join(t for t, _ in merged), segments=merged)


def _end(text: str, mark: str = ".") -> str:
    """Append a terminal mark unless the text already ends with punctuation."""
    text = text.rstrip()
    return text if text and text[-1] in ".?!" else text + mark


def doi_url(doi: str) -> str:
    return f"https://doi.org/{doi}"


def _iso_to_dmy(iso: str) -> str:
    try:
        return date.fromisoformat(iso[:10]).strftime("%d.%m.%Y")
    except ValueError:
        return iso


def _iso_to_apa(iso: str) -> str:
    try:
        d = date.fromisoformat(iso[:10])
    except ValueError:
        return iso
    return f"{d.strftime('%B')} {d.day}, {d.year}"


# ---------------------------------------------------------------- APA 7


def _apa_name(n: Name) -> str:
    ini = n.initials()
    return f"{n.family}, {ini}" if ini else n.family


def _apa_authors(names: list[Name]) -> str:
    """APA 7: up to 20 authors; 21+ -> first 19, an ellipsis, then the last one."""
    items = [_apa_name(n) for n in names]
    if len(items) == 1:
        return items[0]
    if len(items) <= 20:
        return ", ".join(items[:-1]) + ", & " + items[-1]
    return ", ".join(items[:19]) + ", . . . " + items[-1]


def _apa_editors(names: list[Name]) -> str:
    items = [f"{n.initials()} {n.family}".strip() for n in names]
    if len(items) == 1:
        joined = items[0]
    elif len(items) == 2:
        joined = f"{items[0]} & {items[1]}"
    else:
        joined = ", ".join(items[:-1]) + ", & " + items[-1]
    return f"{joined} ({'Ed.' if len(items) == 1 else 'Eds.'})"


def format_apa(ref: Reference) -> Formatted:
    year = f"({ref.year})" if ref.year else "(n.d.)"
    seg: list[Segment] = []
    title_italic = ref.type in ("book", "dataset", "other") or (ref.type == "paper" and not ref.container)
    if ref.authors or ref.organization:
        who = _apa_authors(ref.authors) if ref.authors else ref.organization or ""
        seg.append((f"{_end(who)} {year}. ", False))
        title = ref.full_title()
        if ref.medium:
            seg += [(title, title_italic), (f" [{ref.medium}]. ", False)]
        else:
            seg += [(_end(title), title_italic), (" ", False)]
    else:  # no author: the title moves to the author position
        seg += [(_end(ref.full_title()), title_italic), (f" {year}. ", False)]

    if ref.type == "article" and ref.container:
        seg.append((ref.container, True))
        if ref.volume:
            seg += [(", ", False), (ref.volume, True)]
        if ref.issue:
            seg.append((f"({ref.issue})", False))
        if ref.pages:
            seg.append((f", {ref.pages}", False))
        seg.append((". ", False))
    elif ref.type == "chapter" and ref.container:
        seg.append(("In ", False))
        if ref.editors:
            seg.append((f"{_apa_editors(ref.editors)}, ", False))
        seg.append((ref.container, True))
        seg.append((f" (pp. {ref.pages}). " if ref.pages else ". ", False))
        if ref.publisher:
            seg.append((f"{_end(ref.publisher)} ", False))
    elif ref.type == "paper" and ref.container:
        seg.append((ref.container, True))
        seg.append((". ", False))
    elif ref.type in ("book", "dataset", "paper", "other") and ref.publisher:
        if ref.publisher != ref.organization:
            seg.append((f"{_end(ref.publisher)} ", False))

    if ref.doi:
        seg.append((doi_url(ref.doi), False))
    elif ref.url:
        if ref.accessed:
            seg.append((f"Retrieved {_iso_to_apa(ref.accessed)}, from {ref.url}", False))
        else:
            seg.append((ref.url, False))
    out = _join(seg)
    return Formatted(text=out.text.rstrip(), segments=_rstrip(out.segments))


def _rstrip(segments: list[tuple[str, bool]]) -> list[tuple[str, bool]]:
    if segments:
        segments[-1] = (segments[-1][0].rstrip(), segments[-1][1])
    return segments


# ---------------------------------------------------------------- GOST R 7.0.100-2018


_CYRILLIC = re.compile(r"[А-Яа-яЁёЎўҚқҒғҲҳ]")


def _labels(ref: Reference) -> dict[str, str]:
    if _CYRILLIC.search(ref.title or ""):
        return {"vol": "Т.", "no": "№", "p": "С.", "sl": "[Б. м.]", "etal": "[и др.]", "ed": "под ред."}
    return {"vol": "Vol.", "no": "No.", "p": "P.", "sl": "[S. l.]", "etal": "[et al.]", "ed": "ed. by"}


def _gost_heading(n: Name) -> str:
    ini = n.initials()
    return f"{n.family}, {ini}" if ini else n.family


def _gost_resp(n: Name) -> str:
    return f"{n.initials()} {n.family}".strip()


def format_gost(ref: Reference) -> Formatted:
    lab = _labels(ref)
    parts: list[str] = []
    persons = ref.authors
    # Heading (first author) for 1-3 authors; 4 or more: entry starts with the title.
    head = _gost_heading(persons[0]) if 1 <= len(persons) <= 3 else ""
    if len(persons) <= 4:
        resp = ", ".join(_gost_resp(n) for n in persons)
    else:
        resp = ", ".join(_gost_resp(n) for n in persons[:3]) + f" {lab['etal']}"
    if not persons and ref.organization:
        resp = ref.organization

    title = ref.full_title(" : ").rstrip(". ")
    if ref.medium:
        title += f" : [{ref.medium}]"
    first = f"{_end(head)} {title}" if head else title
    if resp:
        first += f" / {resp}"
    parts.append(first)

    year = str(ref.year) if ref.year else ""
    if ref.type in ("article", "paper") and ref.container:
        source = f"// {ref.container.rstrip('. ')}"
        tail = [year] if year else []
        vol = f"{lab['vol']} {ref.volume}" if ref.volume else ""
        issue = f"{lab['no']} {ref.issue}" if ref.issue else ""
        vol_no = ", ".join(x for x in (vol, issue) if x)
        if vol_no:
            tail.append(vol_no)
        if ref.pages:
            tail.append(f"{lab['p']} {ref.pages}")
        parts[-1] += f" {source}"
        parts += tail
    elif ref.type == "chapter" and ref.container:
        container = ref.container.rstrip(". ")
        if ref.editors:
            container += f" / {lab['ed']} " + ", ".join(_gost_resp(n) for n in ref.editors)
        parts[-1] += f" // {container}"
        parts.append(_imprint(ref, lab, year))
        if ref.pages:
            parts.append(f"{lab['p']} {ref.pages}")
    else:
        if ref.publisher or year:
            parts.append(_imprint(ref, lab, year))

    if ref.doi:
        parts.append(f"DOI {ref.doi}")
    elif ref.url:
        url = f"URL: {ref.url}"
        if ref.accessed:
            url += f" (murojaat sanasi: {_iso_to_dmy(ref.accessed)})"
        parts.append(url)
    text = DASH.join(p.rstrip(". ") if not p.endswith(")") else p for p in parts if p).strip()
    text = _end(text) if not text.endswith(")") else text + "."
    return Formatted(text=text, segments=[(text, False)])


def _imprint(ref: Reference, lab: dict[str, str], year: str) -> str:
    if not ref.publisher:
        return year
    place = ref.place or lab["sl"]
    return f"{place} : {ref.publisher}" + (f", {year}" if year else "")


# ---------------------------------------------------------------- shared


def format_reference(ref: Reference, style: Style) -> Formatted:
    return format_apa(ref) if style == "apa" else format_gost(ref)


def apa_in_text(ref: Reference) -> str:
    """Parenthetical citation body: 'Sul, 2019', 'Combes & Ebeke, 2011', 'Pesaran et al., 2015'."""
    fam = [a.family for a in ref.authors]
    if not fam:
        lead = ref.organization or ref.full_title()
    elif len(fam) == 1:
        lead = fam[0]
    elif len(fam) == 2:
        lead = f"{fam[0]} & {fam[1]}"
    else:
        lead = f"{fam[0]} et al."
    return f"{lead}, {ref.year or 'n.d.'}"


def sort_key(ref: Reference) -> tuple[str, int, str]:
    """Alphabetical by first author (or organization / title), then year: the order of both lists."""
    lead = ref.authors[0].family if ref.authors else (ref.organization or ref.title)
    return (lead.casefold(), ref.year or 0, ref.title.casefold())
