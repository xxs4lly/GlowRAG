"""The question-answering pipeline: constraints, retrieval, abstention, generation."""

from time import perf_counter

from psycopg_pool import ConnectionPool

from glowrag.catalog import parse_filters
from glowrag.embeddings import Embedder
from glowrag.generate import Generator
from glowrag.models import Answer, Evidence, Filters, Pick
from glowrag.search import search


class GlowRAG:
    def __init__(
        self,
        pool: ConnectionPool,
        embedder: Embedder,
        generator: Generator,
        min_similarity: float,
    ) -> None:
        self._pool = pool
        self._embedder = embedder
        self._generator = generator
        self._min_similarity = min_similarity

    def ask(self, question: str, overrides: Filters | None = None) -> Answer:
        """Answer a question. Explicit overrides win over constraints read from the text."""
        explicit = overrides.model_dump(exclude_none=True) if overrides else {}
        filters = parse_filters(question).model_copy(update=explicit)

        started = perf_counter()
        with self._pool.connection() as conn:
            evidence = search(conn, self._embedder, question, filters)
        retrieved = perf_counter()

        picks: list[Pick] = []
        if not evidence:
            message = "No reviewed product matches these constraints."
        elif max(e.similarity for e in evidence) < self._min_similarity:
            message = "The reviews do not cover this question."
        else:
            picks = self._generator.generate(question, evidence)
            message = (
                f"{len(picks)} {'pick' if len(picks) == 1 else 'picks'} backed by reviews."
                if picks
                else "The closest reviews do not support a recommendation."
            )
        return Answer(
            status="answered" if picks else "no_evidence",
            message=message,
            filters=filters,
            picks=picks,
            evidence=evidence,
            generator=self._generator.name,
            retrieval_ms=_ms(started, retrieved),
            generation_ms=_ms(retrieved, perf_counter()),
        )

    def retrieve(self, question: str) -> list[Evidence]:
        with self._pool.connection() as conn:
            return search(conn, self._embedder, question, parse_filters(question))


def _ms(start: float, end: float) -> int:
    return round((end - start) * 1000)
