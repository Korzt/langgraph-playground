import json
from dataclasses import replace

import pytest
from conftest import tool_call, write_pdf
from langchain_core.documents import Document
from langchain_core.messages import AIMessage, HumanMessage

from agentlab.rag import ingest
from agentlab.rag.agent import build_graph
from agentlab.rag.ingest import Page, chunk_pages, ensure_store, read_pages
from agentlab.rag.retrieve import NO_RESULTS, format_passages, make_retrieve_tool, store_search

# --- Reading and chunking ---------------------------------------------------------------


def test_read_pages_numbers_from_one_and_skips_blank_pages(tmp_path):
    pdf = write_pdf(tmp_path / "doc.pdf", ["First page", "", "Third page"])
    pages = read_pages(pdf)
    assert [(p.number, p.text) for p in pages] == [(1, "First page"), (3, "Third page")]


def test_chunks_respect_size_and_keep_their_page():
    text = " ".join(f"word{i}" for i in range(400))  # ~3,000 characters
    chunks = chunk_pages([Page(7, text)], chunk_size=500, chunk_overlap=100)
    assert len(chunks) > 1
    assert all(len(c.page_content) <= 500 for c in chunks)
    assert {c.metadata["page"] for c in chunks} == {7}
    assert [c.id for c in chunks] == [f"p7-c{i}" for i in range(len(chunks))]


def test_chunks_overlap():
    text = " ".join(f"word{i}" for i in range(400))
    first, second, *_ = chunk_pages([Page(1, text)], chunk_size=500, chunk_overlap=100)
    tail = first.page_content.split()[-3:]
    assert " ".join(tail) in second.page_content


def test_chunks_never_cross_pages():
    chunks = chunk_pages([Page(1, "alpha " * 50), Page(2, "beta " * 50)], 120, 20)
    for chunk in chunks:
        expected = "alpha" if chunk.metadata["page"] == 1 else "beta"
        assert set(chunk.page_content.split()) == {expected}


# --- Store: build once, rebuild on change ---------------------------------------------


@pytest.fixture
def rag_config(config):
    write_pdf(config.rag_document, ["The deficit is 1.9 trillion dollars.", "Debt rises."])
    return replace(config, chunk_size=200, chunk_overlap=20)


def test_first_run_builds_and_second_reuses(rag_config, fake_embeddings, monkeypatch):
    store, rebuilt = ensure_store(rag_config, fake_embeddings)
    assert rebuilt and store._collection.count() == 2

    def fail(*args):
        raise AssertionError("re-read the PDF on an unchanged document")

    monkeypatch.setattr(ingest, "read_pages", fail)
    store, rebuilt = ensure_store(rag_config, fake_embeddings)
    assert not rebuilt and store._collection.count() == 2


@pytest.mark.parametrize(
    "change",
    [
        {"chunk_size": 300},
        {"chunk_overlap": 10},
        {"embedding_model": "another/model"},
    ],
)
def test_setting_change_rebuilds(rag_config, fake_embeddings, change):
    ensure_store(rag_config, fake_embeddings)
    _, rebuilt = ensure_store(replace(rag_config, **change), fake_embeddings)
    assert rebuilt


def test_document_change_rebuilds_without_stale_chunks(rag_config, fake_embeddings):
    ensure_store(rag_config, fake_embeddings)
    write_pdf(rag_config.rag_document, ["Only one page now."])
    store, rebuilt = ensure_store(rag_config, fake_embeddings)
    assert rebuilt and store._collection.count() == 1
    marker = json.loads((rag_config.chroma_dir / ingest.FINGERPRINT_FILE).read_text())
    assert marker["source_sha256"] == ingest.file_sha256(rag_config.rag_document)


def test_missing_document(config, fake_embeddings):
    with pytest.raises(FileNotFoundError, match="SOURCES.md"):
        ensure_store(config, fake_embeddings)


def test_document_without_text(config, fake_embeddings):
    write_pdf(config.rag_document, [""])
    with pytest.raises(ValueError, match="No text"):
        ensure_store(config, fake_embeddings)
    assert not (config.chroma_dir / ingest.FINGERPRINT_FILE).exists()


def test_store_search_returns_k(rag_config, fake_embeddings):
    store, _ = ensure_store(rag_config, fake_embeddings)
    assert len(store_search(store, 1)("deficit")) == 1
    assert len(store_search(store, 5)("deficit")) == 2  # only 2 chunks exist


# --- Retrieval tool and agent -----------------------------------------------------------


def test_passages_tagged_with_page():
    docs = [Document("Alpha.", metadata={"page": 3}), Document("Beta.", metadata={"page": 9})]
    assert format_passages(docs) == "[p. 3] Alpha.\n\n[p. 9] Beta."


def test_tool_reports_empty_results():
    assert make_retrieve_tool(lambda query: []).invoke({"query": "x"}) == NO_RESULTS


def test_agent_searches_then_answers(scripted):
    queries = []

    def search(query):
        queries.append(query)
        return [Document("The deficit is $1.9 trillion.", metadata={"page": 4})]

    model = scripted(
        tool_call("search_document", {"query": "deficit 2026"}),
        AIMessage("The deficit is $1.9 trillion [p. 4]."),
    )
    graph = build_graph(model, make_retrieve_tool(search), "rag prompt")
    state = graph.invoke({"messages": [HumanMessage("Deficit?")], "steps": 0})
    assert queries == ["deficit 2026"]
    assert state["messages"][2].content == "[p. 4] The deficit is $1.9 trillion."
    assert state["messages"][-1].content.endswith("[p. 4].")
