"""Makeup recommendations grounded in real reviews."""

import argparse
import logging
import sys
from pathlib import Path

import uvicorn

from glowrag import evaluation
from glowrag.config import get_settings
from glowrag.db import open_pool
from glowrag.embeddings import Embedder
from glowrag.generate import GenerationError, make_generator
from glowrag.ingest import download_corpus, ingest, sample_corpus
from glowrag.service import GlowRAG


def main() -> None:
    parser = argparse.ArgumentParser(prog="glowrag", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)

    load = commands.add_parser("ingest", help="build the review index")
    load.add_argument("--sample", action="store_true", help="use the small fictional corpus")

    ask = commands.add_parser("ask", help="answer one question")
    ask.add_argument("question")

    serve = commands.add_parser("serve", help="run the API and web UI")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8000)

    evals = commands.add_parser("eval", help="run an evaluation")
    evals.add_argument("suite", choices=["pool", "retrieval", "answers"])
    evals.add_argument("--dir", type=Path, default=Path("evals"))

    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)

    if args.command == "serve":
        uvicorn.run("glowrag.api:app", host=args.host, port=args.port)
        return

    settings = get_settings()
    embedder = Embedder(settings.cache_dir)
    with open_pool(settings.database_url) as pool:
        if args.command == "ingest":
            corpus = sample_corpus() if args.sample else download_corpus(settings.cache_dir)
            with pool.connection() as conn:
                products, reviews = ingest(conn, embedder, corpus)
            print(f"Loaded {reviews:,} reviews of {products:,} products.")
            return

        rag = GlowRAG(pool, embedder, make_generator(settings), settings.min_similarity)
        if args.command == "ask":
            try:
                print(_render(rag, args.question))
            except GenerationError as error:
                sys.exit(f"The language model is unavailable ({error}).")
        elif args.suite == "pool":
            evaluation.write_pool(pool, embedder, args.dir)
        elif args.suite == "retrieval":
            print(evaluation.run_retrieval(pool, embedder, args.dir))
        else:
            print(evaluation.run_answers(rag, args.dir))


def _render(rag: GlowRAG, question: str) -> str:
    answer = rag.ask(question)
    lines = [answer.message]
    for pick in answer.picks:
        price = f"${pick.price_usd:.2f}" if pick.price_usd else "price unknown"
        lines += ["", f"{pick.product} ({price})"]
        for quote in pick.quotes:
            review = answer.evidence[quote.review - 1]
            lines.append(f'  "{quote.text}" ({review.rating}/5, {review.reviewed_on})')
    return "\n".join(lines)
