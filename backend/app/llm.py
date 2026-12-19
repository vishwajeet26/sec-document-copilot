"""OpenAI-compatible client for the configured LLM provider.

Gemini exposes an OpenAI-compatible endpoint, so the grounding judge, keyword
extraction and embeddings use the same OpenAI SDK calls for both providers.
"""

from __future__ import annotations

from functools import lru_cache

from app.config import settings


@lru_cache(maxsize=2)
def _client(provider: str):
    from openai import OpenAI  # deferred: demo mode never touches an LLM SDK

    if provider == "gemini":
        return OpenAI(api_key=settings.gemini_api_key, base_url=settings.gemini_openai_base_url)
    return OpenAI(api_key=settings.openai_api_key)


def llm_client():
    return _client(settings.llm_provider)


def parse_with_fallback(**kwargs):
    """chat.completions.parse on the light model, then each fallback model if it is unavailable."""
    from openai import APIStatusError

    models = [settings.light_model, *settings.fallback_models]
    for i, model in enumerate(models):
        try:
            return llm_client().chat.completions.parse(model=model, **kwargs)
        except APIStatusError as exc:
            if exc.status_code not in (429, 500, 502, 503, 504) or i == len(models) - 1:
                raise
    raise AssertionError("unreachable")


def embedding_client():
    return _client(settings.embedding_provider)
