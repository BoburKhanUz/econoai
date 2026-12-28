"""No request keeps a database connection while it waits for something slow. Found on 2026-12-28 with 20 users
at once: five searches of twenty failed ("QueuePool limit reached") and every streamed AI answer held one."""

import asyncio

import pytest
from fastapi import Request
from fastapi.responses import StreamingResponse
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.api.chat import SessionDep
from app.auth.deps import CurrentUser
from app.auth.service import create_user
from app.db.session import get_engine
from app.main import create_app

pytestmark = pytest.mark.integration
PW = "ulanish-test-parol-1"


@pytest.fixture
def client(session):
    create_user(session, "ulanish@uni.uz", PW)
    session.commit()
    app = create_app()

    @app.get("/probe/wait")
    async def wait(request: Request, user: CurrentUser):
        await asyncio.sleep(0)
        return {"busy": get_engine().pool.checkedout()}

    @app.get("/probe/stream")
    def stream(user: CurrentUser, db: SessionDep):
        db.execute(text("SELECT 1"))  # the last statement of an endpoint opens a transaction

        async def body():
            yield str(get_engine().pool.checkedout())

        return StreamingResponse(body())

    with TestClient(app) as c:
        assert c.post("/api/auth/login", json={"email": "ulanish@uni.uz", "password": PW}).status_code == 200
        yield c


def test_a_signed_in_request_does_not_hold_the_connection_of_the_login_check(client):
    assert client.get("/probe/wait").json() == {"busy": 0}


def test_a_streamed_answer_does_not_hold_a_connection(client):
    assert client.get("/probe/stream").text == "0"
