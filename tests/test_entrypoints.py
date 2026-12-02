"""Each agent's `main()`, end to end with a scripted model and typed input."""

import pytest
from conftest import tool_call, write_pdf
from langchain_core.messages import AIMessage
from test_cli import feed

import agentlab.models
from agentlab import cli, drafter, mcp_agent, react
from agentlab.rag import __main__ as rag_main

ENV_VARS = ("LLM_PROVIDER", "LLM_MODEL", "RAG_DOCUMENT", "CHROMA_DIR", "DRAFTS_DIR")


@pytest.fixture
def use_model(monkeypatch):
    """Isolate from .env and the shell; `use_model(model)` makes every CLI use it."""
    monkeypatch.setattr(cli, "load_dotenv", lambda: None)
    for name in ENV_VARS:
        monkeypatch.delenv(name, raising=False)

    def install(model):
        monkeypatch.setattr(agentlab.models, "get_chat_model", lambda config: model)
        monkeypatch.setattr(rag_main, "get_chat_model", lambda config: model)

    return install


def test_react_main(monkeypatch, use_model, scripted, capsys):
    use_model(scripted(AIMessage("Answer: 4")))
    feed(monkeypatch, "2+2")
    react.main()
    assert "Agent: Answer: 4" in capsys.readouterr().out


def test_drafter_main_ends_on_save(monkeypatch, tmp_path, use_model, scripted, capsys):
    monkeypatch.setenv("DRAFTS_DIR", str(tmp_path))
    use_model(
        scripted(
            tool_call("update", {"content": "Hi"}, "c1"),
            AIMessage("Updated."),
            tool_call("save", {"filename": "hi.md"}, "c2"),
        )
    )
    feed(monkeypatch, "write hi", "save it", "never read")
    drafter.main()
    assert (tmp_path / "hi.md").read_text(encoding="utf-8") == "Hi"
    assert "Saved:" in capsys.readouterr().out


def test_mcp_main_lists_loaded_tools(monkeypatch, use_model, scripted, capsys):
    async def no_tools(config):
        return []

    monkeypatch.setattr(mcp_agent, "load_tools", no_tools)
    use_model(scripted(AIMessage("hello")))
    feed(monkeypatch, "hi")
    mcp_agent.main()
    out = capsys.readouterr().out
    assert "Loaded tools: " in out and "Agent: hello" in out


def test_rag_main_builds_store_and_answers(
    monkeypatch, tmp_path, use_model, scripted, fake_embeddings, capsys
):
    pdf = write_pdf(tmp_path / "doc.pdf", ["The deficit is 1.9 trillion dollars."])
    monkeypatch.setenv("RAG_DOCUMENT", str(pdf))
    monkeypatch.setenv("CHROMA_DIR", str(tmp_path / "chroma"))
    monkeypatch.setattr(rag_main, "get_embeddings", lambda config: fake_embeddings)
    use_model(scripted(tool_call("search_document", {"query": "deficit"}), AIMessage("1.9 [p. 1]")))
    feed(monkeypatch, "Deficit?")
    rag_main.main()
    out = capsys.readouterr().out
    assert "Built the store." in out and "Agent: 1.9 [p. 1]" in out


def test_rag_main_missing_document_exits(monkeypatch, tmp_path, use_model, fake_embeddings):
    monkeypatch.setenv("RAG_DOCUMENT", str(tmp_path / "missing.pdf"))
    monkeypatch.setattr(rag_main, "get_embeddings", lambda config: fake_embeddings)
    with pytest.raises(SystemExit, match="SOURCES.md"):
        rag_main.main()
