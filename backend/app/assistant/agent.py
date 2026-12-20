"""Document agent: PydanticAI (OpenAI or Gemini) when an LLM is configured, else extractive."""

from __future__ import annotations

import time
from pathlib import Path

from app.assistant.deps import DocumentAgentDeps
from app.assistant.outputs import GroundedAnswer
from app.assistant.status import emit_agent_done, emit_agent_start
from app.config import settings

_INSTRUCTIONS_PATH = Path(__file__).with_name("instructions.md")
INSTRUCTIONS = _INSTRUCTIONS_PATH.read_text(encoding="utf-8")

_document_agent = None


def _chat_model():
    if settings.llm_provider == "gemini":
        # Native Gemini API: it round-trips the "thought signatures" Gemini 3
        # models require between tool calls, which the OpenAI-compatible
        # endpoint does not.
        from pydantic_ai.models.fallback import FallbackModel
        from pydantic_ai.models.google import GoogleModel
        from pydantic_ai.providers.google import GoogleProvider

        provider = GoogleProvider(api_key=settings.gemini_api_key)
        models = [GoogleModel(name, provider=provider) for name in [settings.chat_model, *settings.fallback_models]]
        # Free-tier models are often briefly overloaded; switch model instead of failing.
        return FallbackModel(*models) if len(models) > 1 else models[0]

    from pydantic_ai.models.openai import OpenAIChatModel
    from pydantic_ai.providers.openai import OpenAIProvider

    return OpenAIChatModel(
        settings.chat_model, provider=OpenAIProvider(api_key=settings.openai_api_key)
    )


def get_document_agent():
    global _document_agent
    if _document_agent is None:
        from pydantic_ai import Agent, Tool

        from app.assistant.tools import (
            offer_within_budget,
            read_chunk,
            read_chunks,
            read_surrounding_chunks,
            search_filings,
        )

        _document_agent = Agent(
            _chat_model(),
            deps_type=DocumentAgentDeps,
            output_type=GroundedAnswer,
            instructions=INSTRUCTIONS,
            tools=[
                Tool(tool, prepare=offer_within_budget)
                for tool in (search_filings, read_chunks, read_chunk, read_surrounding_chunks)
            ],
        )
    return _document_agent


_TRANSIENT_STATUS = {429, 500, 502, 503, 504}
_TRANSIENT_RETRIES = 3


def _run_pydantic_agent(query: str, deps: DocumentAgentDeps) -> GroundedAnswer:
    from pydantic_ai import UsageLimits
    from pydantic_ai.exceptions import FallbackExceptionGroup, ModelHTTPError

    emit_agent_start(deps, model=settings.chat_model)
    for attempt in range(_TRANSIENT_RETRIES + 1):
        try:
            result = get_document_agent().run_sync(
                query,
                deps=deps,
                message_history=deps.message_history,
                usage_limits=UsageLimits(request_limit=settings.openai_agent_request_limit),
            )
            break
        except (ModelHTTPError, FallbackExceptionGroup) as exc:
            # Free tiers return 429 (rate limit) and 503 (overloaded) routinely.
            status = getattr(exc, "status_code", 503)  # a group means every model failed
            if status not in _TRANSIENT_STATUS or attempt == _TRANSIENT_RETRIES:
                raise
            time.sleep(5 * 2**attempt)
    deps.message_history = result.all_messages()
    emit_agent_done(deps)
    return result.output


def run_document_agent(query: str, deps: DocumentAgentDeps) -> GroundedAnswer:
    if not settings.llm_enabled:
        from app.assistant.demo_agent import run_demo_agent

        return run_demo_agent(query, deps)
    return _run_pydantic_agent(query, deps)
