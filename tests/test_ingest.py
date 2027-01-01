from typing import Any

from glowrag.ingest import clean_text, parse_products, parse_reviews


def _review(user: str, text: str, product: str = "A") -> dict[str, Any]:
    return {
        "parent_asin": product,
        "user_id": user,
        "timestamp": 1_672_574_400_000,
        "rating": 5.0,
        "title": "Title",
        "text": text,
    }


def _products() -> dict[str, Any]:
    return parse_products(
        [
            {"parent_asin": "A", "title": "Black Mascara", "store": None, "price": "from 9.99"},
            {"parent_asin": "B", "title": "Mascara Brush", "store": None, "price": 5.0},
        ]
    )


def test_only_makeup_with_numeric_prices() -> None:
    products = _products()
    assert list(products) == ["A"]
    assert products["A"].price_usd is None


def test_short_and_duplicate_reviews_do_not_count_toward_the_minimum() -> None:
    long = "This mascara made my lashes look longer, number "
    rows = [_review("u1", long + "1"), _review("u2", long + "1"), _review("u3", "too short")]
    assert parse_reviews([*rows, _review("u4", long + "2")], _products()) == []
    kept = parse_reviews([*rows, _review("u4", long + "2"), _review("u5", long + "3")], _products())
    assert len(kept) == 3


def test_reviewer_id_is_not_exposed() -> None:
    text = "This mascara made my lashes look longer, number "
    reviews = parse_reviews([_review(f"SECRET{i}", f"{text}{i}") for i in range(3)], _products())
    assert reviews
    assert "SECRET" not in repr(reviews)


def test_clean_text_strips_markup() -> None:
    assert clean_text("Love it!<br /><br />It&#39;s  great [[VIDEOID:abc123]]") == (
        "Love it! It's great"
    )
