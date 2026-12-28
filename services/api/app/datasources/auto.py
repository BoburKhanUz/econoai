"""Official data for a plain question: terms -> matching indicators -> one national annual dataset (ADR-029).

    terms = the language model names up to 3 indicators, the country and the years (JSON, nothing else)
    codes = deterministic code maps the names to World Bank codes / SIAT ids (`auto_match.py`)
    data  = the existing importers fetch them (cache, timeouts, stale-if-error, provenance, CC BY 4.0)

The model never supplies a code, a number or a URL, and only indicator codes are sent to the statistics APIs —
never the question. A term without a good enough match is an error with the closest names, not a guess.
"""

import asyncio
import hashlib
import json
import re
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

import pandas as pd
from pydantic import BaseModel, Field, ValidationError, field_validator, model_validator
from sqlalchemy import select

from app.datasets.declared_source import SIAT_PUBLISHER
from app.datasets.parsing import ColumnInfo, Parsed
from app.datasets.service import DatasetError, save_frame
from app.datasources import imf_service, siat_service
from app.datasources import service as wb_service
from app.datasources.auto_match import (
    CLOSE,
    COUNTRIES,
    DEFAULT_FROM,
    THRESHOLD,
    Concept,
    column_name,
    concepts_in,
    countries_to_compare,
    level_concept,
    match_concept,
    mentions_region,
    near_concepts,
    score_catalog,
    tokens,
    years_from_question,
)
from app.datasources.imf import DATASET_URL as IMF_PAGE
from app.datasources.imf import PUBLISHER as IMF_PUBLISHER
from app.datasources.siat import PAGE_URL, REPUBLIC, SiatError
from app.db.models import Dataset
from app.db.session import get_sessionmaker
from app.llm.complete import complete
from app.llm.router import NoProviderAvailable
from app.llm.types import LLMError, Message

MAX_TERMS = 3
MIN_YEAR = 1960
MAX_TOKENS = 400
MIN_COMMON_YEARS = 10
WB_PAGE = "https://data.worldbank.org/indicator/{code}"
WB_ATTRIBUTION = "World Bank, World Development Indicators (CC BY 4.0, https://data.worldbank.org)"
TWO_SOURCES = (
    "Ko‘rsatkichlar ikki manbadan ({}) olinib, yil bo‘yicha birlashtirildi: o‘lchov birligi va "
    "hisoblash usuli farq qilishi mumkin."
)
HOW_TO_UPLOAD = "yoki jadvalni «Ma’lumot tahlili» sahifasida o‘zingiz yuklang"

TERMS_SCHEMA_PROMPT = (
    "Savolga javob berish uchun qaysi statistik ko‘rsatkichlar kerakligini yozing (1 tadan 3 tagacha, faqat "
    "savolda aytilganlari). Har biri uchun: name — o‘zbekcha qisqa nomi, mamlakat va yilsiz; synonyms_en — "
    "1–3 ta inglizcha nomi. O‘sish, ulush, aholi jon boshiga kabi aniqlik savolda bo‘lsa, nomga qo‘shing. "
    "country — mamlakatning ISO3 kodi (aytilmagan bo‘lsa UZB). year_from, year_to — savolda yozilgan yillar, "
    "aytilmagan bo‘lsa null. Ko‘rsatkich kodi, raqam, qiymat yoki havola yozmang. JSON shakli: "
    '{"indicators": [{"name": "...", "synonyms_en": ["..."]}], "country": "UZB", "year_from": null, '
    '"year_to": null}'
)
_SYSTEM = (
    "Siz iqtisodiy statistika bo‘yicha yordamchisiz. Savolga javob bermang, faqat kerakli ko‘rsatkichlarni "
    "JSON ko‘rinishida qaytaring, boshqa matn yozmang. " + TERMS_SCHEMA_PROMPT
)


class AutoDataError(Exception):
    """`detail` is shown to the user (Uzbek, says what to do next)."""

    def __init__(self, code: str, detail: str, status: int):
        super().__init__(detail)
        self.code = code  # no_match | unavailable | no_provider | bad_plan
        self.detail = detail
        self.status = status


@dataclass
class AutoDataResult:
    dataset_id: uuid.UUID
    title: str
    indicators: list[dict[str, Any]]  # {source: siat | worldbank | imf, id, name, unit, url}
    notes: list[str]


# --- terms ----------------------------------------------------------------------------------------------


class Term(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    synonyms_en: list[str] = Field(default_factory=list)

    @model_validator(mode="before")
    @classmethod
    def _shapes(cls, v: Any) -> Any:
        """Small models vary the shape: a bare string, one synonym as text, `name_en` beside `name`."""
        if isinstance(v, str):
            return {"name": v}
        if not isinstance(v, dict):
            return v
        name = v.get("name") or v.get("name_uz") or v.get("name_en")
        en = v.get("synonyms_en") or []
        en = [en] if isinstance(en, str) else en if isinstance(en, list) else []
        return {"name": name, "synonyms_en": [x for x in [v.get("name_en"), *en] if isinstance(x, str)]}

    @field_validator("name")
    @classmethod
    def _name(cls, v: str) -> str:
        v = " ".join(v.split())
        if not re.search(r"[^\W\d_]{2}", v):
            raise ValueError("not a name")
        return v

    @field_validator("synonyms_en")
    @classmethod
    def _synonyms(cls, v: list[str]) -> list[str]:
        clean = (" ".join(s.split())[:160] for s in v)
        return list(dict.fromkeys(s for s in clean if s))[:4]


class Terms(BaseModel):
    indicators: list[Term] = Field(min_length=1)
    country: str = "UZB"
    year_from: int | None = None
    year_to: int | None = None
    dropped: list[str] = Field(default_factory=list)  # names beyond MAX_TERMS, reported to the user

    @field_validator("country", mode="before")
    @classmethod
    def _country(cls, v: Any) -> str:
        c = str(v or "UZB").strip().upper()
        if c in ("UZ", "UZBEKISTAN") or c.startswith("O‘ZB") or c.startswith("O'ZB"):
            return "UZB"
        if not re.fullmatch(r"[A-Z]{3}", c):
            raise ValueError("country is not an ISO3 code")  # never silently replaced by UZB
        return c

    @field_validator("year_from", "year_to", mode="before")
    @classmethod
    def _year(cls, v: Any) -> int | None:
        return int(str(v)) if re.fullmatch(r"(19|20)\d{2}", str(v)) else None


def parse_terms(raw: str | dict[str, Any]) -> Terms:
    """Terms from the model's reply (bare JSON, fenced, or inside other text) or from an already decoded
    object. Unknown keys (e.g. an invented indicator code) are ignored. Raises ValueError."""
    if isinstance(raw, str):
        start, end = raw.find("{"), raw.rfind("}")
        if start == -1 or end <= start:
            raise ValueError("no JSON object in model output")
        try:
            raw = json.loads(raw[start : end + 1])
        except json.JSONDecodeError as e:
            raise ValueError("invalid terms JSON") from e
    if not isinstance(raw, dict) or not isinstance(raw.get("indicators"), list):
        raise ValueError("no indicators in model output")
    items: list[Term] = []
    for item in raw["indicators"]:
        try:
            term = Term.model_validate(item)
        except ValidationError:
            continue  # one malformed item does not spoil the others; none valid is an error below
        if tokens(term.name) or term.synonyms_en:
            items.append(term)
    try:
        return Terms(
            indicators=items[:MAX_TERMS],
            country=raw.get("country"),
            year_from=raw.get("year_from"),
            year_to=raw.get("year_to"),
            dropped=[t.name for t in items[MAX_TERMS:]],
        )
    except ValidationError as e:
        raise ValueError("invalid terms: " + ", ".join(str(x["loc"][0]) for x in e.errors())) from e


async def _ask_terms(runtime: Any, question: str, local_only: bool) -> Terms:
    messages = [Message("system", _SYSTEM), Message("user", f"Savol: “{question}”. Faqat JSON qaytaring.")]
    try:
        reply = await complete(
            runtime,
            messages,
            local_only=local_only,
            sensitive_detected=False,
            max_output_tokens=MAX_TOKENS,
            temperature=0.0,
        )
    except (NoProviderAvailable, LLMError) as e:
        raise AutoDataError(
            "no_provider",
            "Til modeli hozir javob bermadi, shuning uchun savoldagi ko‘rsatkichlar aniqlanmadi. Keyinroq "
            f"qayta urinib ko‘ring {HOW_TO_UPLOAD}.",
            503,
        ) from e
    try:
        return parse_terms(reply.text)
    except ValueError as e:
        raise AutoDataError(
            "bad_plan",
            "Savoldan statistik ko‘rsatkichlar aniqlanmadi. Ko‘rsatkich nomini aniq yozing (masalan: "
            f"«O‘zbekistonda inflyatsiya va ishsizlik, 2010–2024») {HOW_TO_UPLOAD}.",
            502,
        ) from e


# --- choosing indicators --------------------------------------------------------------------------------


@dataclass
class Choice:
    """One term resolved: what each source offers for it."""

    term: str
    column: str
    label: str
    wb: str | None = None
    imf: str | None = None
    unit: str | None = None  # of the World Bank or IMF series
    siat: list[int] = field(default_factory=list)  # best first; the first with a national series is used
    prefer_siat: bool = False
    note: str = ""


def _no_match(term: str, near: list[str], why: str = "") -> AutoDataError:
    hint = f" Yaqin nomlar: {'; '.join(near)}. Shulardan birini savolda aniq yozing" if near else ""
    hint = hint or " Ko‘rsatkich nomini boshqacha yozib ko‘ring"
    return AutoDataError(
        "no_match",
        f"«{term}» uchun rasmiy statistik ko‘rsatkich topilmadi{why}.{hint} {HOW_TO_UPLOAD}.",
        404,
    )


def _data_error(e: DatasetError, source: str) -> AutoDataError:
    if e.status == 404:
        return AutoDataError(
            "no_match", f"{e.detail} Boshqa davr yoki ko‘rsatkichni yozing {HOW_TO_UPLOAD}.", 404
        )
    return AutoDataError(
        "unavailable",
        f"{source} ma’lumotini olib bo‘lmadi: {e.detail} Keyinroq qayta urinib ko‘ring {HOW_TO_UPLOAD}.",
        502,
    )


def _from_concept(term: Term, c: Concept, country: str, notes: list[str], english: bool) -> Choice:
    uzb = country == "UZB"
    if not uzb and not (c.wb or c.imf):
        raise _no_match(term.name, [], f" ({country}): «{c.label}» faqat O‘zbekiston uchun mavjud")
    if english:
        notes.append(f"«{term.name}» inglizcha atama bo‘yicha aniqlandi: «{c.label}».")
    return Choice(
        term=term.name,
        column=c.column,
        label=c.label,
        wb=c.wb,
        imf=c.imf,
        unit=c.unit,
        siat=[c.siat] if uzb and c.siat else [],
        prefer_siat=c.prefer_siat and uzb,
        note=c.note,
    )


async def _choose(terms: Terms, notes: list[str]) -> list[Choice]:
    out: list[Choice] = []
    for term in terms.indicators:
        concept, english = match_concept(term.name, term.synonyms_en)
        if concept:
            choice = _from_concept(term, concept, terms.country, notes, english)
        elif (level := level_concept(term.name)) and not await _in_catalog(term, terms.country):
            choice = _from_concept(term, level, terms.country, notes, False)
            notes.append(
                f"«{term.name}» uchun tayyor o‘sish ko‘rsatkichi yo‘q — «{level.label}» darajasi olindi; "
                "o‘sishni shu qatordan hisoblash mumkin."
            )
        elif terms.country != "UZB":
            raise _no_match(term.name, near_concepts(term.name, term.synonyms_en)[:3], f" ({terms.country})")
        else:
            choice = await _from_catalog(term, {c.column for c in out}, notes)
        if any((c.wb, c.siat, c.imf) == (choice.wb, choice.siat, choice.imf) for c in out):
            continue  # two names of one indicator
        out.append(choice)
    return out


async def _in_catalog(term: Term, country: str) -> bool:
    if country != "UZB":
        return False
    try:
        entries, _, _ = await siat_service.get_catalog()
    except DatasetError:
        return False
    return any(s.score >= THRESHOLD for s in score_catalog(entries, term.name, term.synonyms_en))


def _split(term: Term, asked: list[tuple[str, Concept]], notes: list[str]) -> list[Term]:
    """A small model asked «investitsiya YaIMga qanday ta’sir qiladi?» returned one ratio, «investitsiyaning
    YaIMdagi ulushi». Indicators the question names separately are loaded separately."""
    concept = match_concept(term.name, term.synonyms_en)[0]
    inside = [(p, c) for p, c in asked if tokens(p) & tokens(term.name)]
    if len(inside) < 2 or any(c is concept for _, c in inside):
        return [term]
    names = ", ".join(f"«{c.label}»" for _, c in inside)
    notes.append(f"Savolda alohida aytilgani uchun ko‘rsatkichlar alohida olindi: {names}.")
    return [Term(name=p) for p, _ in inside]


def _add_missing(terms: Terms, question: str, notes: list[str]) -> None:
    """Add curated indicators that the question names but the extracted terms lack: a small model asked about
    «ishsizlik iqtisodiy o‘sishga ...» returned only one of the two."""
    asked = concepts_in(question)
    terms.indicators = [part for t in terms.indicators for part in _split(t, asked, notes)]
    have = [match_concept(t.name, t.synonyms_en)[0] for t in terms.indicators]
    used = frozenset().union(*(tokens(t.name) for t in terms.indicators))
    for phrase, concept in asked:
        if concept in have or tokens(phrase) & used or phrase in terms.dropped:
            continue
        if len(terms.indicators) >= MAX_TERMS:
            terms.dropped.append(concept.label)
            continue
        terms.indicators.append(Term(name=phrase))
        notes.append(f"Savolda tilga olingani uchun qo‘shildi: «{concept.label}».")


async def _from_catalog(term: Term, taken: set[str], notes: list[str]) -> Choice:
    try:
        entries, _, status = await siat_service.get_catalog()
    except DatasetError as e:
        raise _data_error(e, "SIAT (stat.uz) katalogi") from e
    if status == "stale":
        notes.append("SIAT katalogi hozir javob bermadi — oxirgi saqlangan nusxasi ishlatildi.")
    found = score_catalog(entries, term.name, term.synonyms_en)
    good = [s for s in found if s.score >= THRESHOLD]
    if not good:
        near = near_concepts(term.name, term.synonyms_en) + [s.entry.name for s in found]
        raise _no_match(term.name, list(dict.fromkeys(near))[:3])
    best = good[0]
    close = [s.entry for s in good[1:] if best.score - s.score <= CLOSE and s.entry.name != best.entry.name]
    if close:
        names = "; ".join(f"«{e.name}» (SIAT {e.id})" for e in close[:3])
        notes.append(f"«{term.name}» uchun bir nechta yaqin ko‘rsatkich bor. Boshqa nomzodlar: {names}.")
    return Choice(
        term=term.name,
        column=column_name(best.entry.name, taken),
        label=best.entry.name,
        siat=[s.entry.id for s in good[:3] if best.score - s.score <= CLOSE],
    )


async def _national(choice: Choice, notes: list[str]) -> int:
    """The first SIAT candidate that has an annual series for the whole Republic."""
    client = siat_service.client_from_settings()
    deadline = asyncio.get_running_loop().time() + siat_service.IMPORT_DEADLINE_SECONDS
    skipped: list[str] = []
    for i in choice.siat:
        try:
            d, _ = await siat_service.fetch_indicator(client, i, deadline)
        except SiatError as e:
            if e.kind != "unavailable":
                skipped.append(f"SIAT {i}")
                continue
            raise _data_error(DatasetError(502, e.message), "SIAT (stat.uz)") from e
        if d.frequency == "A" and any(r.code == REPUBLIC and r.value is not None for r in d.rows):
            if skipped:
                notes.append(
                    f"«{choice.term}» uchun «{d.name}» (SIAT {i}) olindi: yaqinroq nomzodda respublika "
                    f"bo‘yicha yillik qator yo‘q ({', '.join(skipped)})."
                )
                choice.column, choice.label = column_name(d.name, set()), d.name
            return i
        skipped.append(f"«{d.name}» (SIAT {i})")
    raise _no_match(
        choice.term, skipped, ": topilgan ko‘rsatkichlarda respublika bo‘yicha yagona yillik qator yo‘q"
    )


# --- one table ------------------------------------------------------------------------------------------


@dataclass
class Part:
    source: str
    parsed: Parsed  # columns: Yil + the chosen column names
    provenance: dict[str, Any]
    indicators: dict[str, dict[str, Any]]  # column -> public description


async def _worldbank_part(choices: list[Choice], country: str, y1: int, y2: int) -> Part:
    codes = {c.wb: c for c in choices if c.wb}
    try:
        parsed, prov, _ = await wb_service.prepare_worldbank(list(codes), [country], y1, y2)
    except DatasetError as e:
        raise _data_error(e, "World Bank") from e
    prov["country_name"] = str(parsed.frame["country"].iloc[0])
    names = {code: c.column for code, c in codes.items()}
    shown = {}
    for code, c in codes.items():
        prov["indicator_meta"][code] |= {"column": c.column, "label_uz": c.label, "unit_uz": c.unit}
        name = f"{c.label} — {prov['indicators'][code]}"
        shown[c.column] = _public("worldbank", code, name, c.unit, WB_PAGE.format(code=code))
    return Part("worldbank", _national_table(parsed, {"year": "Yil", **names}), prov, shown)


async def _imf_part(choices: list[Choice], country: str, y1: int, y2: int) -> Part:
    codes = {c.imf: c for c in choices if c.imf}
    try:
        parsed, prov, _ = await imf_service.prepare_imf(list(codes), [country], y1, y2)
    except DatasetError as e:
        raise _data_error(e, "IMF (XVF)") from e
    prov["country_name"] = str(parsed.frame["country"].iloc[0])
    names, shown = {}, {}
    for code, c in codes.items():
        meta = prov["indicator_meta"][code]
        names[meta["column"]] = c.column
        prov["indicator_meta"][code] |= {"column": c.column, "label_uz": c.label, "unit_uz": c.unit}
        name = f"{c.label} — {prov['indicators'][code]}"
        shown[c.column] = _public("imf", code, name, c.unit, IMF_PAGE)
    return Part("imf", _national_table(parsed, {"year": "Yil", **names}), prov, shown)


async def _compare(choices: list[Choice], countries: list[str], y1: int, y2: int, notes: list[str]) -> Part:
    """The same indicators of several countries side by side: one column per indicator and country, one
    source for all of them, so that the figures were compiled in one way."""
    failure: AutoDataError | None = None
    for source in ("worldbank", "imf"):
        codes = {code: c for c in choices if (code := c.wb if source == "worldbank" else c.imf)}
        if len(codes) < len(choices):
            continue
        try:
            if source == "worldbank":
                parsed, prov, _ = await wb_service.prepare_worldbank(list(codes), countries, y1, y2)
            else:
                parsed, prov, _ = await imf_service.prepare_imf(list(codes), countries, y1, y2)
        except DatasetError as e:
            failure = failure or _data_error(e, "World Bank" if source == "worldbank" else "IMF (XVF)")
            continue
        return _side_by_side(source, parsed, prov, codes, countries, notes)
    if failure:
        raise failure
    names = ", ".join(c.label for c in choices)
    raise _no_match(names, [], ": davlatlarni solishtirish uchun yagona xalqaro manba topilmadi")


def _side_by_side(
    source: str, p: Parsed, prov: dict, codes: dict[str, Choice], countries: list[str], notes: list[str]
) -> Part:
    long = p.frame
    frame: pd.DataFrame | None = None
    infos = [ColumnInfo("Yil", "Yil", "integer", 0)]
    shown: dict[str, dict[str, Any]] = {}
    for code, c in codes.items():
        meta = prov["indicator_meta"][code]
        value = meta.get("column") if source == "imf" else code
        labels = {}
        for iso in countries:
            column, where = f"{c.column}_{iso.lower()}", COUNTRIES[iso][0]
            part = long.loc[long["iso3"] == iso, ["year", value]].dropna()
            part = part.rename(columns={"year": "Yil", value: column})
            if part.empty:
                raise AutoDataError(
                    "no_match",
                    f"«{c.label}» bo‘yicha {where} uchun tanlangan davrda qiymat yo‘q. Boshqa davr yozing "
                    f"{HOW_TO_UPLOAD}.",
                    404,
                )
            frame = part if frame is None else frame.merge(part, on="Yil", how="outer")
            labels[column] = f"{c.label} — {where}"
            infos.append(ColumnInfo(column, labels[column], "numeric", 0, note=labels[column]))
        meta |= {"columns": labels, "label_uz": c.label, "unit_uz": c.unit}
        meta.pop("column", None)
        url = WB_PAGE.format(code=code) if source == "worldbank" else IMF_PAGE
        shown[c.column] = _public(source, code, f"{c.label} — {prov['indicators'][code]}", c.unit, url)
    assert frame is not None
    frame = frame.sort_values("Yil").reset_index(drop=True)
    for info in infos:
        info.missing = int(frame[info.name].isna().sum())
    where = ", ".join(COUNTRIES[iso][0] for iso in countries)
    notes.append(f"Solishtirildi: {where}. Hamma qiymat bitta manbadan olindi, usuli va birligi bir xil.")
    report = [f"{len(frame)} ta qator, {len(infos)} ta ustun olindi.", *p.report[1:]]
    return Part(source, Parsed(frame=frame, columns=infos, report=report), prov, shown)


async def _siat_part(choices: list[Choice], y1: int, y2: int, notes: list[str]) -> Part:
    ids = {await _national(c, notes): c for c in choices}
    try:
        parsed, prov, _ = await siat_service.prepare_siat(list(ids), [REPUBLIC], y1, y2)
    except DatasetError as e:
        raise _data_error(e, "SIAT (stat.uz)") from e
    names, shown = {}, {}
    for i, c in ids.items():
        meta = prov["indicator_meta"][str(i)]
        names[meta["column"]] = meta["column"] = c.column
        meta["chosen"] = True  # by the program, for a question (the agency's own name is already Uzbek)
        name = str(meta.get("name") or c.label)
        shown[c.column] = _public("siat", str(i), name, meta.get("unit"), PAGE_URL.format(id=i))
    return Part("siat", _national_table(parsed, {"Yil": "Yil", **names}), prov, shown)


def _public(source: str, code: str, name: str, unit: str | None, url: str) -> dict[str, Any]:
    return {"source": source, "id": code, "name": name, "unit": unit, "url": url}


def _national_table(p: Parsed, names: dict[str, str]) -> Parsed:
    """Keep the year and value columns of a one-country table under their readable names; an indicator
    without a single value is an error, not an empty column."""
    infos = [ColumnInfo(**{**c.__dict__, "name": names[c.name]}) for c in p.columns if c.name in names]
    frame = p.frame[list(names)].rename(columns=names)
    for c in infos:
        if frame[c.name].isna().all():
            raise AutoDataError(
                "no_match",
                f"«{c.original}» uchun tanlangan davrda qiymat yo‘q. Boshqa davr yozing {HOW_TO_UPLOAD}.",
                404,
            )
    return Parsed(frame=frame, columns=infos, report=p.report)


def _merge(parts: list[Part], order: list[str]) -> Part:
    """Join the parts by year. Values are not changed; a year missing in one source stays empty."""
    if len(parts) == 1:
        p = parts[0].parsed
        frame, provenance, source = p.frame, parts[0].provenance, parts[0].source
    else:
        frame = parts[0].parsed.frame.merge(parts[1].parsed.frame, on="Yil", how="outer")
        by = {p.source: p.provenance for p in parts}
        # Screens and reports attribute a SIAT- or IMF-shaped provenance in full; `sources` keeps both.
        source, publisher = ("siat", SIAT_PUBLISHER) if "siat" in by else ("imf", IMF_PUBLISHER)
        siat, wb = by[source], by["worldbank"]
        provenance = {
            **siat,
            "publisher": f"{WB_ATTRIBUTION}; {publisher}",
            "retrieved_at": min(siat["retrieved_at"], wb["retrieved_at"]),
            "indicators": {**siat["indicators"], **wb["indicators"]},
            "indicator_meta": {**siat["indicator_meta"], **wb["indicator_meta"]},
            "request_urls": siat["request_urls"] + wb["request_urls"],
            "data_version": siat["data_version"] + wb["data_version"],
            "cached": siat["cached"] or wb["cached"],
            "stale": siat["stale"] or wb["stale"],
            "sources": by,
        }
    columns = ["Yil", *order]
    frame = frame[columns].sort_values("Yil").reset_index(drop=True)
    infos = {c.name: c for p in parts for c in p.parsed.columns}
    for name in order:
        infos[name].missing = int(frame[name].isna().sum())
    report = [f"{len(frame)} ta qator, {len(columns)} ta ustun olindi."]
    report += [line for p in parts for line in p.parsed.report[1:]]
    return Part(
        source,
        Parsed(frame=frame, columns=[infos[c] for c in columns], report=report),
        provenance,
        {k: v for p in parts for k, v in p.indicators.items()},
    )


def _plans(choices: list[Choice]) -> list[tuple[list[Choice], list[Choice]]]:
    """(World Bank part, SIAT part) in order of preference: one source for everything, else mixed."""
    wb = [(choices, [])] if all(c.wb for c in choices) else []
    siat = [([], choices)] if all(c.siat for c in choices) else []
    single = siat + wb if any(c.prefer_siat for c in choices) else wb + siat
    return single or [([c for c in choices if c.wb], [c for c in choices if not c.wb])]


async def _load(choices: list[Choice], country: str, y1: int, y2: int, notes: list[str]) -> Part:
    if only := [c for c in choices if not (c.wb or c.siat)]:
        if all(c.imf for c in choices):  # one source for the whole table is preferred
            return await _imf_part(choices, country, y1, y2)
        rest = [c for c in choices if c not in only]
        if not all(c.wb for c in rest):
            why = ": XVF qatorini SIAT ko‘rsatkichi bilan birlashtirib bo‘lmaydi"
            raise _no_match(only[0].label, [], why)
        parts = [await _worldbank_part(rest, country, y1, y2), await _imf_part(only, country, y1, y2)]
        notes.append(TWO_SOURCES.format("World Bank va XVF"))
        return _merge(parts, [c.column for c in choices])
    failure: AutoDataError | None = None
    for wb, siat in _plans(choices):
        plan_notes: list[str] = []
        try:
            parts = [await _worldbank_part(wb, country, y1, y2)] if wb else []
            parts += [await _siat_part(siat, y1, y2, plan_notes)] if siat else []
        except AutoDataError as e:
            failure = failure or e
            continue
        if failure:
            reason = re.split(r" (?:Keyinroq|Boshqa davr)", failure.detail)[0]
            notes.append(f"Boshqa rasmiy manbadan olindi. Sababi: {reason}")
        if len(parts) > 1:
            notes.append(TWO_SOURCES.format("World Bank va SIAT"))
        notes += plan_notes
        return _merge(parts, [c.column for c in choices])
    assert failure is not None
    raise failure


# --- entry point ----------------------------------------------------------------------------------------


def _period(question: str, terms: Terms, last: int) -> tuple[int, int]:
    y1, y2 = years_from_question(question, last)
    # The model's years count only if they are really written in the question (small models invent them).
    if y1 is None and y2 is None:
        y1 = terms.year_from if str(terms.year_from) in question else None
        y2 = terms.year_to if str(terms.year_to) in question else None
    end = min(y2 or last, last)
    start = max(y1 or min(DEFAULT_FROM, end), MIN_YEAR)
    return (start, end) if start <= end else (min(DEFAULT_FROM, end), end)


def _save(user_id: int, part: Part, title: str, key: str) -> tuple[uuid.UUID, str]:
    """Save, or reuse the user's dataset with the same indicators, years and values."""
    digest = hashlib.sha256(part.parsed.frame.to_csv(index=False).encode()).hexdigest()
    with get_sessionmaker()() as db:
        old = db.scalars(
            select(Dataset)
            .where(
                Dataset.user_id == user_id,
                Dataset.provenance["auto"]["key"].astext == key,
                Dataset.provenance["auto"]["sha256"].astext == digest,
            )
            .order_by(Dataset.created_at.desc())
            .limit(1)
        ).first()
        if old is not None:
            return old.id, old.title
        ds = save_frame(
            db,
            user_id,
            part.parsed,
            title=title,
            source=part.source,
            provenance={**part.provenance, "auto": {"key": key, "sha256": digest}},
        )
        return ds.id, ds.title


async def load_for_question(
    runtime: Any,
    user_id: int,
    question: str,
    *,
    local_only: bool,
    sensitive: bool,
    terms: dict | None = None,
    today_year: int | None = None,
) -> AutoDataResult:
    """Find and load official data for `question`. `terms`: the caller's own extraction (shape of
    TERMS_SCHEMA_PROMPT); when missing or invalid, the model is asked here. Raises AutoDataError."""
    if sensitive:
        raise AutoDataError(
            "unavailable",
            "Savolda shaxsiy yoki maxfiy ma’lumot aniqlandi, shuning uchun tashqi statistika xizmatlariga "
            f"so‘rov yuborilmadi. Savolni bunday ma’lumotsiz qayta yozing {HOW_TO_UPLOAD}.",
            409,
        )
    parsed: Terms | None = None
    if terms is not None:
        try:
            parsed = parse_terms(terms)
        except ValueError:
            parsed = None
    parsed = parsed or await _ask_terms(runtime, question, local_only)
    last = (today_year or datetime.now(UTC).year) - 1  # the last complete year
    y1, y2 = _period(question, parsed, last)
    notes: list[str] = []
    _add_missing(parsed, question, notes)
    if parsed.dropped:
        notes.append(
            f"Bir savolda ko‘pi bilan {MAX_TERMS} ta ko‘rsatkich olinadi. "
            f"Olinmadi: {', '.join(parsed.dropped)}."
        )
    together = countries_to_compare(question)
    if together:  # the program reads the names itself: the model can return only one country
        parsed.country = next((c for c in together if c != "UZB"), "UZB")
    choices = await _choose(parsed, notes)
    if together:
        part = await _compare(choices, together, y1, y2, notes)
    else:
        part = await _load(choices, parsed.country, y1, y2, notes)
    notes += [c.note for c in choices if c.note]
    if parsed.country == "UZB" and not together and mentions_region(question):
        notes.append(
            "Milliy (respublika) darajadagi yillik ma’lumot olindi. Hududlar kesimi uchun «Ma’lumot tahlili» "
            "sahifasidagi SIAT importidan foydalaning."
        )
    notes += [line for line in part.parsed.report if line.startswith("Diqqat:")]
    frame = part.parsed.frame
    common = len(frame.dropna())
    if len(choices) > 1 and common < MIN_COMMON_YEARS:
        notes.append(
            f"Barcha ko‘rsatkichlar birga mavjud yillar soni atigi {common} ta — bog‘liqlik haqidagi xulosa "
            "ishonchsiz bo‘lishi mumkin."
        )
    if together:
        where = ", ".join(COUNTRIES[c][0] for c in together)
    else:
        where = "O‘zbekiston" if parsed.country == "UZB" else part.provenance["country_name"]
    labels = ", ".join(c.label for c in choices)
    title = f"{labels} ({where}, {_span(frame)})"
    columns = [c.column for c in choices]
    key = json.dumps([together or parsed.country, y1, y2, [part.indicators[c]["id"] for c in columns]])
    ds_id, title = await asyncio.to_thread(_save, user_id, part, title, key)
    return AutoDataResult(ds_id, title, [part.indicators[c] for c in columns], notes)


def _span(frame: pd.DataFrame) -> str:
    a, b = int(frame["Yil"].min()), int(frame["Yil"].max())
    return str(a) if a == b else f"{a}–{b}"
