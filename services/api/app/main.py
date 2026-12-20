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
from app.core.logging import setup_logging
from app.core.request_id import RequestIdMiddleware


def create_app() -> FastAPI:
    setup_logging(get_settings().log_level)
    app = FastAPI(
        title="EconoAI API", version=__version__, docs_url="/api/docs", openapi_url="/api/openapi.json"
    )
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
