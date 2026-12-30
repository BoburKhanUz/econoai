"""Which found works a deep research report may use, and the official figures of the region it is about
(ADR-040).

The databases answer a query of common words with works on anything: «regional development factors Uzbekistan»
brought tourism, and the report on electronic business cited it. So the program, not the model, decides:
- a work must mention the subject of the question (`fits`);
- among those, works on the sub-question and on the place asked about come first (`choose`).

Figures of a region are read from SIAT by code and shown as a table. The language model neither supplies nor
repeats them, so it cannot get them wrong (rule 10).
"""

import asyncio
import logging
import math
import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from typing import Any

from app.connectors.types import Work
from app.connectors.uzbek import has_root, roots, to_latin
from app.datasets.declared_source import CC_BY_4_URL
from app.datasets.service import DatasetError
from app.datasources import siat_service
from app.datasources.siat import PAGE_URL, REPUBLIC, IndicatorData, SiatClient, SiatError

log = logging.getLogger(__name__)

NEAR = 60  # characters: the words of one name stand this close to each other
LOCAL_MAX = 4  # of the works of a section: the rest is kept for experience elsewhere
FIGURES_TIMEOUT = 40.0  # seconds for all indicators together
MAX_REGIONS = 3
YEARS_BACK = 5

# --- subject ----------------------------------------------------------------------------------------------

_ELECTRONIC = re.compile(r"\bele[ck]tron\w*\s+(?=[^\W\d_]{4,})", re.IGNORECASE)
# «e-commerce promotion» and «elektron biznesni rivojlantirish» name a measure, the subject is what is left.
_GENERIC = re.compile(
    r"\b(?:developments?|promotions?|growth|impacts?|effects?|influences?|factors?|strateg(?:y|ies)|measures?"
    r"|improvements?|efficiency|effectiveness|analysis|assessment|management|mechanisms?"
    r"|rivojlan\w*|takomillash\w*|samaradorli\w*|oshirish\w*|tahlil\w*|baholash\w*|ta['‘’ʻ]sir\w*"
    r"|chora(?:-|\s)tadbir\w*|omillar\w*|mexanizm\w*)\b",
    re.IGNORECASE,
)


# Subjects the real model misnamed (2026-12-30): «pul o‘tkazmalari» became «cash transfers», «social
# assistance» — another subject — and electronic business is written about mostly as e-commerce.
_KNOWN: tuple[tuple[str, tuple[str, ...], str | None], ...] = (
    (r"pul o'tkazma", ("remittances", "migrant remittances"), r"\b(?:conditional\s+)?cash\s+transfers?\b"),
    (r"elektron\s+(?:biznes|tijorat|savdo)", ("e-commerce", "e-business", "electronic commerce"), None),
)


def known_subject(name: str, english: list[str]) -> tuple[list[str], str | None]:
    """(English names, wrong name to replace in the searches) — the model's own names for other subjects."""
    latin = to_latin(name)
    for pattern, right, wrong in _KNOWN:
        if re.match(pattern, latin):
            return [*right, *([] if wrong else english)], wrong
    return english, None


def subject_names(names: list[str]) -> list[str]:
    """Names of the subject without words such as «development» — unless nothing else would be left."""
    out: list[str] = []
    for name in names:
        short = " ".join(_GENERIC.sub(" ", name).split())
        kept = short if roots(short) else " ".join(name.split())
        if kept and kept.casefold() not in (o.casefold() for o in out):
            out.append(kept)
    return out


def _name_roots(name: str) -> list[str]:
    return roots(_ELECTRONIC.sub("e-", name))


def mentions(text_latin: str, names: list[str]) -> bool:
    """One of the names occurs: its words stand together, not «digital … economic» at two ends of a text."""
    for name in names:
        rs = _name_roots(name)
        if not rs or not all(has_root(text_latin, r) for r in rs):
            continue
        if len(rs) == 1:
            return True
        # «e-» roots match several spellings and are single words, so only plain roots have positions.
        places = [
            [m.start() for m in re.finditer(rf"(?<![a-z']){re.escape(r)}", text_latin)]
            for r in rs
            if not r.startswith("e-")
        ]
        if len(places) < 2:
            return True
        if any(all(any(abs(p - q) <= NEAR for q in other) for other in places[1:]) for p in places[0]):
            return True
    return False


def text_of(w: Work) -> str:
    return to_latin(f"{w.title} {w.abstract or ''}")


def usable(names: list[str]) -> bool:
    """Words shorter than four letters («tax») cannot be recognised: then nothing is filtered."""
    return any(_name_roots(n) for n in names)


def fits(w: Work, names: list[str]) -> bool:
    return mentions(text_of(w), names)


# --- place ------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Region:
    code: str  # SOATO code, as in the SIAT files
    name: str
    english: str
    pattern: str  # every spelling, in Latin script (`to_latin`)


REGIONS: tuple[Region, ...] = (
    Region("1703", "Andijon viloyati", "Andijan", r"andi(?:j|zh)[ao]n"),
    Region("1706", "Buxoro viloyati", "Bukhara", r"bu(?:x|kh?)[ao]r[ao]"),
    Region("1708", "Jizzax viloyati", "Jizzakh", r"d?jiz+a(?:x|kh)"),
    Region("1710", "Qashqadaryo viloyati", "Kashkadarya", r"[qk]ash?[qk]ad[ae]r"),
    Region(
        "1712", "Navoiy viloyati", "Navoi", r"navo[iy]+\s+(?:viloyat|shah[ae]r|hudud|region|province|city)"
    ),
    Region("1714", "Namangan viloyati", "Namangan", r"namangan"),
    Region("1718", "Samarqand viloyati", "Samarkand", r"samar[qk]and"),
    Region("1722", "Surxondaryo viloyati", "Surkhandarya", r"sur(?:x|kh)[ao]nd[ae]r"),
    Region("1724", "Sirdaryo viloyati", "Syrdarya", r"s[iy]rd[ae]r"),
    Region("1727", "Toshkent viloyati", "Tashkent region", r"t[ao]shk[ea]nt\s+(?:viloyat|region|province)"),
    Region("1726", "Toshkent shahri", "Tashkent", r"t[ao]shk[ea]nt(?!\s+(?:viloyat|region|province))"),
    Region("1730", "Farg‘ona viloyati", "Fergana", r"f[ae]rg'?h?[ao]n"),
    Region("1733", "Xorazm viloyati", "Khorezm", r"(?:x|kh?)or[ae]zm"),
    Region("1735", "Qoraqalpog‘iston Respublikasi", "Karakalpakstan", r"[qk]ara[qk]alpa|qoraqalpo"),
)
_BY_CODE = {r.code: r for r in REGIONS}
_VALLEY = re.compile(r"f[ae]rg'?h?[ao]n\w*\s+(?:vodiy|valley)")
_UZBEK = re.compile(r"(?<![a-z'])(?:o'zbek|uzbek)")


def regions_in(text: str) -> list[Region]:
    latin = to_latin(text)
    if _VALLEY.search(latin):
        return [_BY_CODE[c] for c in ("1703", "1714", "1730")]
    return [r for r in REGIONS if re.search(rf"(?<![a-z']){r.pattern}", latin)]


def about_uzbekistan(text: str) -> bool:
    return bool(_UZBEK.search(to_latin(text)))


def place_label(w: Work, regions: list[Region]) -> str | None:
    """What the title and the abstract say about the place: a region that was asked about, or the country."""
    found = {r.code for r in regions_in(text_of(w))}
    named = [r.name for r in regions if r.code in found]
    if named:
        return ", ".join(named)
    others = [r.name for r in regions_in(text_of(w))]
    if len(others) == 1:  # one region studied: its result is not the country's
        return f"O‘zbekiston, {others[0]}"
    return "O‘zbekiston" if others or about_uzbekistan(text_of(w)) else None


# --- choice -----------------------------------------------------------------------------------------------


def core_queries(names_en: list[str], regions: list[Region], national: bool) -> list[str]:
    """Searches for the subject itself, besides the sub-questions: in the region, then in the country."""
    main = names_en[:2]
    if not main:
        return []
    out = [f"{main[0]} {r.english}" for r in regions[:MAX_REGIONS]]
    if regions or national:
        out += [f"{name} Uzbekistan" for name in main]
    return out or main[:1]


def with_subject(search_text: str, names_en: list[str], wrong: str | None = None) -> str:
    """«regional development factors Uzbekistan» without the subject finds works on anything."""
    if wrong and names_en:
        search_text = re.sub(wrong, names_en[0], search_text, flags=re.IGNORECASE)
    if not names_en or mentions(to_latin(search_text), names_en):
        return search_text
    return f"{names_en[0]} {search_text}"[:200]


def choose(
    works: list[Work],
    *,
    names: list[str],
    search_text: str,
    regions: list[Region],
    national: bool,
    used: Callable[[Work], int],
    limit: int,
) -> list[Work]:
    """The best works for one sub-question. All of them already fit the subject."""
    subject = {r for n in names for r in roots(n)}
    aspects = [r for r in roots(search_text) if r not in subject and not re.match(r"uzbek|region", r)]
    now = date.today().year

    def score(w: Work) -> float:
        text, title = text_of(w), to_latin(w.title)
        said = sum(has_root(text, r) for r in aspects) / len(aspects) if aspects else 0.0
        found = {r.code for r in regions_in(text)}
        place = 1.0 if any(r.code in found for r in regions) else 0.0
        if national or regions:
            place += 0.7 if about_uzbekistan(text) or found else 0.0
        if regions and found - {"1726"}:  # compares regions; Tashkent is named in many works on the country
            place += 0.8
        yearly = (w.cited_by or 0) / max(1, now + 1 - (w.year or 2000))
        cited = min(0.4, 0.2 * math.log10(1 + yearly))
        return said + place + (0.6 if mentions(title, names) else 0.0) + cited - 0.35 * used(w)

    ranked = sorted(works, key=lambda w: -round(score(w), 2))
    if not (regions or national):
        return ranked[:limit]
    here = [w for w in ranked if place_label(w, regions)]
    elsewhere = [w for w in ranked if not place_label(w, regions)]
    chosen = here[: min(LOCAL_MAX, limit)]
    chosen += elsewhere[: limit - len(chosen)]
    chosen += here[LOCAL_MAX : LOCAL_MAX + limit - len(chosen)]
    return [w for w in ranked if any(w is c for c in chosen)]


# --- official figures -------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Topic:
    words: str  # regular expression over the question in Latin script
    indicators: tuple[int, ...]  # the most telling first


# Every id was opened on the live SIAT portal on 2026-12-30 and has annual values of the Republic and of all
# 14 regions up to 2025, except 2833: e-commerce sales are published for the Republic only, and saying so
# matters more than leaving it out.
TOPICS: tuple[Topic, ...] = (
    Topic(r"elektron|raqamli|internet|onlayn|axborot|marketpleys", (2833, 1269, 1284, 1208)),
    Topic(r"turi[sz]|mehmonxona|sayyoh", (1223, 1239)),
    Topic(r"tadbirkor|biznes", (261, 264, 1840)),
    Topic(r"investi", (1328, 1959)),
    Topic(r"kambag'al|daromad|turmush|iste'mol|farovon", (3495, 329)),
    Topic(r"bandli|ishsiz|mehnat|ish o'rin", (1875, 532)),
    Topic(r"qishloq xo'jali|fermer|dehqon|agrar|chorva|paxta", (1439, 1454)),
    Topic(r"sanoat|ishlab chiqarish", (1178, 552)),
    Topic(r"eksport|import|tashqi savdo", (2362, 2360, 2361)),
    Topic(r"savdo", (2706, 2704)),
    Topic(r"qurilish", (2411, 2402)),
    Topic(r"xizmat", (1239, 1210)),
)
GENERAL = (660,)  # gross regional product per capita: the background of any regional question
MAX_INDICATORS = 5
_RATE = re.compile(r"jon boshiga|nisbatan|ulushi|daraja|sur'at|indeks|foiz")
_PLAIN = re.compile(r"\s*\((?!hududiy)[^)]*(?:yil|hudu|kesim|jami)[^)]*\)")


def indicators_for(question: str, subject: str) -> list[int]:
    """Indicators of the subject first, then of the rest of the question."""
    latin, main = to_latin(question), to_latin(subject)
    topics = [t for t in TOPICS if re.search(t.words, main)]
    topics += [t for t in TOPICS if t not in topics and re.search(t.words, latin)]
    ids: list[int] = []
    for t in topics:
        room = MAX_INDICATORS - len(GENERAL) - len(ids)
        ids += [i for i in t.indicators if i not in ids][:room]
    return [*ids, *GENERAL]


def figure_row(d: IndicatorData, regions: list[Region]) -> dict[str, Any] | None:
    """One indicator: the last year that every asked region has, and what the program computes from it — the
    place among the regions for a rate, the share of the Republic for a volume."""
    values: dict[str, dict[str, float]] = {}
    for r in d.rows:
        if r.value is not None and (r.code == REPUBLIC or r.code in _BY_CODE):
            values.setdefault(r.period, {})[r.code] = r.value
    asked = [r.code for r in regions]
    years = [y for y, v in values.items() if all(c in v for c in asked)]
    national = not years
    if national:  # published for the Republic only
        years = [y for y, v in values.items() if REPUBLIC in v]
    if not years or d.frequency != "A":
        return None
    year = max(years)
    now, before = values[year], values.get(str(int(year) - YEARS_BACK), {})
    unit = d.meta.get("unit", "")
    rate = bool(_RATE.search(to_latin(f"{d.name} {unit}")))
    whole = now.get(REPUBLIC)
    ranked = sorted((v for c, v in now.items() if c != REPUBLIC), reverse=True)
    cells = []
    for r in regions:
        v = now.get(r.code)
        cells.append(
            {
                "region": r.name,
                "value": v,
                "before": before.get(r.code),
                "rank": ranked.index(v) + 1 if rate and v is not None else None,
                "share": round(100 * v / whole, 1) if not rate and v is not None and whole else None,
            }
        )
    return {
        "id": d.id,
        "name": _PLAIN.sub("", d.name).strip(),
        "unit": unit.strip(),
        "url": PAGE_URL.format(id=d.id),
        "year": year,
        "before_year": str(int(year) - YEARS_BACK) if before else None,
        "republic": whole,
        "republic_before": before.get(REPUBLIC),
        "of": len(ranked) if not national else None,
        "national_only": national,
        "regions": cells,
        "retrieved_at": d.retrieved_at.isoformat(),
    }


def uz_number(v: float) -> str:
    """31551.9 → «31 551,9»."""
    return f"{v:,.10g}".replace(",", "\u00a0").replace(".", ",")


def figures_table(rows: list[dict[str, Any]], regions: list[str]) -> dict[str, Any]:
    """The same table for the site and the Word file: ready cells, one row for an indicator."""
    out = []
    for r in rows:

        def cell(value: float | None, before: float | None, extra: str = "", row: dict[str, Any] = r) -> str:
            if value is None:
                return "—"
            earlier = f"; {row['before_year']}-yilda {uz_number(before)}" if before is not None else ""
            return uz_number(value) + (f" ({extra})" if extra else "") + earlier

        unit = r["unit"].replace("`", "‘")
        named = to_latin(unit) in to_latin(r["name"])  # «…, 100 ta aholiga nisbatan» says it already
        cells = [r["name"] if named else f"{r['name']}, {unit}", r["year"]]
        for x in r["regions"]:
            extra = ""
            if x["rank"] is not None:
                extra = f"{r['of']} hudud ichida {x['rank']}-o‘rin"
            elif x["share"] is not None:
                extra = f"respublikaning {uz_number(x['share'])} foizi"
            cells.append(cell(x["value"], x["before"], extra))
        cells.append(cell(r["republic"], r["republic_before"]))
        out.append({"url": r["url"], "cells": cells})
    return {"header": ["Ko‘rsatkich", "Yil", *regions, "O‘zbekiston"], "rows": out}


def figures_notes(rows: list[dict[str, Any]]) -> list[str]:
    """What the reader has to know about the table."""
    out = []
    missing = [f"«{r['name']}»" for r in rows if r["national_only"]]
    if missing:
        out.append(f"{', '.join(missing)}: SIAT da faqat respublika bo‘yicha bor, hududlar kesimida yo‘q.")
    if any(x["rank"] is not None for r in rows for x in r["regions"]):
        out.append("O‘rin eng katta qiymatdan boshlab sanalgan. Ulush va o‘rinni dastur hisoblagan.")
    return out


async def regional_figures(
    question: str, subject: str, regions: list[Region], client: SiatClient | None = None
) -> dict[str, Any] | None:
    """Official figures of the regions (at most MAX_REGIONS), or None when SIAT gave none of them."""
    asked = regions[:MAX_REGIONS]
    client = client or siat_service.client_from_settings()
    deadline = asyncio.get_running_loop().time() + FIGURES_TIMEOUT

    async def one(i: int) -> dict[str, Any] | None:
        try:
            d, _ = await siat_service.fetch_indicator(client, i, deadline)
        except (DatasetError, SiatError, TimeoutError) as e:
            log.warning("deep_research: SIAT %s failed (%s)", i, type(e).__name__)
            return None
        return figure_row(d, asked)

    rows = [r for r in await asyncio.gather(*map(one, indicators_for(question, subject))) if r]
    if not any(not r["national_only"] for r in rows):
        return None
    names = [r.name for r in asked]
    return {
        "source": "siat",
        "publisher": "O‘zbekiston Respublikasi Milliy statistika qo‘mitasi",
        "license": "CC BY 4.0",
        "license_url": CC_BY_4_URL,
        "regions": names,
        "rows": rows,
        "table": figures_table(rows, names),
        "notes": figures_notes(rows),
        "retrieved_at": max(r["retrieved_at"] for r in rows),
    }
