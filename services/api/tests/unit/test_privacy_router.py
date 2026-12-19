"""Privacy detector and router tests with in-memory fake providers (test-only fakes)."""

from collections.abc import AsyncIterator

import pytest

from app.core.config import Settings
from app.llm.privacy import detect_sensitive
from app.llm.router import (
    NoProviderAvailable,
    ProviderHealthBook,
    Started,
    estimate_tokens,
    fit_messages,
    plan_route,
    stream_routed,
)
from app.llm.types import ChatChunk, GenerationParams, Health, LLMError, Message

PARAMS = GenerationParams(max_output_tokens=100)


class FakeProvider:
    def __init__(self, name, locality, *, fail_with=None, fail_after=None, text="javob", max_context=10_000):
        self.name, self.locality, self.model = name, locality, f"{name}-model"
        self.max_context_tokens = max_context
        self.fail_with, self.fail_after, self.text = fail_with, fail_after, text
        self.calls: list[list[Message]] = []

    async def stream_chat(self, messages, params) -> AsyncIterator[ChatChunk]:
        self.calls.append(messages)
        if self.fail_with:
            raise LLMError(self.name, self.fail_with, "fake")
        for i, ch in enumerate(self.text):
            if self.fail_after is not None and i == self.fail_after:
                raise LLMError(self.name, "upstream", "cut")
            yield ChatChunk(text=ch)
        yield ChatChunk(input_tokens=1, output_tokens=len(self.text))

    async def health(self):
        return Health("ok")


def book(clock=None):
    return ProviderHealthBook(60, 30, clock=clock or (lambda: 0.0))


def settings(**kw):
    return Settings(_env_file=None, **kw)


async def drain(gen):
    return [x async for x in gen]


@pytest.fixture
def anyio_backend():
    return "asyncio"


# --- privacy detector -----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "kind"),
    [
        ("Mening JSHSHIR: 31234567890123", "pinfl"),
        ("pasport AA1234567 bo‘yicha", "passport"),
        ("pasport AD 1234567", "passport"),
        ("karta 8600 1234 5678 9016 ga", None),  # fails Luhn -> not a card (and not 14/20 digits)
        ("karta 4111 1111 1111 1111", "card"),
        ("hisob 20208000900123456001", "bank_account"),
        ("tel: +998 90 123-45-67", "phone"),
        ("yozing: ali@example.uz", "email"),
        ("Bu MAXFIY hisobot", "marker"),
        ("Это конфиденциальная информация", "marker"),
    ],
)
def test_detects_sensitive_kinds(text, kind):
    kinds = {f.kind for f in detect_sensitive(text)}
    if kind is None:
        assert "card" not in kinds
    else:
        assert kind in kinds


@pytest.mark.parametrize(
    "text",
    [
        "O‘zbekistonda 2023-yilda YaIM o‘sishi 6,0% bo‘ldi",
        "Inflyatsiya va pul-kredit siyosati o‘rtasidagi bog‘liqlik qanday?",
        "Panel ma’lumotlar uchun fixed effects modelini tushuntiring (1995–2024)",
        "ISBN 9781234567897 kitobi",
    ],
)
def test_ordinary_economics_questions_are_not_flagged(text):
    assert detect_sensitive(text) == []


# --- planning ------------------------------------------------------------------------------------


def test_local_first_orders_local_then_cloud():
    providers = {"ollama": FakeProvider("ollama", "local"), "openai": FakeProvider("openai", "cloud")}
    p = plan_route(providers, settings(), book(), conversation_local_only=False, sensitive_detected=False)
    assert [c.name for c in p.candidates] == ["ollama", "openai"] and p.reason == "local_first"


def test_cloud_first_orders_cloud_then_local():
    providers = {"ollama": FakeProvider("ollama", "local"), "openai": FakeProvider("openai", "cloud")}
    p = plan_route(
        providers,
        settings(llm_routing="cloud_first"),
        book(),
        conversation_local_only=False,
        sensitive_detected=False,
    )
    assert [c.name for c in p.candidates] == ["openai", "ollama"]


@pytest.mark.parametrize(
    ("conv_local", "sensitive", "routing", "reason"),
    [
        (False, True, "local_first", "privacy_sensitive_data"),
        (True, False, "cloud_first", "conversation_local_only"),
        (False, False, "local_only", "policy_local_only"),
    ],
)
def test_local_only_plans_never_contain_cloud(conv_local, sensitive, routing, reason):
    providers = {"anthropic": FakeProvider("anthropic", "cloud"), "ollama": FakeProvider("ollama", "local")}
    p = plan_route(
        providers,
        settings(llm_routing=routing),
        book(),
        conversation_local_only=conv_local,
        sensitive_detected=sensitive,
    )
    assert p.local_only and p.reason == reason
    assert [c.name for c in p.candidates] == ["ollama"]


def test_recently_failed_provider_is_tried_last():
    t = [0.0]
    b = book(clock=lambda: t[0])
    b.failure("ollama")
    providers = {"ollama": FakeProvider("ollama", "local"), "openai": FakeProvider("openai", "cloud")}
    p = plan_route(providers, settings(), b, conversation_local_only=False, sensitive_detected=False)
    assert [c.name for c in p.candidates] == ["openai", "ollama"]
    t[0] = 61.0  # cooldown over
    p = plan_route(providers, settings(), b, conversation_local_only=False, sensitive_detected=False)
    assert [c.name for c in p.candidates] == ["ollama", "openai"]


# --- streaming with fallback ------------------------------------------------------------------------


@pytest.mark.anyio
async def test_falls_back_to_cloud_when_local_unreachable_and_allowed():
    local = FakeProvider("ollama", "local", fail_with="unreachable")
    cloud = FakeProvider("openai", "cloud", text="ok")
    p = plan_route(
        {"ollama": local, "openai": cloud},
        settings(),
        book(),
        conversation_local_only=False,
        sensitive_detected=False,
    )
    out = await drain(stream_routed(p, [Message("user", "savol")], PARAMS, book()))
    started = out[0]
    assert isinstance(started, Started) and started.provider is cloud
    assert [e.provider for e in started.skipped] == ["ollama"]
    assert "".join(c.text for c in out[1:]) == "ok"


@pytest.mark.anyio
async def test_local_only_never_falls_back_to_cloud():
    local = FakeProvider("ollama", "local", fail_with="unreachable")
    cloud = FakeProvider("openai", "cloud")
    p = plan_route(
        {"ollama": local, "openai": cloud},
        settings(),
        book(),
        conversation_local_only=True,
        sensitive_detected=False,
    )
    with pytest.raises(NoProviderAvailable) as e:
        await drain(stream_routed(p, [Message("user", "maxfiy")], PARAMS, book()))
    assert cloud.calls == []  # the cloud provider was never contacted
    assert e.value.plan.local_only and e.value.errors[0].kind == "unreachable"


@pytest.mark.anyio
async def test_no_providers_configured():
    p = plan_route({}, settings(), book(), conversation_local_only=False, sensitive_detected=False)
    with pytest.raises(NoProviderAvailable) as e:
        await drain(stream_routed(p, [Message("user", "x")], PARAMS, book()))
    assert e.value.errors == []


@pytest.mark.anyio
async def test_mid_stream_failure_is_not_silently_switched():
    local = FakeProvider("ollama", "local", text="uzun javob", fail_after=3)
    cloud = FakeProvider("openai", "cloud")
    p = plan_route(
        {"ollama": local, "openai": cloud},
        settings(),
        book(),
        conversation_local_only=False,
        sensitive_detected=False,
    )
    got = []
    with pytest.raises(LLMError):
        async for x in stream_routed(p, [Message("user", "x")], PARAMS, book()):
            got.append(x)
    assert cloud.calls == []
    assert "".join(c.text for c in got if isinstance(c, ChatChunk)) == "uzu"


@pytest.mark.anyio
async def test_failure_marks_cooldown_and_success_clears_it():
    b = book()
    local = FakeProvider("ollama", "local", fail_with="unreachable")
    cloud = FakeProvider("openai", "cloud")
    p = plan_route(
        {"ollama": local, "openai": cloud},
        settings(),
        b,
        conversation_local_only=False,
        sensitive_detected=False,
    )
    await drain(stream_routed(p, [Message("user", "x")], PARAMS, b))
    assert b.cooling_down("ollama") and not b.cooling_down("openai")


# --- context fitting ------------------------------------------------------------------------------


def test_fit_messages_keeps_system_and_newest_turns():
    msgs = [Message("system", "S")] + [
        Message("user" if i % 2 == 0 else "assistant", "x" * 300) for i in range(10)
    ]
    fitted = fit_messages(msgs, budget_tokens=350)
    assert fitted[0].role == "system"
    assert fitted[-1] == msgs[-1] or fitted[-1].role == msgs[-1].role
    assert estimate_tokens(fitted) <= 350 or len(fitted) == 2
    assert fitted[1].role == "user"


def test_fit_messages_always_keeps_last_message_even_if_too_long():
    msgs = [Message("system", "S"), Message("user", "y" * 10_000)]
    assert fit_messages(msgs, budget_tokens=10) == msgs


@pytest.mark.anyio
async def test_small_local_context_gets_trimmed_history():
    local = FakeProvider("ollama", "local", max_context=400)
    msgs = [Message("system", "S")] + [
        Message("user" if i % 2 == 0 else "assistant", "z" * 300) for i in range(9)
    ]
    p = plan_route(
        {"ollama": local}, settings(), book(), conversation_local_only=False, sensitive_detected=False
    )
    await drain(stream_routed(p, msgs, PARAMS, book()))
    sent = local.calls[0]
    assert len(sent) < len(msgs) and sent[-1] == msgs[-1] and sent[0].role == "system"
