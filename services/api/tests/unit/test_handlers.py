import pytest

from app.jobs.handlers import HANDLERS, ping


def test_ping_echoes_payload():
    out = ping({"echo": "salom"})
    assert out["pong"] is True and out["echo"] == "salom"


def test_ping_can_be_asked_to_fail():
    with pytest.raises(RuntimeError):
        ping({"fail": True})


def test_registry_contains_ping():
    assert HANDLERS["ping"] is ping


def test_registry_contains_deep_research():
    from app.jobs.handlers import deep_research

    assert HANDLERS["deep_research"] is deep_research
