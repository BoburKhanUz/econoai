"""F-04: storing an upload must not block the event loop (other requests keep being answered).

The slow part of an upload (parsing, hashing, writing, DB commit) is simulated by a blocking sleep around the
real `store_upload`, so the test does not depend on machine speed. App, uploads and health checks share one
event loop (httpx ASGITransport), as in uvicorn: if the upload blocked the loop, no health check could be
answered until it finished."""

import asyncio
import time
from pathlib import Path

import httpx
import pytest
from sqlalchemy import text

from app.auth.service import create_user
from app.main import create_app

pytestmark = [pytest.mark.integration, pytest.mark.anyio]
PW = "upload-loop-parol-1"
SLOW_SECONDS = 1.5
# Generous bound (a blocked loop would give >= SLOW_SECONDS); the real-file acceptance check is manual.
HEALTH_BOUND_SECONDS = 0.5
PDF = (Path(__file__).resolve().parents[1] / "fixtures" / "documents" / "test_uz_2pages.pdf").read_bytes()
CSV = b"Hudud;Yil;YaIM\nToshkent;2022;100,5\nToshkent;2023;110,2\n"


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
def env(session, migrated_db, tmp_path, monkeypatch):
    monkeypatch.setenv("STORAGE_DIR", str(tmp_path))
    monkeypatch.setenv("UPLOAD_MAX_MB", "1")
    from app.core.config import get_settings

    get_settings.cache_clear()
    with migrated_db.begin() as c:
        c.execute(text("TRUNCATE documents CASCADE"))
    create_user(session, "loop@uni.uz", PW)


def slow(monkeypatch, module) -> None:
    original = module.store_upload

    def store_upload(*args, **kwargs):
        time.sleep(SLOW_SECONDS)  # blocking, like pandas/openpyxl parsing or a large file write
        return original(*args, **kwargs)

    monkeypatch.setattr(module, "store_upload", store_upload)


async def upload_while_polling_health(path: str, body: bytes, filename: str) -> tuple[httpx.Response, list]:
    transport = httpx.ASGITransport(app=create_app())
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as c:
        r = await c.post("/api/auth/login", json={"email": "loop@uni.uz", "password": PW})
        assert r.status_code == 200
        done = asyncio.Event()
        latencies: list[float] = []

        async def poll() -> None:
            while not done.is_set():
                t0 = time.perf_counter()
                assert (await c.get("/api/health")).status_code == 200
                latencies.append(time.perf_counter() - t0)
                await asyncio.sleep(0.05)

        async def send() -> httpx.Response:
            try:
                return await c.post(
                    path,
                    params={"filename": filename},
                    content=body,
                    headers={"content-type": "application/octet-stream"},
                )
            finally:
                done.set()

        t0 = time.perf_counter()
        resp, _ = await asyncio.gather(send(), poll())
        assert time.perf_counter() - t0 >= SLOW_SECONDS  # the slow store really ran
        return resp, latencies


async def test_document_upload_does_not_block_health(env, monkeypatch):
    from app.documents import service

    slow(monkeypatch, service)
    resp, latencies = await upload_while_polling_health("/api/documents", PDF, "hujjat.pdf")
    assert resp.status_code == 201, resp.text
    assert len(latencies) >= 5, latencies  # answered during the upload, not only after it
    assert max(latencies) < HEALTH_BOUND_SECONDS, latencies


async def test_dataset_upload_does_not_block_health(env, monkeypatch):
    from app.datasets import service

    slow(monkeypatch, service)
    resp, latencies = await upload_while_polling_health("/api/datasets", CSV, "hududlar.csv")
    assert resp.status_code == 201, resp.text
    assert len(latencies) >= 5, latencies
    assert max(latencies) < HEALTH_BOUND_SECONDS, latencies
