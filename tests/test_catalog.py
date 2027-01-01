import pytest

from glowrag.catalog import classify_product, find_skin_types, parse_filters


@pytest.mark.parametrize(
    ("title", "category"),
    [
        ("Matte Liquid Foundation, Beige", "foundation"),
        ("Waterproof Mascara, Black", "mascara"),
        ("Micro Eyebrow Pencil", "brow"),
        ("Matte Lip Gloss Set", "lip"),
        ("Makeup Setting Spray", "setting spray"),
        ("Blush and Bronzer Palette", "bronzer"),
        ("Foundation Brush, Flat Top", None),
        ("Eye Makeup Remover for Waterproof Mascara", None),
        ("Magnetic Eyeliner and Lashes", None),
        ("Dark Bronzer Tanning Lotion", None),
        ("Lipstick Protector Face Mask Bracket", None),
        ("Lavender Hand Soap", None),
    ],
)
def test_classify_product(title: str, category: str | None) -> None:
    assert classify_product(title) == category


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("I have oily skin", ["oily"]),
        ("great for dry, sensitive skin", ["dry", "sensitive"]),
        ("My skin is very dry", ["dry"]),
        ("combo skin here", ["combination"]),
        ("acne prone skin", ["acne-prone"]),
        ("it left an oily residue on my skin", []),
        ("the formula is dry", []),
    ],
)
def test_find_skin_types(text: str, expected: list[str]) -> None:
    assert find_skin_types(text) == expected


@pytest.mark.parametrize(
    ("question", "category", "max_price"),
    [
        ("matte foundation under $20", "foundation", 20),
        ("lipstick for less than 9.50 dollars", "lip", 9.5),
        ("a primer to wear under foundation", "primer", None),
        ("mascara that lasts 12 hours", "mascara", None),
        ("something nice for a wedding", None, None),
        ("foundation under $0", "foundation", None),
    ],
)
def test_parse_filters(question: str, category: str | None, max_price: float | None) -> None:
    filters = parse_filters(question)
    assert (filters.category, filters.max_price) == (category, max_price)
