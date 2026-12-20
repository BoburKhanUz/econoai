"""Crossref `/works/{doi}` lookup for complete citation metadata (volume, issue, pages, publisher).

Uses the shared Crossref connector (polite pacing, error mapping, no secrets in stored URLs) and the
connector cache, so saving the same DOI twice costs one request per TTL window.
"""

from datetime import UTC, datetime
from typing import Any
from urllib.parse import quote

from sqlalchemy.orm import Session

from app.connectors.cache import STALE_OK_KINDS, cache_key, get_payload, put_payload
from app.connectors.crossref import CrossrefConnector
from app.connectors.types import ConnectorError
from app.references.model import Reference, reference_from_crossref


class LookupResult:
    def __init__(self, reference: Reference, provenance: dict[str, Any], message: dict[str, Any]):
        self.reference = reference
        self.provenance = provenance
        self.message = message


def _cached_result(payload: dict, retrieved_at: datetime) -> LookupResult:
    prov = {
        "source": "crossref",
        "retrieved_at": retrieved_at.isoformat(),
        "request_url": payload.get("request_url"),
        "cached": True,
        "is_sample": False,
    }
    msg = payload["message"]
    return LookupResult(reference_from_crossref(msg), prov, msg)


def work_path(doi: str) -> str:
    return "/works/" + quote(doi, safe="/:;()")


async def lookup_doi(
    connector: CrossrefConnector, doi: str, db: Session | None = None, ttl_hours: float = 0
) -> LookupResult:
    """Raises ConnectorError (kind bad_request for an unknown DOI)."""
    path = work_path(doi)
    key = cache_key("crossref", path, {})
    if db is not None and (hit := get_payload(db, key)) is not None:
        return _cached_result(*hit)
    try:
        body, public_url = await connector.fetch(path, {})
    except ConnectorError as e:
        # Stale-if-error: the last real Crossref answer for this DOI, with its original retrieval time.
        if db is not None and e.kind in STALE_OK_KINDS and (hit := get_payload(db, key, allow_stale=True)):
            return _cached_result(*hit)
        raise
    msg = (body or {}).get("message") or {}
    if not msg.get("DOI"):
        raise ConnectorError("crossref", "error", "response has no DOI")
    now = datetime.now(UTC)
    if db is not None:
        put_payload(db, key, "crossref", {"message": msg, "request_url": public_url}, ttl_hours, public_url)
    prov = {
        "source": "crossref",
        "retrieved_at": now.isoformat(),
        "request_url": public_url,
        "cached": False,
        "is_sample": False,
    }
    return LookupResult(reference_from_crossref(msg), prov, msg)
