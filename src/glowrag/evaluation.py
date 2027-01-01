"""Offline evaluation: retrieval quality per mode, and abstention of the full pipeline.

See docs/evaluation.md for how the questions and relevance judgments were made.
"""

import json
from dataclasses import dataclass
from math import log2
from pathlib import Path
from statistics import mean, median
from time import perf_counter
from typing import Any, Literal

from psycopg_pool import ConnectionPool

from glowrag.catalog import parse_filters
from glowrag.embeddings import Embedder
from glowrag.models import Filters
from glowrag.search import Mode, search
from glowrag.service import GlowRAG

DEPTH = 10
# Grades: 2 says the product meets the need, 1 only hints at it, 0 does not help.
RELEVANT = 2
Qrels = dict[str, dict[str, int]]


@dataclass(frozen=True, slots=True)
class Question:
    id: str
    split: Literal["dev", "test"]
    answerable: bool
    question: str


@dataclass(frozen=True, slots=True)
class System:
    name: str
    mode: Mode
    filtered: bool


SYSTEMS = (
    System("lexical", "lexical", False),
    System("dense", "dense", False),
    System("hybrid", "hybrid", False),
    System("hybrid + filters", "hybrid", True),
)


def load_questions(directory: Path) -> list[Question]:
    with (directory / "questions.jsonl").open(encoding="utf-8") as handle:
        return [Question(**json.loads(line)) for line in handle]


def _retrieve(pool: ConnectionPool, embedder: Embedder, system: System, question: str):
    filters = parse_filters(question) if system.filtered else Filters()
    with pool.connection() as conn:
        return search(conn, embedder, question, filters, mode=system.mode, limit=DEPTH)


def write_pool(pool: ConnectionPool, embedder: Embedder, directory: Path) -> None:
    """Write every review any system ranks in its top results, ready to be judged."""
    with (directory / "pool.jsonl").open("w", encoding="utf-8") as out:
        for q in load_questions(directory):
            if not q.answerable:
                continue
            found = {
                e.review_id: e for s in SYSTEMS for e in _retrieve(pool, embedder, s, q.question)
            }
            # Sorted by id, so a judge cannot tell which system found a review or how it ranked.
            for _, item in sorted(found.items()):
                row = {"qid": q.id, "question": q.question, **item.model_dump()}
                out.write(json.dumps(row, ensure_ascii=False) + "\n")


def precision_at(ranked: list[str], grades: dict[str, int], k: int) -> float:
    return sum(grades[item] >= RELEVANT for item in ranked[:k]) / k


def recall_at(ranked: list[str], grades: dict[str, int], k: int) -> float:
    relevant = sum(grade >= RELEVANT for grade in grades.values())
    return sum(grades[item] >= RELEVANT for item in ranked[:k]) / relevant


def reciprocal_rank(ranked: list[str], grades: dict[str, int]) -> float:
    hits = (1 / rank for rank, item in enumerate(ranked, start=1) if grades[item] >= RELEVANT)
    return next(hits, 0.0)


def ndcg_at(ranked: list[str], grades: dict[str, int], k: int) -> float:
    def dcg(values: list[int]) -> float:
        return sum((2**v - 1) / log2(i + 2) for i, v in enumerate(values[:k]))

    return dcg([grades[item] for item in ranked]) / dcg(sorted(grades.values(), reverse=True))


def run_retrieval(pool: ConnectionPool, embedder: Embedder, directory: Path) -> str:
    """Score every system on the test split. A review nobody judged raises KeyError."""
    qrels: Qrels = json.loads((directory / "qrels.json").read_text(encoding="utf-8"))
    questions = [
        q
        for q in load_questions(directory)
        if q.split == "test" and any(grade >= RELEVANT for grade in qrels.get(q.id, {}).values())
    ]
    rows: list[dict[str, Any]] = []
    for system in SYSTEMS:
        scores: list[tuple[float, ...]] = []
        latencies: list[float] = []
        for q in questions:
            started = perf_counter()
            ranked = [e.review_id for e in _retrieve(pool, embedder, system, q.question)]
            latencies.append((perf_counter() - started) * 1000)
            grades = qrels[q.id]
            scores.append(
                (
                    precision_at(ranked, grades, 5),
                    recall_at(ranked, grades, 5),
                    recall_at(ranked, grades, 10),
                    reciprocal_rank(ranked, grades),
                    ndcg_at(ranked, grades, 10),
                )
            )
        means = [round(mean(column), 3) for column in zip(*scores, strict=True)]
        names = ("precision@5", "recall@5", "recall@10", "mrr", "ndcg@10")
        rows.append(
            {"system": system.name, **dict(zip(names, means, strict=True))}
            | {"median_ms": round(median(latencies))}
        )
    _save(directory, "retrieval.json", {"questions": len(questions), "systems": rows})
    return _table(rows)


def run_answers(rag: GlowRAG, directory: Path) -> str:
    """Run the full pipeline and score when it answers and when it declines."""
    rows: list[dict[str, Any]] = []
    with (directory / "answers.jsonl").open("w", encoding="utf-8") as out:
        for q in load_questions(directory):
            answer = rag.ask(q.question)
            out.write(
                json.dumps(
                    {"qid": q.id, "split": q.split, "question": q.question, **answer.model_dump()},
                    ensure_ascii=False,
                )
                + "\n"
            )
            rows.append(
                {
                    "split": q.split,
                    "answerable": q.answerable,
                    "answered": answer.status == "answered",
                    "top": max((e.similarity for e in answer.evidence), default=0.0),
                    "ms": answer.retrieval_ms + answer.generation_ms,
                    "generator": answer.generator,
                }
            )
    summary: list[dict[str, Any]] = []
    for split in ("dev", "test"):
        part = [r for r in rows if r["split"] == split]
        yes = [r["answered"] for r in part if r["answerable"]]
        no = [not r["answered"] for r in part if not r["answerable"]]
        summary.append(
            {
                "split": split,
                "answered when it should": f"{sum(yes)}/{len(yes)}",
                "declined when it should": f"{sum(no)}/{len(no)}",
                "median_ms": round(median(r["ms"] for r in part)),
            }
        )
    _save(directory, "answers.json", {"generator": rows[0]["generator"], "splits": summary})
    return _table(summary)


def _save(directory: Path, name: str, data: dict[str, Any]) -> None:
    target = directory / "results" / name
    target.parent.mkdir(exist_ok=True)
    target.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def _table(rows: list[dict[str, Any]]) -> str:
    lines = [list(rows[0]), ["---"] * len(rows[0]), *[[str(v) for v in r.values()] for r in rows]]
    return "\n".join(f"| {' | '.join(line)} |" for line in lines)
