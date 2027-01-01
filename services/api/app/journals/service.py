"""Saving the harvested articles and searching among them."""

import re
from collections.abc import Callable, Set
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urlencode

import httpx
from sqlalchemy import Integer, cast, delete, func, literal, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.connectors.cache import cache_key, put_payload
from app.connectors.fulltext import SOURCE as FULLTEXT
from app.connectors.fulltext import issue_part, part_payload
from app.connectors.types import Author, Provenance, SearchQuery, Work
from app.connectors.uzbek import name_key, roots, to_latin
from app.db.models import JournalArticle, JournalHarvest
from app.journals import infocom
from app.journals.oai import JOURNALS, Journal, Page, Record, pages

NOT_HARVESTED = "Jurnallar hali yig‘ilmagan. Administrator buyrug‘i: python -m app.cli harvest-journals"
_LINKING = {"the", "and", "for", "ham", "edi", "или", "для", "при", "его"}
_WORD = r"[^\W\d_][\w'‘’ʻʼ`´]*"


def index_text(text: str) -> str:
    """Latin words without apostrophes: Postgres would cut «o‘sish» in two. «E-tijorat» is one word."""
    latin = re.sub(r"\be[-‐‑–](?=[a-z])", "e", to_latin(text).replace("'", ""))
    return " ".join(re.findall(r"\w+", latin))


def names_text(names: list[str]) -> str:
    return " ".join(name_key(t) for n in names for t in re.findall(_WORD, n))


def term_query(term: str) -> str | None:
    """A tsquery of the beginnings of the words; None when there is nothing to look for."""
    parts = []
    for root in roots(term):
        electronic = root.startswith("e-")
        word = index_text(root[2:] if electronic else root).replace(" ", "")
        if word:
            parts.append(f"(e{word}:* | ele:* & {word}:*)" if electronic else f"{word}:*")
    # Without «pul», «pul o‘tkazmalari» would find everything about «o‘tkazish».
    short = [w for w in index_text(term).split() if len(w) == 3 and w not in _LINKING]
    parts += [f"{w}:*" for w in short] if parts else []
    return " & ".join(parts) or None


@dataclass
class Harvested:
    saved: int = 0
    removed: int = 0
    total: int | None = None  # as the site says
    notes: list[str] = field(default_factory=list)


def harvest(
    journal: Journal,
    session_factory: Callable[[], Session],
    client: httpx.Client,
    *,
    registered: Set[str] = frozenset(),
    full: bool = False,
    progress: Callable[[Harvested], Any] = lambda h: None,
    text_hours: float = 72.0,
    **kw: Any,
) -> Harvested:
    """Page by page, each saved at once. The next run asks only for what changed since this one, if this one
    reached the end: an interrupted run is repeated in full, and nothing is stored twice.
    `registered`: the publisher's DOIs that open; for the others the link is the page of the article."""
    with session_factory() as db:
        state = db.get(JournalHarvest, journal.key)
        since = None if full or state is None else state.harvested_until
    done, started = Harvested(), None
    listing = infocom.pages if journal.site == "infocom" else pages
    for page in listing(journal, client, since, **kw):
        started = started or page.responded_at
        done.total = page.total if page.total is not None else done.total
        with session_factory() as db:
            _save(db, journal, page, registered, done)
            db.commit()
            for r in page.records:
                _keep_text(db, r, text_hours)
        if page.note:
            done.notes.append(page.note)
        progress(done)
    with session_factory() as db:
        row = {"harvested_until": started or since or "", "finished_at": datetime.now(UTC)}
        if row["harvested_until"]:
            db.execute(
                insert(JournalHarvest)
                .values(journal=journal.key, **row)
                .on_conflict_do_update(index_elements=["journal"], set_=row)
            )
            db.commit()
    return done


def _save(db: Session, journal: Journal, page: Page, registered: Set[str], done: Harvested) -> None:
    gone = [f"{journal.key}:{r.oai_id}" for r in page.records if r.deleted]
    if gone:
        done.removed += db.execute(delete(JournalArticle).where(JournalArticle.id.in_(gone))).rowcount
    rows = {f"{journal.key}:{r.oai_id}": _row(journal, r, registered) for r in page.records if not r.deleted}
    if not rows:
        return
    stmt = insert(JournalArticle).values(list(rows.values()))
    fresh = {c: stmt.excluded[c] for c in next(iter(rows.values())) if c != "id"}
    db.execute(stmt.on_conflict_do_update(index_elements=["id"], set_=fresh))
    done.saved += len(rows)


def _keep_text(db: Session, r: Record, hours: float) -> None:
    """The words of an article from a whole issue: the file is here now, and it is too large to download
    while a person waits. They go where every text read for a question goes, and are forgotten like them."""
    part = issue_part(r.pdf_url)
    if r.part is None or part is None:
        return
    payload = part_payload(part[0], r.part, r.license)
    put_payload(db, cache_key(FULLTEXT, "pdf", {"id": r.pdf_url}), FULLTEXT, payload, hours, r.pdf_url)


def _row(journal: Journal, r: Record, registered: Set[str]) -> dict[str, Any]:
    own = journal.doi_prefix and (r.doi or "").startswith(f"{journal.doi_prefix}/")
    return {
        "id": f"{journal.key}:{r.oai_id}",
        "journal": journal.key,
        "title": r.title,
        "authors": r.authors,
        "year": r.year,
        "doi": None if own and r.doi not in registered else r.doi,
        "url": r.url,
        "pdf_url": r.pdf_url,
        "license": r.license,
        "abstract": r.abstract,
        "title_text": index_text(r.all_titles),
        "body_text": index_text(r.body),
        "author_text": names_text(r.authors),
        "retrieved_at": datetime.now(UTC),
    }


def find(db: Session, q: SearchQuery) -> tuple[int, list[Work]] | None:
    """(how many fit, the best of them), or None when nothing was harvested yet."""
    if db.scalar(select(JournalArticle.id).limit(1)) is None:
        return None
    a = JournalArticle
    limits = []
    if q.year_from:
        limits.append(a.year >= q.year_from)
    if q.year_to:
        limits.append(a.year <= q.year_to)

    def points(condition: Any, worth: int) -> Any:
        return cast(condition, Integer) * worth

    def ts(query: str) -> Any:
        return func.to_tsquery("simple", literal(query))

    if q.author_surnames:
        surnames = " | ".join(sorted({name_key(n) for n in q.author_surnames}))
        firsts = " | ".join(sorted({name_key(n) for n in q.author_firsts}))
        fits = a.author_search.op("@@")(ts(surnames))
        score: Any = points(a.author_search.op("@@")(ts(firsts)), 1) if firsts else literal(0)
        closeness: Any = literal(0)
    else:
        # The Uzbek names one by one; the English text as a whole, for articles written in English.
        queries = [t for t in map(term_query, [*q.terms_uz, q.text]) if t]
        if not queries:
            return 0, []
        fits = or_(*(a.search.op("@@")(ts(t)) for t in queries))
        titles = [" & ".join(re.sub(r":\*", ":*A", t).split(" & ")) for t in queries]
        score = sum(
            (points(a.search.op("@@")(ts(t)), 1) + points(a.search.op("@@")(ts(h)), 2))
            for t, h in zip(queries, titles, strict=True)
        )
        # Many are equal by this score. Without it they stood by the name of their journal in the alphabet.
        closeness = sum(func.ts_rank(a.search, ts(t), 1) for t in queries)
    where = [fits, *limits]
    total = db.scalar(select(func.count()).select_from(a).where(*where)) or 0
    order = (score.desc(), a.year.desc().nulls_last(), closeness.desc(), a.id)
    rows = db.scalars(select(a).where(*where).order_by(*order).limit(q.limit))
    return total, [_work(r) for r in rows]


def _work(r: JournalArticle) -> Work:
    journal = JOURNALS.get(r.journal)
    oai = journal is not None and journal.site == "ojs"
    record = {"verb": "GetRecord", "metadataPrefix": "oai_dc", "identifier": r.id.partition(":")[2]}
    return Work(
        source_id=f"uz_journals:{r.id}",
        title=r.title,
        authors=[Author(name=n) for n in r.authors],
        year=r.year,
        venue=journal.name if journal else None,
        doi=r.doi,
        url=f"https://doi.org/{r.doi}" if r.doi else r.url,
        abstract=r.abstract,
        open_access_url=r.url if r.license or r.pdf_url else None,
        pdf_url=r.pdf_url,
        license=r.license,
        type="article",
        provenance=Provenance(
            source="uz_journals",
            retrieved_at=r.retrieved_at,
            request_url=f"{journal.oai_url}?{urlencode(record)}" if oai else r.url,
        ),
    )
