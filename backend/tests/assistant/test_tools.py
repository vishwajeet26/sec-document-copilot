import asyncio
import uuid
from datetime import date
from types import SimpleNamespace

from app.assistant.tools import MAX_TOOL_ROUNDS, offer_within_budget
from app.retrieval.types import RetrievedPassage, format_passages_for_agent


def _passage(text: str, neighbors: list[RetrievedPassage] | None = None) -> RetrievedPassage:
    return RetrievedPassage(
        chunk_id=uuid.uuid4(), document_id=uuid.uuid4(), chunk_index=0, text=text, page=None,
        section=None, fusion_score=0.5, ticker="AAPL", company_name="Apple Inc.", form="10-K",
        filing_date=date(2025, 11, 1), neighbors=neighbors or [],
    )


def test_tools_are_withdrawn_after_last_round():
    tool = object()
    within = SimpleNamespace(run_step=MAX_TOOL_ROUNDS)
    spent = SimpleNamespace(run_step=MAX_TOOL_ROUNDS + 1)
    assert asyncio.run(offer_within_budget(within, tool)) is tool
    assert asyncio.run(offer_within_budget(spent, tool)) is None


def test_already_shown_text_is_not_repeated():
    neighbor = _passage("neighbor text")
    old, new = _passage("old text", [neighbor]), _passage("new text")
    output = format_passages_for_agent(
        [old, new], already_shown={old.chunk_id, neighbor.chunk_id}
    )
    assert "old text" not in output and "neighbor text" not in output
    assert str(old.chunk_id) in output
    assert "new text" in output
