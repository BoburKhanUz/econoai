"""Search in the harvested journals of Uzbekistan (ADR-039): our own database, nothing is sent outside."""

import asyncio
import logging
import time
from collections.abc import Callable
from typing import Any

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.connectors.base import HttpConnector
from app.connectors.types import SearchPage, SearchQuery, Work
from app.db.session import get_sessionmaker
from app.journals.service import NOT_HARVESTED, find

log = logging.getLogger(__name__)


class UzJournalsConnector(HttpConnector):
    source = "uz_journals"
    searches_authors = True
    cacheable = False  # the answer is already here, and it changes after the next harvest

    def __init__(self, *, sessions: Callable[[], Session] | None = None, **kw: Any):
        super().__init__(**kw)
        self._sessions = sessions

    async def search(self, q: SearchQuery) -> SearchPage:
        started = time.perf_counter()
        try:
            found = await asyncio.to_thread(self._find, q)
        except SQLAlchemyError as e:
            log.warning("journal search failed", exc_info=True)
            return SearchPage(source=self.source, status="unavailable", detail=type(e).__name__)
        if found is None:
            return SearchPage(source=self.source, status="not_configured", detail=NOT_HARVESTED)
        seconds = round(time.perf_counter() - started, 2)
        return SearchPage(source=self.source, status="ok", total=found[0], works=found[1], seconds=seconds)

    def _find(self, q: SearchQuery) -> tuple[int, list[Work]] | None:
        with (self._sessions or get_sessionmaker())() as db:
            return find(db, q)
