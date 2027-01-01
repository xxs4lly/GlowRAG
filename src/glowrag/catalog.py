"""Rules that turn free text into structured facts: category, skin type and budget.

The source dataset ships no usable category for these items, so the title is all we have.
"""

import re

from glowrag.models import Category, Filters, SkinType

# Makeup words also show up in tools, storage and removers, which are not makeup.
_NOT_MAKEUP = re.compile(
    r"\b(brush(es)?|sponges?|blenders?|puffs?|organi[sz]ers?|holders?|storage|stand|mirrors?|"
    r"removers?|remov(al|ing)|cleans(er|ers|ing)|wipes?|stencils?|sharpeners?|applicators?|wands?|"
    r"tweezers|false lash(es)?|(eye)?lash(es)? (kit|set|extensions?)|magnetic|empty|refillable|"
    r"bags?|pouch|tattoo|microblading|razors?|trimmers?|curlers?|serum|nail|hair|stickers?|"
    r"stamp|containers?|tubes|molds?|spatulas?|brackets?|frames?|tann(ing|er|ers)|lotion|rollers?|"
    r"(eye)?lashes|masks?|gloss base|base for|diy|pads?|case|lamps?|t-?shirts?|perfume|shampoo)\b",
    re.IGNORECASE,
)

# Order matters: the first match wins, so specific products come before generic ones.
_CATEGORY_WORDS: tuple[tuple[Category, str], ...] = (
    ("setting spray", r"(setting|fixing|finishing) (spray|mist)"),
    ("primer", r"primers?"),
    ("concealer", r"concealers?|color correctors?"),
    ("mascara", r"mascaras?"),
    ("eyeliner", r"(eye ?)?liquid liners?|eye ?liners?|kohl|kajal"),
    ("eyeshadow", r"(eye ?)shadows?"),
    ("brow", r"(eye ?)?brows? (pencils?|gels?|pomades?|pens?|powders?|definers?)|brows?"),
    ("lip", r"lip ?sticks?|lip ?(gloss(es)?|stains?|tints?|liners?|crayons?|colou?rs?)"),
    ("bronzer", r"bronzers?|contour"),
    ("highlighter", r"highlighters?|illuminators?"),
    ("blush", r"blush(er|es)?"),
    ("foundation", r"foundations?|(bb|cc) creams?|tinted moisturi[sz]ers?"),
    ("powder", r"(setting|face|pressed|loose|finishing|translucent) powders?"),
)
_CATEGORIES: list[tuple[Category, re.Pattern[str]]] = [
    (category, re.compile(rf"\b({words})\b", re.IGNORECASE)) for category, words in _CATEGORY_WORDS
]

_SKIN = r"(oily|dry|combination|combo|sensitive|mature|acne[- ]prone)"
_SKIN_TYPE = re.compile(
    rf"\b{_SKIN}(?:[ ,/]+(?:and |to )?{_SKIN})?[ ,]+(?:facial |aging )?skin\b"
    rf"|\bskin is (?:very |really |so |super |extremely |pretty )?{_SKIN}\b",
    re.IGNORECASE,
)

_MONEY = r"(?:us)?\$ ?(\d+(?:\.\d{1,2})?)|(\d+(?:\.\d{1,2})?) ?(?:dollars|bucks|usd)\b"
_BUDGET = re.compile(
    rf"\b(?:under|below|less than|up to|at most|max(?:imum)?(?: of)?|within|cheaper than|"
    rf"no more than|budget(?: is| of)?)\s+(?:{_MONEY})",
    re.IGNORECASE,
)


def classify_product(title: str) -> Category | None:
    """Return the makeup category of a product title, or None if it is not makeup."""
    return None if _NOT_MAKEUP.search(title) else _first_category(title)


def _first_category(text: str) -> Category | None:
    return next((name for name, pattern in _CATEGORIES if pattern.search(text)), None)


def find_skin_types(text: str) -> list[SkinType]:
    """Return the skin types a text mentions, in a stable order."""
    found: set[SkinType] = set()
    for match in _SKIN_TYPE.finditer(text):
        for group in match.groups():
            if group:
                found.add(_normalize_skin(group))
    return sorted(found)


def _normalize_skin(word: str) -> SkinType:
    match word.lower():
        case "oily":
            return "oily"
        case "dry":
            return "dry"
        case "combination" | "combo":
            return "combination"
        case "sensitive":
            return "sensitive"
        case "mature":
            return "mature"
        case _:
            return "acne-prone"


def parse_filters(question: str) -> Filters:
    """Read hard constraints out of a question.

    Skin type stays out on purpose: few reviewers state theirs, so as a hard filter it would
    hide most of the evidence. It still shapes the ranking because it is part of the query text.
    """
    budget = _BUDGET.search(question)
    amount = float(budget[1] or budget[2]) if budget else 0
    return Filters(
        category=_first_category(question),
        max_price=amount if 0 < amount <= 10_000 else None,
    )
