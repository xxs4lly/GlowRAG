import pytest
from psycopg import Connection

from glowrag.embeddings import Embedder
from glowrag.models import Filters
from glowrag.search import MAX_PER_PRODUCT, Mode, fuse, search


def test_fuse_rewards_agreement_and_is_deterministic() -> None:
    assert fuse([["a", "b"], ["c", "b"]]) == ["b", "a", "c"]
    assert fuse([["x"], ["a"]]) == ["a", "x"]


@pytest.mark.parametrize("mode", ["lexical", "dense", "hybrid"])
def test_finds_the_right_review(conn: Connection, embedder: Embedder, mode: Mode) -> None:
    hits = search(conn, embedder, "concealer for dark circles", Filters(), mode=mode)
    assert hits[0].product_id == "S006"


def test_budget_excludes_expensive_and_unpriced_products(
    conn: Connection, embedder: Embedder
) -> None:
    hits = search(conn, embedder, "cream blush", Filters(max_price=10), limit=50)
    assert hits
    assert all(hit.price_usd is not None and hit.price_usd <= 10 for hit in hits)


def test_skin_type_filter(conn: Connection, embedder: Embedder) -> None:
    hits = search(conn, embedder, "foundation", Filters(skin_type="oily"))
    assert hits
    assert all("oily" in hit.skin_types for hit in hits)


def test_one_product_cannot_fill_the_evidence(conn: Connection, embedder: Embedder) -> None:
    hits = search(conn, embedder, "foundation for dry skin", Filters(), limit=50)
    counts = [sum(h.product_id == hit.product_id for h in hits) for hit in hits]
    assert max(counts) == MAX_PER_PRODUCT


@pytest.mark.parametrize("question", ["the of and", "'; DROP TABLE reviews; --", "a & | ! ( :* b"])
def test_odd_questions_are_safe(conn: Connection, embedder: Embedder, question: str) -> None:
    search(conn, embedder, question, Filters(), mode="lexical")
    assert search(conn, embedder, question, Filters())
