from dataclasses import replace

import numpy as np
import pytest

from agentlab import models
from agentlab.config import Config


def test_ollama_model_from_config():
    config = replace(
        Config(), llm_model="small:3b", ollama_base_url="http://o:1", llm_temperature=0.2
    )
    model = models.get_chat_model(config)
    assert type(model).__name__ == "ChatOllama"
    assert (model.model, model.base_url, model.temperature) == ("small:3b", "http://o:1", 0.2)


def test_gemini_model_from_config():
    config = Config.from_env({"LLM_PROVIDER": "gemini", "GOOGLE_API_KEY": "test-key"})
    model = models.get_chat_model(config)
    assert type(model).__name__ == "ChatGoogleGenerativeAI"
    assert config.llm_model in model.model


def test_unknown_provider():
    with pytest.raises(ValueError):
        models.get_chat_model(replace(Config(), llm_provider="other"))


class FakeTextEmbedding:
    instances = 0

    def __init__(self, model_name, cache_dir=None):
        FakeTextEmbedding.instances += 1
        self.model_name = model_name

    def embed(self, texts):
        return (np.array([float(len(t)), 1.0]) for t in texts)

    def query_embed(self, text):
        return iter([np.array([float(len(text)), 0.0])])


def test_fastembed_adapter_loads_lazily_once(monkeypatch):
    import fastembed

    monkeypatch.setattr(fastembed, "TextEmbedding", FakeTextEmbedding)
    FakeTextEmbedding.instances = 0
    embeddings = models.get_embeddings(replace(Config(), embedding_model="tiny/model"))
    assert embeddings.model_name == "tiny/model"
    assert FakeTextEmbedding.instances == 0  # nothing loaded until first use

    assert embeddings.embed_documents(["ab", "abcd"]) == [[2.0, 1.0], [4.0, 1.0]]
    assert embeddings.embed_query("abc") == [3.0, 0.0]
    assert FakeTextEmbedding.instances == 1
