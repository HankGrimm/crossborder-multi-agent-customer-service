import app.llm as llm

ENV_KEYS = ["LLM_API_KEY", "LLM_BASE_URL", "LLM_MODEL", "LLM_PROVIDER",
            "OPENROUTER_API_KEY", "ZAI_API_KEY", "GEMINI_API_KEY"]


def _clear(monkeypatch):
    for k in ENV_KEYS:
        monkeypatch.delenv(k, raising=False)


def test_no_key_deterministic_fallback(monkeypatch):
    _clear(monkeypatch)
    assert llm.configured_providers() == []
    assert llm.llm_status()["provider"] == "deterministic-fallback"
    assert llm.maybe_polish("草稿回答 [KB-001-zh]", "zh") == "草稿回答 [KB-001-zh]"


def test_provider_chain_order_and_status_no_key_leak(monkeypatch):
    _clear(monkeypatch)
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-test-openrouter")
    monkeypatch.setenv("ZAI_API_KEY", "sk-test-zai")
    monkeypatch.setenv("GEMINI_API_KEY", "sk-test-gemini")
    providers = llm.configured_providers()
    assert [p.name for p in providers] == ["openrouter", "zai", "gemini"]
    assert providers[0].model == "z-ai/glm-5.3:free"
    assert providers[1].model == "glm-4.7-flash"
    assert providers[2].model == "gemini-4-hydrogen"
    status = llm.llm_status()
    assert status["provider"] == "openrouter"
    assert "sk-test" not in str(status)


def test_generic_override_and_provider_pin(monkeypatch):
    _clear(monkeypatch)
    monkeypatch.setenv("OPENROUTER_API_KEY", "k1")
    monkeypatch.setenv("GEMINI_API_KEY", "k2")
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    assert llm.configured_providers()[0].name == "gemini"
    monkeypatch.delenv("LLM_PROVIDER")
    monkeypatch.setenv("LLM_API_KEY", "k3")
    monkeypatch.setenv("LLM_BASE_URL", "https://example.com/v1")
    monkeypatch.setenv("LLM_MODEL", "some-model")
    first = llm.configured_providers()[0]
    assert (first.name, first.model) == ("generic", "some-model")


def test_fallback_on_provider_failure(monkeypatch):
    _clear(monkeypatch)
    monkeypatch.setenv("OPENROUTER_API_KEY", "k1")
    monkeypatch.setenv("ZAI_API_KEY", "k2")
    calls = []

    def fake_call(provider, draft):
        calls.append(provider.name)
        if provider.name == "openrouter":
            raise RuntimeError("429 rate limited")
        return "润色后回答"

    monkeypatch.setattr(llm, "_call_provider", fake_call)
    assert llm.maybe_polish("草稿", "zh") == "润色后回答"
    assert calls == ["openrouter", "zai"]


def test_all_providers_fail_returns_draft(monkeypatch):
    _clear(monkeypatch)
    monkeypatch.setenv("OPENROUTER_API_KEY", "k1")
    monkeypatch.setattr(llm, "_call_provider",
                        lambda p, d: (_ for _ in ()).throw(TimeoutError()))
    assert llm.maybe_polish("草稿", "zh") == "草稿"
