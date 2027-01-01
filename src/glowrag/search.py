"""Hybrid retrieval: dense and lexical rankings merged with reciprocal rank fusion."""

from typing import Any, Literal, LiteralString

from psycopg import Connection
from psycopg.rows import class_row, scalar_row

from glowrag.embeddings import Embedder
from glowrag.models import Evidence, Filters

Mode = Literal["lexical", "dense", "hybrid"]

CANDIDATES = 60
RRF_K = 60
# One popular product must not crowd everything else out of the evidence.
MAX_PER_PRODUCT = 2

_WHERE = """
    (%(category)s::text IS NULL OR p.category = %(category)s)
    AND (%(max_price)s::float8 IS NULL OR p.price_usd <= %(max_price)s)
    AND (%(skin_type)s::text IS NULL OR %(skin_type)s = ANY (r.skin_types))
"""

_DENSE = f"""
    SELECT r.id FROM reviews r JOIN products p ON p.id = r.product_id
    WHERE {_WHERE}
    ORDER BY r.embedding <=> %(vector)s, r.id LIMIT %(candidates)s
"""  # noqa: S608 - only constants are interpolated

# Questions are wordy, so any term may match and ts_rank_cd sorts out how well.
_LEXICAL = f"""
    WITH q AS (
        SELECT string_agg(quote_literal(term), ' | ')::tsquery AS query
        FROM unnest(tsvector_to_array(to_tsvector('english', %(question)s))) AS term
    )
    SELECT r.id FROM q, reviews r JOIN products p ON p.id = r.product_id
    WHERE r.search @@ q.query AND {_WHERE}
    ORDER BY ts_rank_cd(r.search, q.query, 1) DESC, r.id LIMIT %(candidates)s
"""  # noqa: S608 - only constants are interpolated

_HYDRATE = """
    SELECT r.id AS review_id, r.product_id, p.title AS product, p.brand, p.category, p.price_usd,
           p.rating AS product_rating, p.review_count AS product_reviews, r.rating, r.title,
           r.text, r.skin_types, r.reviewed_on::text AS reviewed_on,
           1 - (r.embedding <=> %(vector)s) AS similarity
    FROM reviews r JOIN products p ON p.id = r.product_id
    WHERE r.id = ANY (%(ids)s)
    ORDER BY array_position(%(ids)s, r.id)
"""


_RANKERS: dict[Mode, tuple[LiteralString, ...]] = {
    "lexical": (_LEXICAL,),
    "dense": (_DENSE,),
    "hybrid": (_DENSE, _LEXICAL),
}


def fuse(rankings: list[list[str]]) -> list[str]:
    """Merge rankings by reciprocal rank. Ties break on id, so results are deterministic."""
    scores: dict[str, float] = {}
    for ranking in rankings:
        for rank, item in enumerate(ranking, start=1):
            scores[item] = scores.get(item, 0) + 1 / (RRF_K + rank)
    return sorted(scores, key=lambda item: (-scores[item], item))


def search(
    conn: Connection,
    embedder: Embedder,
    question: str,
    filters: Filters,
    *,
    mode: Mode = "hybrid",
    limit: int = 8,
) -> list[Evidence]:
    """Return the best reviews for a question, at most MAX_PER_PRODUCT per product."""
    params: dict[str, Any] = {
        **filters.model_dump(),
        "candidates": CANDIDATES,
        "question": question,
        "vector": embedder.query(question),
    }
    with conn.cursor(row_factory=scalar_row) as cur:
        ids = fuse([cur.execute(query, params).fetchall() for query in _RANKERS[mode]])
    with conn.cursor(row_factory=class_row(Evidence)) as cur:
        rows = cur.execute(_HYDRATE, {"ids": ids, "vector": params["vector"]}).fetchall()

    kept: list[Evidence] = []
    per_product: dict[str, int] = {}
    for row in rows:
        seen = per_product.get(row.product_id, 0)
        if seen < MAX_PER_PRODUCT:
            per_product[row.product_id] = seen + 1
            kept.append(row)
            if len(kept) == limit:
                break
    return kept
