"""The articles the program has read (ADR-043): their full texts stay in our database and are searched for
every later question, also without the internet. The model is not trained; it is given more to read.

Only texts under an open licence are kept, with the licence, the address and the date of reading. The memory
is common to all users: it holds published works and nothing about who asked for them.
"""

import asyncio
import logging
import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sqlalchemy import func, literal, literal_column, or_, select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.connectors.cache import cache_key, get_payload, put_payload
from app.connectors.fulltext import FullText, FullTextReader, coverage, passages, says_often, text_key
from app.connectors.service import MergedWork
from app.connectors.types import Work
from app.connectors.uzbek import to_latin
from app.db.models import ReadArticle
from app.documents.embeddings import EmbeddingError, OllamaEmbedder, to_pgvector
from app.jobs import queue
from app.journals.service import index_text, term_query
from app.search import query_builder as qb

log = logging.getLogger(__name__)
CANDIDATES = 12  # articles whose passages are compared for a question
# Of one and of two subjects. Half a subject may be missing: «farm profitability» is asked for, and the
# article on the profitability of agricultural enterprises is the best one there is (real, 2026-12-31).
ABOUT = {1: 1.0, 2: 1.5}
SAID = 3  # parts of the text that speak about the first subject, when the title and the abstract do not
INDEXED = 300_000  # characters: a tsvector is limited to 1 MB
READ_LATER = 8  # works of one search read in the background
ABSTRACT_MEANT = 1500  # characters of the abstract that say what an article is about
FILL_NOW = 4  # articles without a vector that a question waits for: about half a second each
MISS_HOURS = 7 * 24.0  # a file that could not be read is not asked for again in the background
_OPEN = re.compile(
    r"(?<![a-z])cc[\s_-]*(?:by|0|zero)(?![a-z])|creative\s?commons|public[\s_-]?domain", re.IGNORECASE
)


def open_licence(value: str | None) -> bool:
    """Whether the licence lets us keep a copy: Creative Commons (all of them allow copying) or public domain.
    «Free to read» alone does not."""
    return bool(value and _OPEN.search(value))


@dataclass
class Recalled:
    work: MergedWork
    fulltext: dict[str, Any]  # like a row of tool_turn.read_works


def fulltext_row(t: FullText, found: list[Any], *, remembered: bool = False) -> dict[str, Any]:
    row = {
        "url": t.url,
        "license": t.license,
        "retrieved_at": t.retrieved_at.isoformat(),
        "n_pages": sum(map(bool, t.pages)),
        "passages": [{"page": p.page, "text": p.text} for p in found],
    }
    return {**row, "remembered": True} if remembered else row


class ArticleMemory:
    """A failure of the memory never fails a search or an answer."""

    def __init__(self, sessions: Callable[[], Session]):
        self._sessions = sessions

    # --- keeping ---

    def load(self, key: str) -> FullText | None:
        with self._sessions() as db:
            r = db.get(ReadArticle, key)
            return FullText(r.pdf_url, r.license, r.pages, r.retrieved_at) if r else None

    def save(self, key: str, w: Work, t: FullText) -> bool:
        if not open_licence(t.license) or w.provenance.is_sample:
            return False
        head = index_text(f"{w.title} {w.abstract or ''}")
        body = index_text(" ".join(t.pages))[:INDEXED]
        row = {
            "work": w.model_dump(mode="json"),
            "year": w.year,
            "pdf_url": t.url,
            "license": t.license,
            "pages": t.pages,
            "n_pages": sum(map(bool, t.pages)),
            "retrieved_at": t.retrieved_at,
            "search": func.setweight(func.to_tsvector("simple", head), literal_column("'A'")).op("||")(
                func.to_tsvector("simple", body)
            ),
        }
        with self._sessions() as db:
            db.execute(
                insert(ReadArticle)
                .values(id=key, **row)
                .on_conflict_do_update(index_elements=["id"], set_=row)
            )
            db.commit()
        return True

    # --- using ---

    def recall(self, names: list[list[str]], limit: int, year_from: int | None = None) -> list[Recalled]:
        """Articles that speak about the question, with the passages that do. Its first subject and one more
        must be named together: in the title and the abstract, or in one passage of a text that speaks about
        the first one more than once. A question with a single subject finds it in the title or the abstract
        only."""
        subjects = [n for n in names if not qb.is_place(n)] or names
        groups = [[t for n in group if (t := term_query(n))] for group in subjects]
        if limit <= 0 or not groups or not groups[0]:
            return []
        need = min(len(subjects), 2)
        first, *others = (" | ".join(f"({t})" for t in g) for g in groups if g)
        q = func.to_tsquery("simple", literal(f"({first}) & ({' | '.join(others)})" if others else first))
        a = ReadArticle
        stmt = select(a).where(a.search.op("@@")(q)).order_by(func.ts_rank(a.search, q).desc(), a.id)
        if year_from:
            stmt = stmt.where(or_(a.year.is_(None), a.year >= year_from))
        with self._sessions() as db:
            rows = list(db.scalars(stmt.limit(CANDIDATES)))
        fitting: list[tuple[bool, float, float, Recalled]] = []
        for r in rows:
            w = Work.model_validate(r.work)
            about = coverage(to_latin(f"{w.title} {w.abstract or ''}"), subjects) >= ABOUT[need]
            found = passages(r.pages, names)
            best = max((coverage(to_latin(p.text), subjects) for p in found), default=0.0)
            if (
                not found
                or not about
                and not (need > 1 and best >= need and says_often(r.pages, subjects[0], SAID))
            ):
                continue
            w.provenance.cached = True  # retrieved_at stays the date the database gave it
            kept_text = FullText(r.pdf_url, r.license, r.pages, r.retrieved_at)
            work = MergedWork(work=w, sources=[w.provenance.source], most_cited_by=w.cited_by)
            titled = coverage(to_latin(w.title), subjects)
            fitting.append(
                (about, titled, best, Recalled(work, fulltext_row(kept_text, found, remembered=True)))
            )
        fitting.sort(key=lambda f: (-f[0], -f[1], -f[2]))
        # The same article is often published in two repositories, each with its own DOI.
        once: dict[str, Recalled] = {}
        for *_, kept in fitting:
            once.setdefault(index_text(kept.work.work.title), kept)
        return list(once.values())[:limit]

    # --- by meaning (ADR-050) ---

    def embed_missing(self, embedder: OllamaEmbedder, limit: int | None = None) -> int:
        """Computes what the articles are about, for those that do not have it from this model."""
        a = ReadArticle
        stmt = (
            select(a.id, a.work["title"].astext, a.work["abstract"].astext)
            .where(or_(a.embedding_model.is_(None), a.embedding_model != embedder.model))
            .order_by(a.retrieved_at.desc(), a.id)
            .limit(limit)
        )
        with self._sessions() as db:
            rows = db.execute(stmt).all()
        done = 0
        for i in range(0, len(rows), 16):  # kept part by part: on a CPU hundreds of articles take minutes
            part = rows[i : i + 16]
            vectors = embedder.embed([f"{t}\n{(abstract or '')[:ABSTRACT_MEANT]}" for _, t, abstract in part])
            with self._sessions() as db:
                for (key, *_), vec in zip(part, vectors, strict=True):
                    db.execute(
                        text(
                            "UPDATE read_articles SET embedding = CAST(:v AS vector), embedding_model = :m "
                            "WHERE id = :id"
                        ),
                        {"v": to_pgvector(vec), "m": embedder.model, "id": key},
                    )
                db.commit()
            done += len(part)
        return done

    def about(self, question: str, embedder: OllamaEmbedder, least: float, limit: int) -> list[str]:
        """Articles whose title and abstract are at least `least` close in meaning (cosine), nearest first."""
        self.embed_missing(embedder, FILL_NOW)
        with self._sessions() as db:
            if not db.scalar(select(func.count()).where(ReadArticle.embedding_model == embedder.model)):
                return []
            rows = db.execute(
                text(
                    "SELECT id, work->>'title', 1 - (embedding <=> CAST(:v AS vector)) AS near "
                    "FROM read_articles WHERE embedding_model = :m ORDER BY near DESC, id LIMIT :n"
                ),
                {"v": to_pgvector(embedder.embed_query(question)), "m": embedder.model, "n": 3 * limit},
            ).all()
        once: dict[str, str] = {}  # the same article is often published in two repositories
        for key, title, near in rows:
            if near >= least:
                once.setdefault(index_text(title), key)
        return list(once.values())[:limit]

    def open(self, keys: list[str], *wanted: list[list[str]]) -> list[Recalled]:
        """These articles, each with the passages that speak of the first of `wanted` its text speaks of;
        without any, the abstract has to do."""
        out = []
        with self._sessions() as db:
            for key in keys:
                if (r := db.get(ReadArticle, key)) is None:
                    continue
                w = Work.model_validate(r.work)
                w.provenance.cached = True
                kept = FullText(r.pdf_url, r.license, r.pages, r.retrieved_at)
                found = next((p for names in wanted if (p := passages(r.pages, names))), [])
                row = fulltext_row(kept, found, remembered=True)
                out.append(
                    Recalled(MergedWork(work=w, sources=[w.provenance.source], most_cited_by=w.cited_by), row)
                )
        return out

    def listing(self, limit: int = 50) -> dict[str, Any]:
        """What was read, newest first, for the library page."""
        a = ReadArticle
        with self._sessions() as db:
            total, pages = db.execute(select(func.count(), func.coalesce(func.sum(a.n_pages), 0))).one()
            rows = db.execute(
                select(a.work, a.license, a.n_pages, a.pdf_url, a.retrieved_at)
                .order_by(a.retrieved_at.desc(), a.id)
                .limit(limit)
            ).all()
        return {"total": total, "pages": pages, "items": [_listed(*r) for r in rows]}


def _listed(work: dict[str, Any], licence: str, n_pages: int, pdf_url: str, at: datetime) -> dict[str, Any]:
    w = Work.model_validate(work)
    return {
        "title": w.title,
        "authors": [a.name for a in w.authors[:3]],
        "year": w.year,
        "venue": w.venue,
        "url": f"https://doi.org/{w.doi}" if w.doi else w.url or pdf_url,
        "license": licence,
        "n_pages": n_pages,
        "source": w.provenance.source,
        "read_at": at.isoformat(),
    }


async def recall(
    memory: ArticleMemory | None, names: list[list[str]], limit: int, year_from: int | None = None
) -> list[Recalled]:
    if memory is None:
        return []
    try:
        return await asyncio.to_thread(memory.recall, names, limit, year_from)
    except (SQLAlchemyError, ValueError):
        log.warning("article memory not searched", exc_info=True)
        return []


def about(
    memory: ArticleMemory | None, question: str, embedder: OllamaEmbedder | None, least: float, limit: int
) -> list[str]:
    if memory is None or embedder is None:
        return []
    try:
        return memory.about(question, embedder, least, limit)
    except (SQLAlchemyError, EmbeddingError) as e:
        log.warning("article memory not looked into: %s", e)
        return []


# --- reading more in the background ---------------------------------------------------------------


def worth_reading(works: list[Work]) -> list[Work]:
    """Open texts we may keep. The licence of a Zenodo record is known only when its record is opened."""
    return [
        w
        for w in works
        if FullTextReader.readable(w)
        and not w.provenance.is_sample
        and (open_licence(w.license) or (w.doi or "").startswith("10.5281/zenodo."))
    ]


def read_later(db: Session, works: list[Work]) -> int | None:
    """Asks the worker to read the works of a search that the answer did not wait for."""
    wanted = worth_reading(works)[:READ_LATER]
    if not wanted:
        return None
    # One attempt: the works are found again by the next question on the subject.
    payload = {"works": [w.model_dump(mode="json") for w in wanted]}
    return queue.enqueue(db, "read_articles", payload, max_attempts=1)


async def read_all(
    works: list[Work], reader: FullTextReader, sessions: Callable[[], Session]
) -> dict[str, int]:
    """Reads the works that are not in the memory yet. What can not be read is not tried again for a week."""

    def known(w: Work) -> str | None:
        with sessions() as db:
            if db.scalar(select(ReadArticle.id).where(ReadArticle.id == text_key(w))):
                return "known"
            return "missed" if get_payload(db, _miss_key(w)) else None

    def missed(w: Work) -> None:
        with sessions() as db:
            put_payload(db, _miss_key(w), "fulltext_miss", {"id": text_key(w)}, MISS_HOURS, w.pdf_url or "")

    async def one(w: Work) -> str:
        if state := await asyncio.to_thread(known, w):
            return state
        t = await reader.read(w)
        if t is None:
            await asyncio.to_thread(missed, w)
            return "missed"
        return "read" if open_licence(t.license) else "not_kept"  # the reader itself keeps it

    states = await asyncio.gather(*(one(w) for w in works))
    return {s: states.count(s) for s in ("read", "known", "missed", "not_kept")}


def _miss_key(w: Work) -> str:
    return cache_key("fulltext_miss", text_key(w), {})
