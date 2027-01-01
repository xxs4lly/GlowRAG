import pytest
from fastapi.testclient import TestClient

from glowrag.api import app, get_rag
from glowrag.generate import GenerationError


def _ask(client: TestClient, question: str, **filters: object) -> dict:
    response = client.post("/api/ask", json={"question": question, "filters": filters})
    assert response.status_code == 200, response.text
    return response.json()


def test_answer_cites_the_product_it_recommends(client: TestClient) -> None:
    answer = _ask(client, "Matte foundation for oily skin under $20")
    assert answer["status"] == "answered"
    assert answer["filters"] == {"category": "foundation", "max_price": 20, "skin_type": None}
    for pick in answer["picks"]:
        for quote in pick["quotes"]:
            review = answer["evidence"][quote["review"] - 1]
            assert review["product_id"] == pick["product_id"]
            assert quote["text"] in review["text"]


def test_impossible_budget_has_no_evidence(client: TestClient) -> None:
    answer = _ask(client, "foundation under $1")
    assert (answer["status"], answer["picks"], answer["evidence"]) == ("no_evidence", [], [])


def test_off_topic_question_is_declined(client: TestClient) -> None:
    assert _ask(client, "How do I renew my passport?")["status"] == "no_evidence"


def test_explicit_filter_beats_the_question(client: TestClient) -> None:
    answer = _ask(client, "foundation under $50", max_price=15)
    assert answer["filters"]["max_price"] == 15


@pytest.mark.parametrize(
    "body",
    [
        {"question": ""},
        {"question": "x" * 301},
        {"question": "foundation under R$100"},
        {"question": "foundation", "filters": {"category": "perfume"}},
        {"question": "foundation", "filters": {"max_price": -1}},
    ],
)
def test_invalid_requests_are_rejected(client: TestClient, body: dict) -> None:
    assert client.post("/api/ask", json=body).status_code == 422


def test_llm_outage_is_a_502(client: TestClient) -> None:
    class Broken:
        def ask(self, *_args: object) -> None:
            raise GenerationError("down")

    app.dependency_overrides[get_rag] = Broken
    try:
        response = client.post("/api/ask", json={"question": "matte foundation"})
    finally:
        app.dependency_overrides.clear()
    assert response.status_code == 502


def test_ui_is_served_with_a_content_security_policy(client: TestClient) -> None:
    response = client.get("/")
    assert "GlowRAG" in response.text
    assert "default-src 'self'" in response.headers["content-security-policy"]
