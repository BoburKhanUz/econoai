from app.core.config import Settings
from app.llm.registry import build_providers, cloud_order, describe


def settings(**kw) -> Settings:
    return Settings(_env_file=None, **kw)


def test_nothing_configured_by_default_no_model_names_in_code():
    s = settings()
    assert build_providers(s) == {}
    states = {p.name: p.status for p in describe(s)}
    assert states == {"ollama": "not_configured", "anthropic": "not_configured", "openai": "not_configured"}


def test_cloud_keys_alone_do_not_enable_cloud():
    s = settings(
        llm_openai_model="m", llm_openai_api_key="k", llm_anthropic_model="m", llm_anthropic_api_key="k"
    )
    assert build_providers(s) == {}
    assert {p.name: p.status for p in describe(s)}["openai"] == "disabled"


def test_local_only_routing_disables_cloud_even_if_enabled():
    s = settings(
        llm_cloud_enabled=True, llm_routing="local_only", llm_openai_model="m", llm_openai_api_key="k"
    )
    assert "openai" not in build_providers(s)


def test_enabled_cloud_and_local_built_from_config():
    s = settings(
        llm_ollama_model="local-m",
        llm_cloud_enabled=True,
        llm_openai_model="o-m",
        llm_openai_api_key="k",
        llm_cloud_order="openai,anthropic",
    )
    p = build_providers(s)
    assert list(p) == ["ollama", "openai"]
    assert p["ollama"].locality == "local" and p["ollama"].model == "local-m"
    assert p["openai"].locality == "cloud" and p["openai"].model == "o-m"


def test_cloud_order_parsing_ignores_unknown_and_fills_missing():
    assert cloud_order(settings(llm_cloud_order=" OpenAI , foo")) == ["openai", "anthropic"]


def test_ollama_think_setting_maps_to_adapter():
    for mode, expected in (("off", False), ("on", True), ("model_default", None)):
        p = build_providers(settings(llm_ollama_model="m", llm_ollama_think=mode))
        assert p["ollama"].think is expected


def test_ollama_writes_with_the_temperature_it_was_chosen_with():
    assert build_providers(settings(llm_ollama_model="m"))["ollama"].temperature == 0.2
    assert (
        build_providers(settings(llm_ollama_model="m", llm_ollama_temperature=0.5))["ollama"].temperature
        == 0.5
    )
