"""Download, clean, embed and load the review corpus."""

import hashlib
import html
import json
import logging
import re
from collections.abc import Iterable, Iterator
from datetime import UTC, datetime
from importlib.resources import files
from pathlib import Path
from typing import Any

import httpx
from psycopg import Connection

from glowrag.catalog import classify_product, find_skin_types
from glowrag.db import reset_schema
from glowrag.embeddings import Embedder
from glowrag.models import Product, Review

log = logging.getLogger(__name__)

_BASE_URL = "https://huggingface.co/datasets/McAuley-Lab/Amazon-Reviews-2023/resolve/main/raw"
_SOURCES = {
    "meta_All_Beauty.jsonl": (
        f"{_BASE_URL}/meta_categories/meta_All_Beauty.jsonl",
        "1cfbdf6d2ccf9c3ac52a4508b15f31f8f340508a245b65c3e3b5f461e06e97ef",
    ),
    "All_Beauty.jsonl": (
        f"{_BASE_URL}/review_categories/All_Beauty.jsonl",
        "36ca7c48440a8247b2dca0174d095238422b506a8a80c114dca722b7715f1c94",
    ),
}

MIN_REVIEW_CHARS = 40
MIN_REVIEWS_PER_PRODUCT = 3
# The embedding model reads at most 512 tokens; this keeps the cost of long reviews bounded.
MAX_EMBED_CHARS = 1_200

_TAG = re.compile(r"<[^>]+>|\[\[VIDEOID:\w+\]\]")
_SPACE = re.compile(r"\s+")


def download_corpus(cache_dir: Path) -> tuple[Path, Path]:
    """Fetch the source files once and check them against pinned hashes."""
    raw = cache_dir / "raw"
    raw.mkdir(parents=True, exist_ok=True)
    for name, (url, digest) in _SOURCES.items():
        target = raw / name
        if target.exists() and _sha256(target) == digest:
            continue
        log.info("downloading %s", name)
        partial = target.with_suffix(".part")
        with (
            httpx.stream("GET", url, follow_redirects=True, timeout=60) as response,
            partial.open("wb") as out,
        ):
            response.raise_for_status()
            for chunk in response.iter_bytes(1 << 20):
                out.write(chunk)
        if _sha256(partial) != digest:
            partial.unlink()
            raise RuntimeError(f"{name}: checksum mismatch, the source file has changed")
        partial.replace(target)
    return raw / "meta_All_Beauty.jsonl", raw / "All_Beauty.jsonl"


def sample_corpus() -> tuple[Path, Path]:
    """Return the small fictional corpus shipped with the package."""
    root = Path(str(files("glowrag").joinpath("sample")))
    return root / "products.jsonl", root / "reviews.jsonl"


def _sha256(path: Path) -> str:
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def _rows(path: Path) -> Iterator[dict[str, Any]]:
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            yield json.loads(line)


def clean_text(text: str) -> str:
    return _SPACE.sub(" ", _TAG.sub(" ", html.unescape(text))).strip()


def parse_products(rows: Iterable[dict[str, Any]]) -> dict[str, Product]:
    products: dict[str, Product] = {}
    for row in rows:
        title = clean_text(row["title"] or "")
        category = classify_product(title)
        if category:
            price = row["price"]
            products[row["parent_asin"]] = Product(
                id=row["parent_asin"],
                title=title,
                brand=row["store"],
                category=category,
                price_usd=price if isinstance(price, int | float) and price > 0 else None,
            )
    return products


def parse_reviews(rows: Iterable[dict[str, Any]], products: dict[str, Product]) -> list[Review]:
    """Keep useful reviews of known products. Reviewer ids are hashed away, never stored."""
    by_product: dict[str, dict[str, Review]] = {}
    for row in rows:
        product_id = row["parent_asin"]
        if product_id not in products:
            continue
        text = clean_text(row["text"])
        if len(text) < MIN_REVIEW_CHARS:
            continue
        key = f"{product_id}|{row['user_id']}|{row['timestamp']}|{text}"
        # Keyed by lowercase text, so copies of one review count once per product.
        by_product.setdefault(product_id, {}).setdefault(
            text.lower(),
            Review(
                id=hashlib.sha256(key.encode()).hexdigest()[:16],
                product_id=product_id,
                rating=int(row["rating"]),
                title=clean_text(row["title"]),
                text=text,
                skin_types=find_skin_types(text),
                reviewed_on=datetime.fromtimestamp(row["timestamp"] / 1000, UTC).date().isoformat(),
            ),
        )
    return [
        review
        for reviews in by_product.values()
        if len(reviews) >= MIN_REVIEWS_PER_PRODUCT
        for review in reviews.values()
    ]


def load(
    conn: Connection, embedder: Embedder, products: dict[str, Product], reviews: list[Review]
) -> None:
    """Replace the corpus in one transaction, so readers never see a half-loaded one."""

    def document(review: Review) -> str:
        return f"{products[review.product_id].title}. {review.title}. {review.text}"

    # Batches are padded to their longest text, so similar lengths together embed much faster.
    reviews = sorted(reviews, key=lambda r: len(document(r)))
    documents = [document(r) for r in reviews]
    ratings: dict[str, list[int]] = {}
    for review in reviews:
        ratings.setdefault(review.product_id, []).append(review.rating)

    with conn.transaction():
        reset_schema(conn)
        with conn.cursor().copy(
            "COPY products (id, title, brand, category, price_usd, rating, review_count) FROM STDIN"
        ) as copy:
            for product_id, values in ratings.items():
                p = products[product_id]
                mean = sum(values) / len(values)
                copy.write_row((p.id, p.title, p.brand, p.category, p.price_usd, mean, len(values)))

        conn.execute(
            "CREATE TEMP TABLE staging (LIKE reviews, document text) ON COMMIT DROP;"
            "ALTER TABLE staging ALTER COLUMN search DROP NOT NULL"
        )
        with conn.cursor().copy(
            "COPY staging (id, product_id, rating, title, text, skin_types, reviewed_on,"
            " document, embedding) FROM STDIN WITH (FORMAT BINARY)"
        ) as copy:
            copy.set_types(
                ["text", "text", "int2", "text", "text", "text[]", "date", "text", "vector"]
            )
            vectors = embedder.documents(d[:MAX_EMBED_CHARS] for d in documents)
            for done, (r, text, vector) in enumerate(
                zip(reviews, documents, vectors, strict=True), start=1
            ):
                day = datetime.fromisoformat(r.reviewed_on).date()
                copy.write_row(
                    (
                        r.id,
                        r.product_id,
                        r.rating,
                        r.title,
                        r.text,
                        r.skin_types,
                        day,
                        text,
                        vector,
                    )
                )
                if done % 5_000 == 0:
                    log.info("embedded %d of %d reviews", done, len(reviews))
        conn.execute(
            "INSERT INTO reviews SELECT id, product_id, rating, title, text, skin_types,"
            " reviewed_on, to_tsvector('english', document), embedding FROM staging"
        )
    conn.autocommit = True
    conn.execute("VACUUM ANALYZE reviews")
    conn.execute("ANALYZE products")
    conn.autocommit = False


def ingest(conn: Connection, embedder: Embedder, corpus: tuple[Path, Path]) -> tuple[int, int]:
    """Load a corpus and return how many products and reviews it holds."""
    meta_path, reviews_path = corpus
    products = parse_products(_rows(meta_path))
    reviews = parse_reviews(_rows(reviews_path), products)
    load(conn, embedder, products, reviews)
    return len({r.product_id for r in reviews}), len(reviews)
