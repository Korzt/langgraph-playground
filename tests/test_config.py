from pathlib import Path

import pytest

from agentlab.config import DEFAULT_MODELS, Config, ConfigError


def test_defaults_need_no_environment():
    config = Config.from_env({})
    assert config.llm_provider == "ollama"
    assert config.llm_model == DEFAULT_MODELS["ollama"]
    assert config.google_api_key is None
    assert config.mcp_servers == ("arithmetic", "products", "weather")


def test_reads_every_setting():
    env = {
        "LLM_PROVIDER": "OLLAMA",
        "LLM_MODEL": "small:3b",
        "LLM_TEMPERATURE": "0.5",
        "OLLAMA_BASE_URL": "http://ollama:11434",
        "EMBEDDING_MODEL": "some/embedder",
        "RAG_DOCUMENT": "docs/x.pdf",
        "CHUNK_SIZE": "800",
        "CHUNK_OVERLAP": "80",
        "RETRIEVER_K": "3",
        "CHROMA_DIR": "store",
        "DRAFTS_DIR": "out",
        "PROMPTS_DIR": "p",
        "MAX_STEPS": "4",
        "MCP_SERVERS": " arithmetic , weather ,",
        "GO_SERVER_URL": "http://go:3000",
    }
    config = Config.from_env(env)
    assert config.llm_provider == "ollama"
    assert config.llm_model == "small:3b"
    assert config.llm_temperature == 0.5
    assert config.ollama_base_url == "http://ollama:11434"
    assert config.embedding_model == "some/embedder"
    assert config.rag_document == Path("docs/x.pdf")
    assert (config.chunk_size, config.chunk_overlap, config.retriever_k) == (800, 80, 3)
    assert config.chroma_dir == Path("store")
    assert config.drafts_dir == Path("out")
    assert config.prompts_dir == Path("p")
    assert config.max_steps == 4
    assert config.mcp_servers == ("arithmetic", "weather")
    assert config.go_server_url == "http://go:3000"


def test_blank_values_use_defaults():
    assert Config.from_env({"LLM_MODEL": "  ", "CHUNK_SIZE": ""}) == Config.from_env({})


def test_gemini_needs_key_and_has_own_default_model():
    with pytest.raises(ConfigError, match="GOOGLE_API_KEY"):
        Config.from_env({"LLM_PROVIDER": "gemini"})
    config = Config.from_env({"LLM_PROVIDER": "gemini", "GOOGLE_API_KEY": "secret-123"})
    assert config.llm_model == DEFAULT_MODELS["gemini"]
    assert config.google_api_key == "secret-123"
    assert "secret-123" not in repr(config)


def test_key_ignored_for_ollama():
    assert Config.from_env({"GOOGLE_API_KEY": "k"}).google_api_key is None


@pytest.mark.parametrize(
    ("env", "message"),
    [
        ({"LLM_PROVIDER": "openai"}, "LLM_PROVIDER"),
        ({"CHUNK_SIZE": "big"}, "CHUNK_SIZE must be a int"),
        ({"LLM_TEMPERATURE": "warm"}, "LLM_TEMPERATURE"),
        ({"CHUNK_SIZE": "0"}, "CHUNK_SIZE must be positive"),
        ({"CHUNK_SIZE": "100", "CHUNK_OVERLAP": "100"}, "CHUNK_OVERLAP"),
        ({"CHUNK_OVERLAP": "-1"}, "CHUNK_OVERLAP"),
        ({"RETRIEVER_K": "0"}, "RETRIEVER_K"),
        ({"MAX_STEPS": "0"}, "MAX_STEPS"),
    ],
)
def test_invalid_settings(env, message):
    with pytest.raises(ConfigError, match=message):
        Config.from_env(env)
