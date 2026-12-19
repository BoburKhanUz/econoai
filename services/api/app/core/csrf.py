"""CSRF defence for cookie sessions (in addition to SameSite=Lax and JSON-only bodies).

State-changing requests are refused when the browser says they come from another site:
`Sec-Fetch-Site: cross-site`, or an `Origin` whose host differs from the host the user is on.
Behind the web proxy that host arrives as X-Forwarded-Host (apps/web route.ts sets it).
"""

from urllib.parse import urlsplit

from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


class CSRFOriginMiddleware:
    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and scope["method"] not in SAFE_METHODS:
            headers = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope["headers"]}
            if not _same_origin(headers):
                resp = JSONResponse(
                    {"detail": "So‘rov rad etildi: boshqa saytdan yuborilgan."}, status_code=403
                )
                await resp(scope, receive, send)
                return
        await self.app(scope, receive, send)


def _same_origin(headers: dict[str, str]) -> bool:
    if headers.get("sec-fetch-site") == "cross-site":
        return False
    origin = headers.get("origin")
    if not origin:
        return True  # non-browser clients (curl, tests) do not send Origin and carry no ambient cookies
    if origin == "null":
        return False
    host = headers.get("x-forwarded-host") or headers.get("host", "")
    return urlsplit(origin).netloc.lower() == host.split(",")[0].strip().lower()
