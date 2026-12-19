"""Scopus connector (ADR-006): status only until an API key and institutional access are confirmed.

- No key → `not_configured`; no request is sent and no sample result is ever returned.
- Key present → a minimal real request decides `ok` / `unauthorized` (spike 02: missing key → 401
  AUTHENTICATION_ERROR, invalid key → 401 APIKEY_INVALID). Search parsing is NOT implemented yet:
  it will be written against real responses once access exists (untested otherwise).
- No scraping, ever.
"""

from pydantic import SecretStr

from app.connectors.base import STATUS_FOR_KIND, HttpConnector
from app.connectors.types import ConnectorError, ConnectorStatus, SearchPage, SearchQuery


class ScopusConnector(HttpConnector):
    source = "scopus"
    base_url = "https://api.elsevier.com"

    def __init__(self, *, api_key: SecretStr | None = None, insttoken: SecretStr | None = None, **kw):
        super().__init__(**kw)
        self.api_key = api_key.get_secret_value() if api_key else ""
        self.insttoken = insttoken.get_secret_value() if insttoken else ""

    def configured(self) -> bool:
        return bool(self.api_key)

    def not_configured_reason(self) -> str:
        return "Scopus API kaliti yo‘q (kutubxona orqali institutsional ruxsat kerak)"

    def headers(self) -> dict[str, str]:
        h = super().headers()
        if self.api_key:
            h["X-ELS-APIKey"] = self.api_key
        if self.insttoken:
            h["X-ELS-Insttoken"] = self.insttoken
        return h

    async def check(self) -> tuple[ConnectorStatus, str]:
        if not self.configured():
            return "not_configured", self.not_configured_reason()
        try:
            await self.fetch("/content/search/scopus", {"query": "TITLE(economics)", "count": 1})
        except ConnectorError as e:
            return STATUS_FOR_KIND[e.kind], e.detail[:200]
        return "ok", ""

    async def search(self, q: SearchQuery) -> SearchPage:
        if not self.configured():
            return SearchPage(source="scopus", status="not_configured", detail=self.not_configured_reason())
        return SearchPage(
            source="scopus",
            status="error",
            detail="Scopus qidiruvi hali amalga oshirilmagan: haqiqiy ruxsat bilan sinalgach qo‘shiladi",
        )
