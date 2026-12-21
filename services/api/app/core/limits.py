"""Request body size limit for JSON endpoints.

Uvicorn and FastAPI read a whole request body into memory before validation, so without a limit one
oversized request could take the API's memory. File uploads are exempt here: their endpoints stream
the body and stop at UPLOAD_MAX_MB themselves (app/api/documents.py, app/api/datasets.py).
"""

from fastapi import HTTPException
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.config import get_settings

BODYLESS = {"GET", "HEAD", "OPTIONS"}
# (method, path) of endpoints that enforce their own, larger upload limit while streaming.
UPLOAD_ENDPOINTS = {("POST", "/api/documents"), ("POST", "/api/datasets")}


def too_large_message(limit_mb: int) -> str:
    return f"So‘rov hajmi juda katta (ko‘pi bilan {limit_mb} MB)."


class BodySizeLimitMiddleware:
    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        method = scope.get("method", "")
        if scope["type"] != "http" or method in BODYLESS or (method, scope["path"]) in UPLOAD_ENDPOINTS:
            await self.app(scope, receive, send)
            return
        limit_mb = get_settings().request_max_body_mb
        limit = limit_mb * 1024 * 1024
        declared = next((v for k, v in scope["headers"] if k == b"content-length"), b"")
        if declared.isdigit() and int(declared) > limit:
            await JSONResponse({"detail": too_large_message(limit_mb)}, status_code=413)(scope, receive, send)
            return
        received = 0

        async def limited_receive() -> Message:
            nonlocal received
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > limit:  # chunked body without (or with a false) Content-Length
                    raise HTTPException(status_code=413, detail=too_large_message(limit_mb))
            return message

        await self.app(scope, limited_receive, send)
