"""Optional multi-provider LLM chain (OpenAI-compatible), env-configured.

The system is fully functional without any API key: deterministic intent
routing + template answers grounded in retrieved knowledge / tool results.
If keys are configured, ``maybe_polish`` asks a model to rephrase an
already-grounded draft answer.  Providers are tried in order; on
429 / timeout / error it falls through to the next, and if all fail (or
none is configured) the deterministic draft is returned unchanged, so the
demo always works.  The LLM never decides routing, tool calls, or refund
approval — those stay in deterministic code.

Provider chain (all values from environment, no key is ever hard-coded):
  0. generic override: LLM_API_KEY + LLM_BASE_URL + LLM_MODEL
  1. OpenRouter: OPENROUTER_API_KEY, https://openrouter.ai/api/v1,
     model z-ai/glm-5.3:free
  2. Z.ai: ZAI_API_KEY, https://api.z.ai/api/paas/v4, model glm-4.7-flash
     (concurrency 1: calls are serialised with a lock, 429 backs off)
  3. Google Gemini: GEMINI_API_KEY,
     https://generativelanguage.googleapis.com/v1beta/openai/,
     model gemini-4-hydrogen
LLM_PROVIDER (openrouter|zai|gemini|generic) optionally pins the first
provider to try; the rest remain as fallbacks.
"""
from __future__ import annotations

import os
import threading
import time
from dataclasses import dataclass


@dataclass(frozen=True)
class Provider:
    name: str
    base_url: str
    model: str
    api_key: str


_DEFAULTS = [
    ("openrouter", "OPENROUTER_API_KEY", "https://openrouter.ai/api/v1",
     "z-ai/glm-5.3:free"),
    ("zai", "ZAI_API_KEY", "https://api.z.ai/api/paas/v4", "glm-4.7-flash"),
    ("gemini", "GEMINI_API_KEY",
     "https://generativelanguage.googleapis.com/v1beta/openai/",
     "gemini-4-hydrogen"),
]

_zai_lock = threading.Lock()


def configured_providers() -> list[Provider]:
    providers: list[Provider] = []
    if os.environ.get("LLM_API_KEY"):
        providers.append(Provider(
            name="generic",
            base_url=os.environ.get("LLM_BASE_URL", "https://api.openai.com/v1"),
            model=os.environ.get("LLM_MODEL", "gpt-4o-mini"),
            api_key=os.environ["LLM_API_KEY"],
        ))
    for name, env_key, base_url, model in _DEFAULTS:
        key = os.environ.get(env_key)
        if key:
            providers.append(Provider(name, base_url, model, key))
    preferred = os.environ.get("LLM_PROVIDER", "").strip().lower()
    if preferred:
        providers.sort(key=lambda p: 0 if p.name == preferred else 1)
    return providers


def llm_enabled() -> bool:
    return bool(configured_providers())


def llm_status() -> dict:
    """Provider/model info for /health — never includes keys."""
    providers = configured_providers()
    if not providers:
        return {"provider": "deterministic-fallback", "model": None, "chain": []}
    return {
        "provider": providers[0].name,
        "model": providers[0].model,
        "chain": [{"provider": p.name, "model": p.model} for p in providers],
    }


def _call_provider(provider: Provider, draft: str) -> str:
    import httpx

    def _request() -> str:
        resp = httpx.post(
            f"{provider.base_url.rstrip('/')}/chat/completions",
            headers={"Authorization": f"Bearer {provider.api_key}"},
            json={
                "model": provider.model,
                "temperature": 0.2,
                "messages": [
                    {"role": "system", "content":
                     "Rewrite the customer-service draft politely in the same "
                     "language. Keep every fact, number, order id and citation "
                     "marker like [KB-001-zh] unchanged. Do not add facts."},
                    {"role": "user", "content": draft},
                ],
            },
            timeout=12.0,
        )
        if resp.status_code == 429:
            raise _RateLimited(provider.name)
        resp.raise_for_status()
        return resp.json()["choices"][0]["message"]["content"].strip()

    if provider.name == "zai":
        # Z.ai free tier allows concurrency 1: serialise + back off on 429
        with _zai_lock:
            try:
                return _request()
            except _RateLimited:
                time.sleep(1.5)
                return _request()
    return _request()


class _RateLimited(Exception):
    pass


def maybe_polish(draft: str, language: str) -> str:
    if not draft:
        return draft
    for provider in configured_providers():
        try:
            text = _call_provider(provider, draft)
            if text:
                return text
        except Exception:
            continue  # 429 / timeout / error -> next provider
    return draft
