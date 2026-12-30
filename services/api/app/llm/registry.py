"""Builds providers from configuration only. Nothing here names a model (ADR-002)."""

from dataclasses import dataclass
from typing import Literal

import httpx

from app.core.config import Settings
from app.llm.anthropic import AnthropicProvider
from app.llm.http import Timeouts
from app.llm.ollama import OllamaProvider
from app.llm.openai import OpenAIProvider
from app.llm.types import LLMProvider, Locality

ConfigStatus = Literal["configured", "not_configured", "disabled"]
CLOUD_ADAPTERS = ("anthropic", "openai")


@dataclass(frozen=True)
class ProviderConfig:
    name: str
    locality: Locality
    model: str
    status: ConfigStatus
    detail: str | None = None


def describe(settings: Settings) -> list[ProviderConfig]:
    """Configuration state of every adapter (no network calls)."""
    out = [
        ProviderConfig(
            "ollama",
            "local",
            settings.llm_ollama_model,
            "configured" if settings.llm_ollama_model else "not_configured",
            None if settings.llm_ollama_model else "LLM_OLLAMA_MODEL bo‘sh",
        )
    ]
    for name in CLOUD_ADAPTERS:
        model = getattr(settings, f"llm_{name}_model")
        key = getattr(settings, f"llm_{name}_api_key").get_secret_value()
        if not model or not key:
            status: ConfigStatus = "not_configured"
            detail = f"LLM_{name.upper()}_MODEL va LLM_{name.upper()}_API_KEY kerak"
        elif not settings.llm_cloud_enabled or settings.llm_routing == "local_only":
            status, detail = "disabled", "bulutli API o‘chirilgan (LLM_CLOUD_ENABLED / LLM_ROUTING)"
        else:
            status, detail = "configured", None
        out.append(ProviderConfig(name, "cloud", model, status, detail))
    return out


def cloud_order(settings: Settings) -> list[str]:
    seen: list[str] = []
    for raw in settings.llm_cloud_order.split(","):
        name = raw.strip().lower()
        if name in CLOUD_ADAPTERS and name not in seen:
            seen.append(name)
    return seen + [n for n in CLOUD_ADAPTERS if n not in seen]


def build_providers(
    settings: Settings, transport: httpx.AsyncBaseTransport | None = None
) -> dict[str, LLMProvider]:
    """Only providers that are configured AND allowed. Cloud adapters are absent unless cloud is enabled."""
    timeouts = Timeouts(
        settings.llm_connect_timeout_seconds,
        settings.llm_read_timeout_seconds,
        settings.llm_first_token_timeout_seconds,
    )
    states = {p.name: p for p in describe(settings)}
    providers: dict[str, LLMProvider] = {}
    if states["ollama"].status == "configured":
        providers["ollama"] = OllamaProvider(
            base_url=settings.llm_ollama_base_url,
            model=settings.llm_ollama_model,
            max_context_tokens=settings.llm_ollama_max_context,
            think={"off": False, "on": True, "model_default": None}[settings.llm_ollama_think],
            temperature=settings.llm_ollama_temperature,
            timeouts=timeouts,
            transport=transport,
        )
    adapters = {"openai": OpenAIProvider, "anthropic": AnthropicProvider}
    for name in cloud_order(settings):
        if states[name].status != "configured":
            continue
        providers[name] = adapters[name](
            api_key=getattr(settings, f"llm_{name}_api_key").get_secret_value(),
            base_url=getattr(settings, f"llm_{name}_base_url"),
            model=getattr(settings, f"llm_{name}_model"),
            max_context_tokens=getattr(settings, f"llm_{name}_max_context"),
            timeouts=timeouts,
            transport=transport,
        )
    return providers
