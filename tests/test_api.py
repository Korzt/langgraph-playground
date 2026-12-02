"""The API with a scripted model and a stub search (no store, no network)."""

import pytest
from conftest import tool_call
from fastapi.testclient import TestClient
from langchain_core.documents import Document
from langchain_core.messages import AIMessage

from agentlab.api import RagService, create_app
from agentlab.prompts import Prompt
from agentlab.rag.agent import REFUSAL


def search(query):
    return [
        Document("The deficit is $1.9 trillion.", metadata={"page": 4}),
        Document("Debt reaches 120 percent of GDP.", metadata={"page": 9}),
    ]


@pytest.fixture
def client(scripted):
    """`client(*answers)` starts the app on a service whose model returns `answers`."""

    def start(*answers):
        service = RagService(
            model=scripted(*answers),
            model_name="fake:model",
            search=search,
            prompt=Prompt("rag", "7", "rag prompt"),
        )
        return TestClient(create_app(lambda: service))

    return start


def test_health(client):
    with client() as api:
        response = api.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "model": "fake:model"}


def test_ask_returns_answer_with_citations(client):
    answers = (
        tool_call("search_document", {"query": "deficit"}),
        AIMessage("The deficit is $1.9 trillion [p. 4]."),
    )
    with client(*answers) as api:
        response = api.post("/ask", json={"question": "What is the deficit?"})
    assert response.status_code == 200
    assert response.json() == {
        "answer": "The deficit is $1.9 trillion [p. 4].",
        "citations": [4],
        "retrieved_pages": [4, 9],
        "refused": False,
        "steps": 2,
        "model": "fake:model",
        "prompt_version": "7",
    }


def test_ask_refusal(client):
    with client(AIMessage(REFUSAL)) as api:
        body = api.post("/ask", json={"question": "Weather?"}).json()
    assert body["refused"] is True and body["citations"] == [] and body["retrieved_pages"] == []


@pytest.mark.parametrize("payload", [{}, {"question": ""}, {"question": "x" * 2001}])
def test_ask_validates_question(client, payload):
    with client() as api:
        assert api.post("/ask", json=payload).status_code == 422


def test_model_failure_is_502(client):
    with client() as api:  # no scripted answers: the model raises
        response = api.post("/ask", json={"question": "Deficit?"})
    assert response.status_code == 502
    assert "model failed to answer" in response.json()["detail"]


def test_service_from_env(monkeypatch, tmp_path, fake_embeddings):
    from conftest import write_pdf

    import agentlab.models
    from agentlab import api

    pdf = write_pdf(tmp_path / "doc.pdf", ["The deficit is 1.9 trillion dollars."])
    for name, value in {
        "RAG_DOCUMENT": str(pdf),
        "CHROMA_DIR": str(tmp_path / "chroma"),
        "LLM_PROVIDER": "ollama",
        "LLM_MODEL": "small:3b",
    }.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setattr(agentlab.models, "get_embeddings", lambda config: fake_embeddings)
    service = api.service_from_env()
    assert service.model_name == "ollama:small:3b"
    assert service.prompt.name == "rag"
    assert [d.metadata["page"] for d in service.search("deficit")] == [1]
