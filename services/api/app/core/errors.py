"""Uzbek texts for the framework's own error replies (users see `detail`, rule 9).

- 422 request validation: the list structure (loc, type) stays, `msg` becomes Uzbek with the field name,
  so the web client (which shows `detail[0].msg`) needs no change.
- 404 / 405 and other HTTP errors raised with Starlette's default English phrase get an Uzbek one;
  errors raised by our endpoints already carry their own Uzbek `detail` and are left as they are.
- Unhandled errors (500) are answered by app.core.request_id.
"""

from http import HTTPStatus
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exception_handlers import http_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

HTTP_TEXTS = {
    400: "So‘rov noto‘g‘ri.",
    401: "Tizimga kiring.",
    403: "Bu amalga ruxsat yo‘q.",
    404: "Topilmadi.",
    405: "Bu so‘rov usuli qo‘llab-quvvatlanmaydi.",
    413: "So‘rov hajmi juda katta.",
    415: "Fayl turi qo‘llab-quvvatlanmaydi.",
    429: "Juda ko‘p so‘rov. Birozdan keyin qayta urinib ko‘ring.",
}


def _validation_text(error: dict[str, Any]) -> str:
    kind = error.get("type", "")
    ctx = error.get("ctx") or {}
    if kind == "missing":
        return "majburiy, lekin kiritilmagan"
    if kind == "string_too_short":
        return f"juda qisqa (kamida {ctx.get('min_length', '?')} belgi)"
    if kind == "string_too_long":
        return f"juda uzun (ko‘pi bilan {ctx.get('max_length', '?')} belgi)"
    if kind == "too_short":
        return f"elementlar juda kam (kamida {ctx.get('min_length', '?')} ta)"
    if kind == "too_long":
        return f"elementlar juda ko‘p (ko‘pi bilan {ctx.get('max_length', '?')} ta)"
    if kind in ("greater_than", "greater_than_equal", "less_than", "less_than_equal"):
        return "qiymat ruxsat etilgan chegaradan tashqarida"
    if kind in ("literal_error", "enum"):
        return "ruxsat etilmagan qiymat"
    if kind == "uuid_parsing" or kind == "uuid_type":
        return "identifikator noto‘g‘ri"
    if kind in ("json_invalid", "json_type"):
        return "JSON noto‘g‘ri"
    if kind.endswith("_parsing") or kind.endswith("_type"):
        return "qiymat turi noto‘g‘ri"
    return "qiymat noto‘g‘ri"


def _field(loc: tuple | list) -> str:
    names = [str(p) for p in loc if p not in ("body", "query", "path", "header", "cookie")]
    return ".".join(names)


def uzbek_validation_errors(errors: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out = []
    for e in errors:
        field, text = _field(e.get("loc", ())), _validation_text(e)
        out.append(
            {
                "loc": list(e.get("loc", ())),
                "type": e.get("type"),
                "msg": f"«{field}»: {text}" if field else text,
            }
        )
    return out


async def validation_error_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    return JSONResponse({"detail": uzbek_validation_errors(list(exc.errors()))}, status_code=422)


async def uzbek_http_error_handler(request: Request, exc: StarletteHTTPException):
    status = exc.status_code
    try:
        default = HTTPStatus(status).phrase
    except ValueError:
        default = None
    if exc.detail == default and status in HTTP_TEXTS:
        exc = StarletteHTTPException(status, HTTP_TEXTS[status], headers=exc.headers)
    return await http_exception_handler(request, exc)


def install(app: FastAPI) -> None:
    app.add_exception_handler(RequestValidationError, validation_error_handler)
    app.add_exception_handler(StarletteHTTPException, uzbek_http_error_handler)
