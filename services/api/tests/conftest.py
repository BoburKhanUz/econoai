import os

import pytest

# Tests never read a developer's .env by accident: they use TEST_DATABASE_URL (or the CI default).
TEST_DB_URL = os.environ.get(
    "TEST_DATABASE_URL", "postgresql+psycopg://econoai:econoai@localhost:5432/econoai_test"
)
os.environ["DATABASE_URL"] = TEST_DB_URL
os.environ.setdefault("APP_ENV", "test")


@pytest.fixture(autouse=True)
def _clear_caches():
    from app.core.config import get_settings
    from app.db.session import get_engine
    from app.llm.runtime import get_llm_runtime
    from app.search.deps import get_connectors, get_fulltext_reader

    get_settings.cache_clear()
    get_engine.cache_clear()
    get_llm_runtime.cache_clear()
    get_connectors.cache_clear()
    get_fulltext_reader.cache_clear()
    yield
