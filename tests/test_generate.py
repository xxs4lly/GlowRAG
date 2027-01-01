import json
from typing import Any

import httpx
import pytest

from glowrag.config import Settings
from glowrag.generate import (
    Draft,
    DraftPick,
    ExtractiveGenerator,
    GenerationError,
    LLMGenerator,
    validate,
)
from glowrag.models import Evidence, Quote


def _evidence(product_id: str, rating: int = 5, text: str = "Stays matte all day.") -> Evidence:
    return Evidence(
        review_id=f"r-{product_id}",
        product_id=product_id,
        product=f"Product {product_id}",
        brand=None,
        category="foundation",
        price_usd=None,
        product_rating=4,
        product_reviews=3,
        rating=rating,
        title="Title",
        text=text,
        skin_types=[],
        reviewed_on="2023-01-01",
        similarity=0.8,
    )


EVIDENCE = [_evidence("A"), _evidence("A"), _evidence("B", text="I don\u2019t get shiny, ever.")]


def _draft(*picks: list[tuple[int, str]]) -> Draft:
    return Draft(
        picks=[DraftPick(quotes=[Quote(review=n, text=t) for n, t in quotes]) for quotes in picks]
    )


@pytest.mark.parametrize(
    "quotes",
    [
        [],
        [(1, "Lasts for twelve hours")],
        [(0, "Stays matte all day")],
        [(4, "Stays matte all day")],
        [(3, "Stays matte all day")],
        [(1, "matte")],
        [(1, "Stays matte all day"), (3, "I don't get shiny")],
    ],
    ids=["none", "invented", "zero", "out of range", "wrong review", "too short", "two products"],
)
def test_unsupported_picks_are_dropped(quotes: list[tuple[int, str]]) -> None:
    assert validate(_draft(quotes), EVIDENCE) == []


def test_an_invented_quote_does_not_sink_a_real_one() -> None:
    (pick,) = validate(_draft([(1, "Cured my acne overnight"), (2, "matte all day")]), EVIDENCE)
    assert [q.text for q in pick.quotes] == ["matte all day"]


def test_quotes_match_despite_case_spacing_and_curly_apostrophes() -> None:
    (pick,) = validate(_draft([(3, "i don't  get shiny")]), EVIDENCE)
    assert pick.product_id == "B"


def test_products_do_not_repeat() -> None:
    quote = (1, "Stays matte all day")
    picks = validate(_draft([quote], [quote], [(3, "I don't get shiny")]), EVIDENCE)
    assert [p.product_id for p in picks] == ["A", "B"]


def test_extractive_never_quotes_a_negative_review() -> None:
    evidence = [_evidence("A", rating=2), _evidence("B", text="Nice box. Great matte foundation!")]
    picks = ExtractiveGenerator().generate("matte foundation", evidence)
    assert [(p.product_id, p.quotes) for p in picks] == [
        ("B", [Quote(review=2, text="Great matte foundation!")])
    ]


def _llm(handler: Any) -> LLMGenerator:
    generator = LLMGenerator(Settings(llm_base_url="http://llm.test/v1"))
    generator._client = httpx.Client(
        base_url="http://llm.test/v1/", transport=httpx.MockTransport(handler)
    )
    return generator


@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(500),
        httpx.Response(200, text="not json"),
        httpx.Response(200, json={"choices": []}),
        httpx.Response(200, json={"choices": [{"message": {"content": "free text"}}]}),
    ],
)
def test_llm_failures_raise_one_error_type(response: httpx.Response) -> None:
    with pytest.raises(GenerationError):
        _llm(lambda _request: response).generate("matte foundation", EVIDENCE)


def test_llm_answer_is_validated() -> None:
    draft = {
        "picks": [
            {"quotes": [{"review": 1, "text": "Stays matte all day."}]},
            {"quotes": [{"review": 3, "text": "Never made my skin shiny"}]},
        ],
    }
    body = {"choices": [{"message": {"content": json.dumps(draft)}}]}
    picks = _llm(lambda _request: httpx.Response(200, json=body)).generate("matte", EVIDENCE)
    assert [p.product_id for p in picks] == ["A"]
