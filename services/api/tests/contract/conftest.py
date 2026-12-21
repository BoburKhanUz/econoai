"""Contract tests run on the same real PostgreSQL as the integration tests (TEST_DATABASE_URL)."""

from tests.integration.conftest import migrated_db, session  # noqa: F401  (re-exported fixtures)
