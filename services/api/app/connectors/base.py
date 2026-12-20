"""HTTP plumbing shared by connectors: client, polite pacing, error mapping."""

import asyncio
import re
import time
from datetime import UTC, datetime
from html import unescape
from typing import Any

import httpx

from app.connectors.types import (
    ConnectorError,
    ConnectorStatus,
    ErrorKind,
    Provenance,
    SearchPage,
    SearchQuery,
    SourceName,
)


def kind_for_status(code: int) -> ErrorKind:
    if code in (401, 403):
        return "unauthorized"
    if code == 429:
        return "rate_limited"
    if code in (400, 404, 422):
        return "bad_request"
    if code >= 500:
        return "unavailable"
    return "error"


STATUS_FOR_KIND: dict[ErrorKind, ConnectorStatus] = {
    "unauthorized": "unauthorized",
    "rate_limited": "rate_limited",
    "unavailable": "unavailable",
    "bad_request": "error",
    "error": "error",
}


class HttpConnector:
    """Base class. `transport` is injectable so unit tests never touch the network."""

    source: SourceName
    base_url: str
    min_interval_seconds: float = 0.0  # polite pacing per process (Crossref: 1 req/s, arXiv: 3 s)

    def __init__(
        self,
        *,
        user_agent: str,
        timeout_seconds: float = 20.0,
        base_url: str | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
    ):
        self.user_agent = user_agent
        self.timeout_seconds = timeout_seconds
        if base_url:
            self.base_url = base_url.rstrip("/")
        self._transport = transport
        self._pace_lock = asyncio.Lock()
        self._last_request = 0.0

    # --- to implement ---
    def configured(self) -> bool:
        return True

    def not_configured_reason(self) -> str:
        return ""

    def build_request(self, q: SearchQuery) -> tuple[str, dict[str, Any]]:
        raise NotImplementedError

    def parse(self, body: Any, prov: Provenance) -> tuple[int | None, list]:
        raise NotImplementedError

    def secret_params(self) -> dict[str, str]:
        """Query parameters carrying secrets: sent, but never recorded in provenance or cache keys."""
        return {}

    def headers(self) -> dict[str, str]:
        return {"User-Agent": self.user_agent, "Accept": "application/json"}

    def decode(self, resp: httpx.Response) -> Any:
        return resp.json()

    # --- shared ---
    def client(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(
            transport=self._transport,
            timeout=httpx.Timeout(self.timeout_seconds, connect=min(5.0, self.timeout_seconds)),
            headers=self.headers(),
            follow_redirects=True,
        )

    async def _pace(self) -> None:
        if self.min_interval_seconds <= 0:
            return
        async with self._pace_lock:
            wait = self._last_request + self.min_interval_seconds - time.monotonic()
            if wait > 0:
                await asyncio.sleep(wait)
            self._last_request = time.monotonic()

    async def fetch(self, path: str, params: dict[str, Any]) -> tuple[Any, str]:
        """GET base_url+path; returns (decoded body, public request URL). Raises ConnectorError."""
        url = f"{self.base_url}{path}"
        public_url = str(httpx.URL(url, params=params))
        await self._pace()
        try:
            async with self.client() as c:
                resp = await c.get(url, params={**params, **self.secret_params()})
        except (httpx.TimeoutException, httpx.NetworkError, httpx.RemoteProtocolError, httpx.ProxyError) as e:
            raise ConnectorError(self.source, "unavailable", type(e).__name__) from e
        except httpx.HTTPError as e:
            raise ConnectorError(self.source, "error", type(e).__name__) from e
        if resp.status_code >= 400:
            retry_after = _retry_after(resp.headers.get("retry-after"))
            raise ConnectorError(
                self.source,
                kind_for_status(resp.status_code),
                f"HTTP {resp.status_code}: {resp.text[:200]}",
                retry_after=retry_after,
            )
        try:
            return self.decode(resp), public_url
        except ValueError as e:
            raise ConnectorError(self.source, "error", f"invalid response body: {e}") from e

    def request_key(self, q: SearchQuery) -> tuple[str, dict[str, Any]]:
        return self.build_request(q)

    async def search(self, q: SearchQuery) -> SearchPage:
        """Live search (no cache). Errors become a page with a status, never an exception."""
        started = time.perf_counter()
        if not self.configured():
            reason = self.not_configured_reason()
            return SearchPage(source=self.source, status="not_configured", detail=reason)
        try:
            path, params = self.build_request(q)
            body, public_url = await self.fetch(path, params)
            prov = Provenance(source=self.source, retrieved_at=datetime.now(UTC), request_url=public_url)
            try:
                total, works = self.parse(body, prov)
            except (ValueError, KeyError, TypeError, AttributeError, SyntaxError) as e:
                # SyntaxError covers xml.etree.ElementTree.ParseError
                raise ConnectorError(self.source, "error", f"unparseable response: {type(e).__name__}") from e
        except ConnectorError as e:
            return SearchPage(
                source=self.source,
                status=STATUS_FOR_KIND[e.kind],
                detail=e.detail[:300],
                seconds=round(time.perf_counter() - started, 2),
            )
        return SearchPage(
            source=self.source,
            status="ok",
            total=total,
            works=works[: q.limit],
            seconds=round(time.perf_counter() - started, 2),
        )


def _retry_after(raw: str | None) -> float | None:
    if not raw:
        return None
    try:
        return float(raw)
    except ValueError:
        return None


def clean_text(raw: str | None) -> str | None:
    """Strip JATS/HTML tags (Crossref abstracts) and collapse whitespace."""
    if not raw:
        return None
    text = re.sub(r"<[^>]+>", " ", raw)
    text = re.sub(r"\s+", " ", unescape(text)).strip()
    return text or None
