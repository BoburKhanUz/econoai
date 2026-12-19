"""Process-wide LLM runtime: providers built from settings + shared health book. Overridable in tests."""

from dataclasses import dataclass
from functools import lru_cache
from typing import Any

from app.core.config import Settings, get_settings
from app.llm.registry import build_providers, describe
from app.llm.router import ProviderHealthBook
from app.llm.types import GenerationParams, LLMProvider


@dataclass
class LLMRuntime:
    settings: Settings
    providers: dict[str, LLMProvider]
    book: ProviderHealthBook

    def params(self) -> GenerationParams:
        return GenerationParams(
            max_output_tokens=self.settings.llm_max_output_tokens, temperature=self.settings.llm_temperature
        )

    async def status(self) -> dict[str, Any]:
        """Configuration + live health of every adapter (health cached for LLM_HEALTH_TTL_SECONDS)."""
        items = []
        for cfg in describe(self.settings):
            item: dict[str, Any] = {
                "name": cfg.name,
                "locality": cfg.locality,
                "model": cfg.model or None,
                "status": cfg.status,
                "detail": cfg.detail,
            }
            provider = self.providers.get(cfg.name)
            if provider is not None:
                h = await self.book.health(provider)
                item["status"], item["detail"] = h.status, h.detail
            items.append(item)
        return {
            "routing": self.settings.llm_routing,
            "cloud_enabled": self.settings.llm_cloud_enabled,
            "providers": items,
        }


def build_runtime(settings: Settings) -> LLMRuntime:
    return LLMRuntime(
        settings=settings,
        providers=build_providers(settings),
        book=ProviderHealthBook(settings.llm_failure_cooldown_seconds, settings.llm_health_ttl_seconds),
    )


@lru_cache
def get_llm_runtime() -> LLMRuntime:
    return build_runtime(get_settings())
