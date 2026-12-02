"""The one place chat models and embeddings are created.

Provider packages are imported inside the functions, so importing this module stays cheap
and a provider that isn't used never has to load.
"""

from __future__ import annotations

from langchain_core.embeddings import Embeddings
from langchain_core.language_models import BaseChatModel

from agentlab.config import Config


def get_chat_model(config: Config) -> BaseChatModel:
    if config.llm_provider == "ollama":
        from langchain_ollama import ChatOllama

        return ChatOllama(
            model=config.llm_model,
            base_url=config.ollama_base_url,
            temperature=config.llm_temperature,
        )
    if config.llm_provider == "gemini":
        from langchain_google_genai import ChatGoogleGenerativeAI

        return ChatGoogleGenerativeAI(
            model=config.llm_model,
            temperature=config.llm_temperature,
            google_api_key=config.google_api_key,
        )
    raise ValueError(f"Unknown provider: {config.llm_provider}")


class FastEmbedEmbeddings(Embeddings):
    """LangChain embeddings over `fastembed`, running in-process.

    The model downloads on first use (cached by fastembed), not when this is created.
    """

    def __init__(self, model_name: str, cache_dir: str | None = None) -> None:
        self.model_name = model_name
        self._cache_dir = cache_dir
        self._model = None

    def _load(self):
        if self._model is None:
            from fastembed import TextEmbedding

            self._model = TextEmbedding(model_name=self.model_name, cache_dir=self._cache_dir)
        return self._model

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [vector.tolist() for vector in self._load().embed(texts)]

    def embed_query(self, text: str) -> list[float]:
        return next(iter(self._load().query_embed(text))).tolist()


def get_embeddings(config: Config) -> FastEmbedEmbeddings:
    return FastEmbedEmbeddings(config.embedding_model)
