import pytest

from glowrag.evaluation import ndcg_at, precision_at, recall_at, reciprocal_rank

GRADES = {"a": 2, "b": 1, "c": 0, "d": 2}


def test_metrics_match_hand_computed_values() -> None:
    ranked = ["c", "a", "b"]
    assert precision_at(ranked, GRADES, 5) == 1 / 5
    assert recall_at(ranked, GRADES, 2) == 1 / 2
    assert reciprocal_rank(ranked, GRADES) == 1 / 2
    # DCG = 3/log2(3) + 1/log2(4); ideal = 3/log2(2) + 3/log2(3) + 1/log2(4)
    assert ndcg_at(ranked, GRADES, 10) == pytest.approx(2.39279 / 5.39279, abs=1e-5)


def test_perfect_and_empty_rankings() -> None:
    assert ndcg_at(["a", "d", "b"], GRADES, 10) == 1
    assert ndcg_at([], GRADES, 10) == 0
    assert reciprocal_rank(["c", "b"], GRADES) == 0


def test_an_unjudged_review_is_an_error() -> None:
    with pytest.raises(KeyError):
        precision_at(["never judged"], GRADES, 5)
