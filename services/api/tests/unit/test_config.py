from app.core.config import Settings


def test_env_overrides_defaults(monkeypatch):
    monkeypatch.setenv("APP_ENV", "server")
    monkeypatch.setenv("WORKER_POLL_SECONDS", "2.5")
    s = Settings(_env_file=None)
    assert s.app_env == "server"
    assert s.worker_poll_seconds == 2.5


def test_database_url_uses_psycopg3_driver():
    assert Settings(_env_file=None).database_url.startswith("postgresql+psycopg://")
