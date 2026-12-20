import uuid

from app.assistant.deps import TurnRegistry
from app.assistant.outputs import Citation, GroundedAnswer
from app.grounding.validator import (
    GroundingValidator,
    prune_unreferenced_citations,
)
from app.retrieval.types import RetrievedPassage
from datetime import date


def _passage(chunk_id: uuid.UUID, text: str) -> RetrievedPassage:
    return RetrievedPassage(
        chunk_id=chunk_id,
        document_id=uuid.uuid4(),
        chunk_index=0,
        text=text,
        page=None,
        section=None,
        fusion_score=0.5,
        ticker="AAPL",
        company_name="Apple Inc.",
        form="10-K",
        filing_date=date(2025, 11, 1),
    )


def _registry(*passages: RetrievedPassage) -> TurnRegistry:
    registry = TurnRegistry()
    registry.register_many(list(passages))
    return registry


def test_valid_answer_passes():
    chunk = uuid.uuid4()
    passage = _passage(chunk, "iPhone revenue grew 7 percent in fiscal 2025.")
    answer = GroundedAnswer(
        answer="iPhone revenue grew [1].",
        citations=[Citation(citation_index=1, chunk_id=chunk, excerpt="iPhone revenue grew 7 percent")],
    )
    result = GroundingValidator().validate_sync(answer, _registry(passage))
    assert result.ok


def test_unretrieved_chunk_fails():
    answer = GroundedAnswer(
        answer="Something [1].",
        citations=[Citation(citation_index=1, chunk_id=uuid.uuid4(), excerpt="Something")],
    )
    result = GroundingValidator().validate_sync(answer, _registry())
    assert not result.ok
    assert "retrieved" in result.error


def test_noncontiguous_indices_fail():
    chunk_a, chunk_b = uuid.uuid4(), uuid.uuid4()
    passages = [_passage(chunk_a, "text text text"), _passage(chunk_b, "more text")]
    answer = GroundedAnswer(
        answer="A [1] b [3].",
        citations=[
            Citation(citation_index=1, chunk_id=chunk_a, excerpt="text"),
            Citation(citation_index=3, chunk_id=chunk_b, excerpt="more"),
        ],
    )
    result = GroundingValidator().validate_sync(answer, passages and _registry(*passages))
    assert not result.ok
    assert "contiguous" in result.error


def test_nonverbatim_excerpt_fails_substring_judge():
    chunk = uuid.uuid4()
    passage = _passage(chunk, "AWS operating income increased year over year.")
    answer = GroundedAnswer(
        answer="AWS grew [1].",
        citations=[Citation(citation_index=1, chunk_id=chunk, excerpt="AWS revenue doubled in 2030")],
    )
    result = GroundingValidator().validate_sync(answer, _registry(passage))
    assert not result.ok


def test_insufficient_evidence_must_not_cite():
    chunk = uuid.uuid4()
    answer = GroundedAnswer(
        answer="No evidence.",
        citations=[Citation(citation_index=1, chunk_id=chunk, excerpt="x")],
        insufficient_evidence=True,
    )
    result = GroundingValidator().validate_sync(answer, _registry())
    assert not result.ok


def test_prune_unreferenced_citations():
    chunk = uuid.uuid4()
    answer = GroundedAnswer(
        answer="Only one marker [1].",
        citations=[
            Citation(citation_index=1, chunk_id=chunk, excerpt="a"),
            Citation(citation_index=2, chunk_id=uuid.uuid4(), excerpt="b"),
        ],
    )
    pruned = prune_unreferenced_citations(answer)
    assert [c.citation_index for c in pruned.citations] == [1]


def test_grouped_markers_are_split_into_single_markers() -> None:
    from app.grounding.validator import normalize_citation_markers

    assert normalize_citation_markers("Revenue grew [1, 2] and margins rose [3-5].") == (
        "Revenue grew [1][2] and margins rose [3][4][5]."
    )
    assert normalize_citation_markers("Plain [1] stays.") == "Plain [1] stays."


def test_prune_renumbers_remaining_citations_without_gaps():
    first, third = uuid.uuid4(), uuid.uuid4()
    answer = GroundedAnswer(
        answer="Revenue grew [1] and margins rose [3].",
        citations=[
            Citation(citation_index=1, chunk_id=first, excerpt="a"),
            Citation(citation_index=2, chunk_id=uuid.uuid4(), excerpt="b"),
            Citation(citation_index=3, chunk_id=third, excerpt="c"),
        ],
    )
    pruned = prune_unreferenced_citations(answer)
    assert pruned.answer == "Revenue grew [1] and margins rose [2]."
    assert [(c.citation_index, c.chunk_id) for c in pruned.citations] == [(1, first), (2, third)]


class _ApproveAllJudge:
    def judge(self, cases):
        from app.grounding.validator import CitationGroundingDecision

        return [
            CitationGroundingDecision(citation_index=c.citation_index, supported=True, reason="ok")
            for c in cases
        ]


def test_paraphrased_excerpt_fails_even_if_llm_judge_approves():
    chunk = uuid.uuid4()
    passage = _passage(chunk, "iPhone revenue grew 7 percent in fiscal 2025.")
    answer = GroundedAnswer(
        answer="iPhone sales rose [1].",
        citations=[Citation(citation_index=1, chunk_id=chunk, excerpt="iPhone sales rose 7%")],
    )
    result = GroundingValidator(judge=_ApproveAllJudge()).validate_sync(answer, _registry(passage))
    assert not result.ok and "verbatim" in result.error


def test_curly_quotes_count_as_verbatim():
    chunk = uuid.uuid4()
    passage = _passage(chunk, "The Company’s services revenue grew.")
    answer = GroundedAnswer(
        answer="Services grew [1].",
        citations=[Citation(citation_index=1, chunk_id=chunk, excerpt="The Company's services revenue grew")],
    )
    assert GroundingValidator(judge=_ApproveAllJudge()).validate_sync(answer, _registry(passage)).ok


def test_elided_excerpt_passes_only_when_pieces_are_verbatim_and_ordered():
    from app.grounding.validator import is_verbatim

    source = "Google Search & other revenues increased $23.1 billion from 2023 to 2024. The growth was driven by search queries."
    assert is_verbatim("Google Search & other revenues increased... driven by search queries.", source)
    assert is_verbatim("Google Search & other revenues increased $23.1 billion...", source)
    # wrong order, altered piece, and tiny fragments are rejected
    assert not is_verbatim("driven by search queries... Google Search & other revenues", source)
    assert not is_verbatim("Google Search & other revenues decreased... driven by search queries.", source)
    assert not is_verbatim("Google... 2023... queries", source)


def test_near_verbatim_excerpt_is_snapped_to_exact_source_text():
    from app.grounding.validator import snap_excerpts_to_source

    chunk = uuid.uuid4()
    source = ("Our Board authorized a program to repurchase up to $110 billion of the Company's common stock, "
              "of which $94.9 billion had been utilized as of September 28, 2024.")
    near = "Our Board authorized a program to repurchase up to $110 billion of the Company's common stock of which $94.9 billion had been used"
    answer = GroundedAnswer(answer="Apple repurchased stock [1].",
                            citations=[Citation(citation_index=1, chunk_id=chunk, excerpt=near)])
    snapped = snap_excerpts_to_source(answer, _registry(_passage(chunk, source)))
    excerpt = snapped.citations[0].excerpt
    assert excerpt != near and excerpt in source
    assert excerpt.startswith("Our Board authorized")


def test_unrelated_excerpt_is_not_snapped():
    from app.grounding.validator import snap_excerpts_to_source

    chunk = uuid.uuid4()
    source = "iPhone revenue grew 7 percent in fiscal 2025 driven by higher sales of Pro models."
    invented = "Services revenue declined sharply because of regulatory fines in Europe."
    answer = GroundedAnswer(answer="Claim [1].",
                            citations=[Citation(citation_index=1, chunk_id=chunk, excerpt=invented)])
    assert snap_excerpts_to_source(answer, _registry(_passage(chunk, source))).citations[0].excerpt == invented


def test_each_piece_of_an_elided_excerpt_is_snapped():
    from app.grounding.validator import snap_excerpts_to_source

    chunk = uuid.uuid4()
    source = ("Revenue from Data Center computing grew 162% driven primarily by demand for our Hopper computing "
              "platform. Networking revenue grew 51% driven by Ethernet for AI revenue.")
    near = "Revenue from Data Center computing grew 162%, driven primarily by demand for our Hopper platform... Networking revenue grew 51% driven by Ethernet for AI"
    answer = GroundedAnswer(answer="Growth [1].", citations=[Citation(citation_index=1, chunk_id=chunk, excerpt=near)])
    result = GroundingValidator(judge=_ApproveAllJudge()).validate_sync(
        snap_excerpts_to_source(answer, _registry(_passage(chunk, source))), _registry(_passage(chunk, source))
    )
    assert result.ok, result.error


def test_gap_in_model_numbering_is_closed_even_when_all_citations_are_used():
    a, b, c = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    answer = GroundedAnswer(
        answer="One [1], two [2], four [4].",
        citations=[Citation(citation_index=1, chunk_id=a, excerpt="x"),
                   Citation(citation_index=2, chunk_id=b, excerpt="y"),
                   Citation(citation_index=4, chunk_id=c, excerpt="z")],
    )
    fixed = prune_unreferenced_citations(answer)
    assert fixed.answer == "One [1], two [2], four [3]."
    assert [(x.citation_index, x.chunk_id) for x in fixed.citations] == [(1, a), (2, b), (3, c)]


def test_duplicate_citation_numbers_keep_the_first():
    a, b = uuid.uuid4(), uuid.uuid4()
    answer = GroundedAnswer(
        answer="Claim [1].",
        citations=[Citation(citation_index=1, chunk_id=a, excerpt="x"),
                   Citation(citation_index=1, chunk_id=b, excerpt="y")],
    )
    fixed = prune_unreferenced_citations(answer)
    assert [(c.citation_index, c.chunk_id) for c in fixed.citations] == [(1, a)]


_TABLE = "Segments | | | \nRevenue |  | $ | 120,810 |  |  | $ | 106,820 | \nCost |  |  | 22,422 | "


def _snapped_table_result(excerpt: str):
    from app.grounding.validator import snap_excerpts_to_source

    chunk = uuid.uuid4()
    registry = _registry(_passage(chunk, _TABLE))
    answer = GroundedAnswer(
        answer="Revenue rose to $120,810 million [1].",
        citations=[Citation(citation_index=1, chunk_id=chunk, excerpt=excerpt)],
    )
    return snap_excerpts_to_source(answer, registry), registry


def test_table_excerpt_with_different_cell_layout_is_snapped():
    for excerpt in ("Revenue | $120,810 | $106,820", "Segments\\nRevenue | $120,810", "Segments\nRevenue\n$\n120,810"):
        answer, registry = _snapped_table_result(excerpt)
        assert "Revenue | | $ | 120,810" in answer.citations[0].excerpt


def test_table_excerpt_with_wrong_figure_is_not_snapped_by_layout_match():
    from app.grounding.validator import _same_tokens_span

    assert _same_tokens_span("Revenue | $120,811", _TABLE) is None
    assert _same_tokens_span("Revenue | $106,820", _TABLE) is None  # skipped a column


def test_chunk_id_marker_becomes_citation_number():
    first, second = uuid.uuid4(), uuid.uuid4()
    answer = GroundedAnswer(
        answer=f"Revenue grew [{first}]. Costs fell [{second}, {first}].",
        citations=[
            Citation(citation_index=1, chunk_id=first, excerpt="a"),
            Citation(citation_index=2, chunk_id=second, excerpt="b"),
        ],
    )
    assert prune_unreferenced_citations(answer).answer == "Revenue grew [1]. Costs fell [2][1]."


def test_uncited_chunk_id_marker_fails_unless_beside_a_number():
    cited, uncited = uuid.uuid4(), uuid.uuid4()
    citations = [Citation(citation_index=1, chunk_id=cited, excerpt="Revenue grew")]
    registry = _registry(_passage(cited, "Revenue grew."))

    alone = GroundedAnswer(
        answer=f"Revenue grew [1]. Costs fell [{uncited}].", citations=citations
    )
    assert not GroundingValidator().validate_sync(prune_unreferenced_citations(alone), registry).ok

    for markers in (f"[{uncited}][1]", f"[1][{uncited}]"):
        beside = GroundedAnswer(answer=f"Revenue grew {markers}.", citations=citations)
        assert prune_unreferenced_citations(beside).answer == "Revenue grew [1]."


def test_quote_with_wrong_chunk_id_is_relocated_only_within_the_filing():
    from app.grounding.validator import snap_excerpts_to_source

    quote = "Components come from a single source."
    cited = _passage(uuid.uuid4(), "Manufacturing is outsourced to partners abroad.")
    other_filing = _passage(uuid.uuid4(), quote)
    answer = GroundedAnswer(
        answer="Apple relies on single sources [1].",
        citations=[Citation(citation_index=1, chunk_id=cited.chunk_id, excerpt=quote)],
    )
    kept = snap_excerpts_to_source(answer, _registry(cited, other_filing))
    assert kept.citations[0].chunk_id == cited.chunk_id

    same_filing = other_filing.model_copy(
        update={"chunk_id": uuid.uuid4(), "document_id": cited.document_id}
    )
    moved = snap_excerpts_to_source(answer, _registry(cited, other_filing, same_filing))
    assert moved.citations[0].chunk_id == same_filing.chunk_id
