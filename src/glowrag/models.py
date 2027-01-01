from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel, Field

Category = Literal[
    "foundation",
    "concealer",
    "powder",
    "primer",
    "blush",
    "bronzer",
    "highlighter",
    "setting spray",
    "mascara",
    "eyeliner",
    "eyeshadow",
    "brow",
    "lip",
]
SkinType = Literal["oily", "dry", "combination", "sensitive", "mature", "acne-prone"]


@dataclass(frozen=True, slots=True)
class Product:
    id: str
    title: str
    brand: str | None
    category: Category
    price_usd: float | None


@dataclass(frozen=True, slots=True)
class Review:
    id: str
    product_id: str
    rating: int
    title: str
    text: str
    skin_types: list[SkinType]
    reviewed_on: str


class Filters(BaseModel):
    """Hard constraints. Products without a known price never satisfy max_price."""

    category: Category | None = None
    max_price: float | None = Field(default=None, gt=0, le=10_000)
    skin_type: SkinType | None = None


class Evidence(BaseModel):
    """One retrieved review with the product it belongs to."""

    review_id: str
    product_id: str
    product: str
    brand: str | None
    category: Category
    price_usd: float | None
    product_rating: float
    product_reviews: int
    rating: int
    title: str
    text: str
    skin_types: list[SkinType]
    reviewed_on: str
    similarity: float


class Quote(BaseModel):
    """A passage copied from a review. `review` is its 1-based position in the evidence."""

    review: int
    text: str


class Pick(BaseModel):
    """A recommended product, justified only by what its reviewers wrote."""

    product_id: str
    product: str
    brand: str | None
    price_usd: float | None
    quotes: list[Quote]


class Answer(BaseModel):
    status: Literal["answered", "no_evidence"]
    message: str
    filters: Filters
    picks: list[Pick]
    evidence: list[Evidence]
    generator: str
    retrieval_ms: int
    generation_ms: int
