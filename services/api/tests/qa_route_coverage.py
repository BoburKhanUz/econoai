"""Opt-in pytest plugin: records which API endpoints the test suite actually calls (QA coverage map).

Not a test module (no `test_` prefix) and not loaded by default. Usage from services/api:

    PYTHONPATH=. QA_ROUTE_COVERAGE_OUT=/tmp/routes.json uv run pytest -q -p tests.qa_route_coverage

The JSON lists every OpenAPI operation of `app.main.create_app()` with the tests that reached its handler
and the HTTP status codes they got. Requests refused before routing (CSRF middleware) are not counted.
It only observes: it wraps `APIRoute.handle` and changes no request or response.
"""

import json
import os
from collections import defaultdict

import pytest
from fastapi.routing import APIRoute

_current: dict[str, str | None] = {"test": None}
_hits: dict[tuple[str, str], dict[str, set]] = defaultdict(lambda: {"tests": set(), "statuses": set()})
_original_handle = APIRoute.handle


async def _recording_handle(self, scope, receive, send):
    key = (scope.get("method", "?"), self.path)

    async def _send(message):
        if message.get("type") == "http.response.start":
            _hits[key]["statuses"].add(int(message["status"]))
        await send(message)

    if _current["test"]:
        _hits[key]["tests"].add(_current["test"])
    await _original_handle(self, scope, receive, _send)


def pytest_configure(config):
    APIRoute.handle = _recording_handle


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_protocol(item, nextitem):
    _current["test"] = item.nodeid
    yield
    _current["test"] = None


def pytest_sessionfinish(session, exitstatus):
    APIRoute.handle = _original_handle
    out = os.environ.get("QA_ROUTE_COVERAGE_OUT")
    if not out:
        return
    from app.main import create_app

    operations = [
        (method.upper(), path) for path, ops in create_app().openapi()["paths"].items() for method in ops
    ]
    report = []
    for method, path in operations:
        hit = _hits.get((method, path), {"tests": set(), "statuses": set()})
        report.append(
            {
                "method": method,
                "path": path,
                "tests": sorted(hit["tests"]),
                "statuses": sorted(hit["statuses"]),
            }
        )
    with open(out, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=1, ensure_ascii=False)
