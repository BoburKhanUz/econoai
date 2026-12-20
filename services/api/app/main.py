import logging

from fastapi import FastAPI

from app import __version__
from app.api import (
    admin,
    analysis,
    auth,
    chat,
    datasets,
    deep_research,
    documents,
    health,
    library,
    reports,
    research,
    search,
    system,
)
from app.core.config import get_settings
from app.core.csrf import CSRFOriginMiddleware
from app.core.disconnect import CancelOnDisconnectMiddleware
from app.core.errors import install as install_error_handlers
from app.core.limits import BodySizeLimitMiddleware
from app.core.logging import setup_logging
from app.core.request_id import RequestIdMiddleware

log = logging.getLogger("econoai.api")


def create_app() -> FastAPI:
    settings = get_settings()
    setup_logging(settings.log_level)
    server = settings.app_env == "server"
    if server and not settings.auth_cookie_secure:
        log.warning("APP_ENV=server without AUTH_COOKIE_SECURE=true: the session cookie can travel over HTTP")
    app = FastAPI(
        title="EconoAI API",
        version=__version__,
        # The API description is not published on a server (it maps every endpoint for an attacker).
        docs_url=None if server else "/api/docs",
        openapi_url=None if server else "/api/openapi.json",
        redoc_url=None,
    )
    install_error_handlers(app)  # Uzbek 422/404/405 texts
    app.add_middleware(CancelOnDisconnectMiddleware)  # innermost: a gone client stops the endpoint
    app.add_middleware(BodySizeLimitMiddleware)
    app.add_middleware(CSRFOriginMiddleware)
    app.add_middleware(RequestIdMiddleware)  # outermost: every response and log line gets the id
    app.include_router(health.router)
    app.include_router(auth.router)
    app.include_router(chat.router)
    app.include_router(search.router)
    app.include_router(library.router)
    app.include_router(documents.router)
    app.include_router(datasets.router)
    app.include_router(analysis.router)
    app.include_router(reports.router)
    app.include_router(deep_research.router)
    app.include_router(research.router)
    app.include_router(system.router)
    app.include_router(admin.router)
    return app


app = create_app()
