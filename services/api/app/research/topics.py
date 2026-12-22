"""Topic assistant (A1): research directions and topic proposals grounded in OpenAlex.

Pipeline (one SSE stream, events `stage`, `query`, `meta`, `start`, `delta`, `done` / `error`; while the
model works, a `: ping` comment every 15 s keeps proxies from closing the connection):
1. English search text: given by the user, or extracted from the Uzbek area by the query builder (the LLM
   returns concepts as JSON, the code assembles the query, ADR-012 style).
2. OpenAlex publication counts per year (`group_by=publication_year`) — real numbers, cached, with provenance.
   The current year is marked partial. Growth figures are computed here, never by the model (rule 10).
3. Most cited works of the period and of the last three years (titles + abstracts), numbered [1..n].
4. The LLM proposes 3–5 topics from those numbers and sources only; every claim cites [n] (rule 11).
5. The text is checked with the literature-review checker (markers, uncited paragraphs, numbers); a failing
   draft is sent back to the model once with the concrete problems (`research.rewrite`, N-3).
"""

import asyncio
import logging
import re
import time
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.chat.sse import sse_event
from app.connectors.base import HttpConnector
from app.connectors.cache import STALE_OK_KINDS, cache_key, get_payload, put_payload
from app.connectors.openalex import SELECT
from app.connectors.types import ConnectorError, Provenance, Work
from app.llm.complete import complete
from app.llm.relay import KEEPALIVE_SECONDS, pings_while
from app.llm.router import NoProviderAvailable
from app.llm.runtime import LLMRuntime
from app.llm.types import LLMError, Message
from app.references.model import reference_from_work
from app.references.review import Source, check_review, source_line
from app.research.rewrite import Checked, write_checked
from app.research.streaming import error_event, read_timeout_of, timeout_message
from app.search import query_builder as qb

log = logging.getLogger(__name__)
DEFAULT_SPAN = 10
RECENT_YEARS = 3
PER_LIST = 6
QUERY_ATTEMPTS = 2

SYSTEM = """Siz iqtisodiyot fakulteti tadqiqotchisiga (o‘qituvchi, doktorant, magistrant) ilmiy mavzu
tanlashda yordam berasiz. Javob o‘zbek tilida (lotin yozuvida).
Sizga OpenAlex bazasidan olingan nashrlar soni dinamikasi va raqamlangan manbalar beriladi.
Qoidalar:
1. Avval «Dolzarb muammolar» qismida sohadagi 2–3 ta dolzarb muammoni qisqa xatboshida bayon qiling.
2. So‘ng 3–5 ta aniq tadqiqot mavzusini taklif qiling. Har bir mavzu «## 1. Mavzu nomi» ko‘rinishidagi
   sarlavha qatori va undan keyin bo‘sh qatorsiz bitta xatboshi: dolzarbligi, qaysi bo‘shliqni to‘ldirishi,
   taxminiy usul va ma’lumot manbai (masalan, O‘zbekiston statistika agentligi, Jahon banki).
3. Har bir da’voni raqamlangan manbaga bog‘lang: [1] yoki [2, 3]. Ro‘yxatda yo‘q raqamni ishlatmang.
   Har bir xatboshida kamida bitta havola bo‘lsin. Kirish yoki tuzilishni tavsiflovchi gap ham tekshiriladi.
   Noto‘g‘ri (manbasiz alohida xatboshi): «Ushbu tahlil sohadagi dolzarb muammolar va istiqbolli tadqiqot
   mavzularini ko‘rib chiqadi.» To‘g‘ri: bunday gapni yozmang yoki uni keyingi manbali xatboshiga qo‘shing.
4. Nashrlar soni haqida faqat berilgan dinamika raqamlarini aynan o‘sha ko‘rinishda keltiring.
   Joriy yil hali tugamagan — uning soni to‘liq emas, undan pasayish xulosasini chiqarmang.
5. O‘zingizdan fakt, raqam, muallif yoki manba qo‘shmang. Adabiyotlar ro‘yxatini yozmang —
   uni dastur o‘zi qo‘shadi."""


class TopicsIn(BaseModel):
    area: str = Field(min_length=3, max_length=500, description="research area in Uzbek")
    year_from: int | None = Field(default=None, ge=1950, le=2100)
    search_text: str | None = Field(
        default=None, max_length=200, description="English keywords; skips the LLM query step"
    )


class TopicsError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass
class Trend:
    years: list[dict[str, Any]]
    total: int
    growth: dict[str, Any] | None
    provenance: Provenance

    def as_dict(self) -> dict[str, Any]:
        return {
            "years": self.years,
            "total": self.total,
            "growth": self.growth,
            "provenance": self.provenance.model_dump(mode="json"),
        }

    def prompt_lines(self) -> str:
        parts = [
            f"{y['year']}: {y['count']}" + (" (yil tugamagan)" if y["partial"] else "") for y in self.years
        ]
        out = "Nashrlar soni yillar bo‘yicha (OpenAlex): " + "; ".join(parts) + f". Jami: {self.total}."
        g = self.growth
        if g:
            out += (
                f" {g['from_year']} yildan {g['to_year']} yilgacha o‘zgarish: {g['change_pct']:+.1f}% "
                f"({g['from_count']} → {g['to_count']})."
            )
        return out

    def numbers(self) -> list[str]:
        out = [str(self.total)]
        for y in self.years:
            out += [str(y["year"]), str(y["count"])]
        if self.growth:
            g = self.growth
            out += [str(g["from_year"]), str(g["to_year"]), str(g["from_count"]), str(g["to_count"])]
            out.append(f"{g['change_pct']:.1f}")
        return out


@dataclass
class TopicsContext:
    area: str
    search_text: str
    year_from: int
    current_year: int
    trend: Trend | None = None
    works: list[Work] = field(default_factory=list)

    @property
    def sources(self) -> list[Source]:
        return [
            Source(n=i, id=w.source_id, reference=reference_from_work(w), abstract=w.abstract)
            for i, w in enumerate(self.works, start=1)
        ]


def filter_text(s: str) -> str:
    """OpenAlex filter values cannot contain filter syntax (`,` separates filters, `|` is OR, `!` negates)."""
    return re.sub(r"\s+", " ", re.sub(r"[,|!:+]", " ", qb.clean_term(s))).strip()[:120]


def growth(years: list[dict[str, Any]], span: int = 5) -> dict[str, Any] | None:
    """Change between the last complete year and up to `span` years before it (deterministic, rule 10)."""
    full = [y for y in years if not y["partial"]]
    if len(full) < 2:
        return None
    last = full[-1]
    # earliest year of the window with publications (a zero base has no percentage change)
    first = next((y for y in full if y["year"] >= last["year"] - span and y["count"] > 0), None)
    if first is None or first is last:
        return None
    pct = round((last["count"] - first["count"]) / first["count"] * 100, 1)
    return {
        "from_year": first["year"],
        "to_year": last["year"],
        "from_count": first["count"],
        "to_count": last["count"],
        "change_pct": pct,
    }


def parse_trend(body: Any, year_from: int, current_year: int, prov: Provenance) -> Trend:
    counts: dict[int, int] = {}
    for g in body.get("group_by") or []:
        try:
            year, n = int(g["key"]), int(g["count"])
        except (KeyError, TypeError, ValueError):
            continue
        if year_from <= year <= current_year:
            counts[year] = n
    years = [
        {"year": y, "count": counts.get(y, 0), "partial": y == current_year}
        for y in range(year_from, current_year + 1)
    ]
    return Trend(years=years, total=sum(counts.values()), growth=growth(years), provenance=prov)


def merge_works(*lists: list[Work]) -> list[Work]:
    out: list[Work] = []
    seen: set[str] = set()
    for lst in lists:
        for w in lst:
            key = w.doi or w.source_id
            if key in seen:
                continue
            seen.add(key)
            out.append(w)
    return out


async def fetch_cached(
    conn: HttpConnector,
    path: str,
    params: dict[str, Any],
    session_factory: Callable[[], Session] | None,
    ttl_hours: float,
) -> tuple[Any, Provenance]:
    """Raw OpenAlex call through the Postgres cache; raises ConnectorError."""
    key = cache_key(conn.source, path, params)
    if session_factory is not None:
        hit = await asyncio.to_thread(_read, session_factory, key)
        if hit is not None:
            return _cached(conn.source, *hit)
    try:
        body, url = await conn.fetch(path, params)
    except ConnectorError as e:
        # Stale-if-error: the last real response for this request, with its original retrieval time.
        if session_factory is not None and e.kind in STALE_OK_KINDS:
            hit = await asyncio.to_thread(_read, session_factory, key, True)
            if hit is not None:
                return _cached(conn.source, *hit)
        raise
    prov = Provenance(source=conn.source, retrieved_at=datetime.now(UTC), request_url=url)
    if session_factory is not None:
        payload = {"url": url, "body": body}
        await asyncio.to_thread(_write, session_factory, key, conn.source, payload, ttl_hours, url)
    return body, prov


def _cached(source: str, payload: dict[str, Any], retrieved_at: datetime) -> tuple[Any, Provenance]:
    return payload["body"], Provenance(
        source=source, retrieved_at=retrieved_at, request_url=payload["url"], cached=True
    )


def _read(
    factory: Callable[[], Session], key: str, allow_stale: bool = False
) -> tuple[dict[str, Any], datetime] | None:
    with factory() as db:
        return get_payload(db, key, allow_stale=allow_stale)


def _write(
    factory: Callable[[], Session], key: str, source: str, payload: dict, ttl: float, url: str
) -> None:
    with factory() as db:
        put_payload(db, key, source, payload, ttl, url)


async def build_search_text(runtime: LLMRuntime, area: str) -> tuple[qb.BuiltQuery, dict[str, Any]]:
    messages = [Message("system", qb.SYSTEM), Message("user", qb.user_prompt(area))]
    last_error: ValueError | None = None
    for _ in range(QUERY_ATTEMPTS):
        try:
            result = await complete(
                runtime, messages, local_only=False, sensitive_detected=False, max_output_tokens=600
            )
        except NoProviderAvailable as e:
            if read_timeout_of(e.errors):
                seconds = runtime.settings.llm_read_timeout_seconds
                raise TopicsError("llm_timeout", timeout_message(seconds, "Kalit so‘zlar")) from e
            raise TopicsError(
                "no_provider",
                "Til modeli hozir mavjud emas. "
                "Inglizcha kalit so‘zlarni o‘zingiz yozib qayta urinib ko‘ring.",
            ) from e
        except LLMError as e:  # the model started answering and the stream broke off
            raise TopicsError(
                "llm_interrupted",
                f"Til modeli javobi uzilib qoldi ({e.provider}). "
                "Inglizcha kalit so‘zlarni o‘zingiz yozib qayta urinib ko‘ring.",
            ) from e
        try:
            built = qb.build_queries(qb.parse_concepts(result.text))
        except ValueError as e:
            last_error = e
            continue
        if built.search_text:
            llm = {"provider": result.provider, "model": result.model, "locality": result.locality}
            return built, llm
    raise TopicsError(
        "query_failed",
        "Model javobidan kalit so‘zlarni ajratib bo‘lmadi. Inglizcha kalit so‘zlarni o‘zingiz yozing.",
    ) from last_error


async def fetch_trend(conn, ctx: TopicsContext, session_factory, ttl: float) -> Trend:
    params = {
        "filter": f"title_and_abstract.search:{ctx.search_text},publication_year:>{ctx.year_from - 1}",
        "group_by": "publication_year",
    }
    body, prov = await fetch_cached(conn, "/works", params, session_factory, ttl)
    return parse_trend(body, ctx.year_from, ctx.current_year, prov)


async def fetch_works(conn, ctx: TopicsContext, session_factory, ttl: float) -> list[Work]:
    recent_from = max(ctx.year_from, ctx.current_year - RECENT_YEARS + 1)
    lists: list[list[Work]] = []
    for since in (ctx.year_from, recent_from):
        params = {
            "filter": f"title_and_abstract.search:{ctx.search_text},publication_year:>{since - 1}",
            "sort": "cited_by_count:desc",
            "per_page": PER_LIST,
            "select": SELECT,
        }
        body, prov = await fetch_cached(conn, "/works", params, session_factory, ttl)
        _, works = conn.parse(body, prov)
        lists.append(works)
    return merge_works(*lists)


def topic_messages(ctx: TopicsContext) -> list[Message]:
    assert ctx.trend is not None
    sources = "\n\n".join(source_line(s) for s in ctx.sources)
    user = (
        f"Tadqiqot yo‘nalishi: {ctx.area}\n"
        f"Qidiruv kalit so‘zlari (inglizcha): {ctx.search_text}\n\n"
        f"{ctx.trend.prompt_lines()}\n\n"
        f"Manbalar (davrning eng ko‘p iqtibos olgan va so‘nggi {RECENT_YEARS} yildagi ishlari):\n\n"
        f"{sources}\n\n"
        "Shu ma’lumotlar asosida dolzarb muammolarni va 3–5 ta tadqiqot mavzusini taklif qiling."
    )
    return [Message("system", SYSTEM), Message("user", user)]


def context_texts(ctx: TopicsContext) -> list[str]:
    out = [ctx.area, ctx.search_text, str(ctx.year_from), str(ctx.current_year), str(RECENT_YEARS)]
    if ctx.trend is not None:
        out += ctx.trend.numbers()
    for w in ctx.works:
        out += [w.title, w.abstract or "", str(w.year or ""), str(w.cited_by or "")]
    return out


def _connector_message(e: ConnectorError) -> str:
    if e.kind == "rate_limited":
        return "OpenAlex so‘rovlar limiti tugadi. Birozdan keyin qayta urinib ko‘ring."
    return "OpenAlex hozir javob bermayapti. Birozdan keyin qayta urinib ko‘ring."


async def stream_topics(
    body: TopicsIn,
    runtime: LLMRuntime,
    openalex: HttpConnector,
    session_factory: Callable[[], Session] | None,
    ttl_hours: float,
    current_year: int | None = None,
    keepalive: float = KEEPALIVE_SECONDS,
) -> AsyncIterator[str]:
    started = time.monotonic()
    year = current_year or datetime.now(UTC).year
    ctx = TopicsContext(
        area=body.area.strip(),
        search_text="",
        year_from=min(body.year_from or year - DEFAULT_SPAN, year),
        current_year=year,
    )
    query_llm: dict[str, Any] | None = None
    scopus_query = ""
    if body.search_text and filter_text(body.search_text):
        ctx.search_text = filter_text(body.search_text)
    else:
        yield sse_event("stage", {"stage": "query"})
        # The keyword step needs the model's whole answer before anything can be sent; on a slow CPU model
        # that is minutes of silence, so keep-alive pings go out meanwhile (R-4). If the client goes away,
        # the task is cancelled, which closes the model request.
        task = asyncio.create_task(build_search_text(runtime, ctx.area))
        try:
            async for ping in pings_while(task, keepalive):
                yield ping
            built, query_llm = task.result()
        except TopicsError as e:
            yield error_event(e.code, e.message)
            return
        finally:
            task.cancel()
        ctx.search_text = filter_text(built.search_text)
        scopus_query = built.scopus_query
        if built.years_from and not body.year_from:
            ctx.year_from = min(built.years_from, year)
    yield sse_event(
        "query",
        {
            "search_text": ctx.search_text,
            "scopus_query": scopus_query,
            "year_from": ctx.year_from,
            "llm": query_llm,
        },
    )

    yield sse_event("stage", {"stage": "trend"})
    try:
        ctx.trend = await fetch_trend(openalex, ctx, session_factory, ttl_hours)
        yield sse_event("stage", {"stage": "works"})
        ctx.works = await fetch_works(openalex, ctx, session_factory, ttl_hours)
    except ConnectorError as e:
        log.warning("research.topics: openalex %s: %s", e.kind, e.detail)
        yield error_event("source_unavailable", _connector_message(e))
        return
    yield sse_event(
        "meta",
        {
            "trend": ctx.trend.as_dict(),
            "sources": [
                {"n": i, "work": w.model_dump(mode="json")} for i, w in enumerate(ctx.works, start=1)
            ],
        },
    )
    if not ctx.works:
        yield error_event(
            "no_results",
            "Bu kalit so‘zlar bo‘yicha OpenAlex da ish topilmadi. Kalit so‘zlarni kengroq yozib ko‘ring.",
        )
        return

    yield sse_event("stage", {"stage": "write"})
    out = Checked()
    sources = ctx.sources
    contexts = context_texts(ctx)
    async for ev in write_checked(
        runtime,
        topic_messages(ctx),
        lambda text: check_review(text, len(ctx.works), contexts, sources),
        out,
        n_sources=len(ctx.works),
        sensitive=False,
        what="Mavzular",
    ):
        yield ev
    if not out.ok:
        return
    yield sse_event(
        "done",
        {
            **out.done_fields(),
            "llm": out.sink.llm(),
            "latency_ms": int((time.monotonic() - started) * 1000),
        },
    )
