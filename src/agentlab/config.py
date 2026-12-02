"""Settings, read from the environment with defaults.

Nothing here does I/O. CLIs call `load_dotenv()` before `Config.from_env()`, so a `.env`
file is optional.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]

# Small by default (a 1.9 GB download, runs on CPU); set LLM_MODEL for a larger one.
DEFAULT_MODELS = {
    "ollama": "qwen2.5:3b",
    "gemini": "gemini-2.5-flash",
}
DEFAULT_EMBEDDING_MODEL = "BAAI/bge-small-en-v1.5"
PROVIDERS = tuple(DEFAULT_MODELS)


class ConfigError(ValueError):
    """A setting is missing or invalid."""


@dataclass(frozen=True)
class Config:
    llm_provider: str = "ollama"
    llm_model: str = DEFAULT_MODELS["ollama"]
    llm_temperature: float = 0.0
    ollama_base_url: str = "http://localhost:11434"
    google_api_key: str | None = field(default=None, repr=False)

    embedding_model: str = DEFAULT_EMBEDDING_MODEL
    rag_document: Path = REPO_ROOT / "resources" / "cbo-budget-and-economic-outlook.pdf"
    chunk_size: int = 1000
    chunk_overlap: int = 200
    retriever_k: int = 5
    chroma_dir: Path = REPO_ROOT / ".chroma"

    drafts_dir: Path = REPO_ROOT / "drafts"
    prompts_dir: Path = REPO_ROOT / "prompts"
    max_steps: int = 10

    mcp_servers: tuple[str, ...] = ("arithmetic", "products", "weather")
    go_server_url: str = "http://localhost:3000"

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> Config:
        env = os.environ if env is None else env

        def get(name: str) -> str | None:
            value = env.get(name, "").strip()
            return value or None

        def number(name: str, kind: type, default):
            raw = get(name)
            if raw is None:
                return default
            try:
                return kind(raw)
            except ValueError:
                raise ConfigError(f"{name} must be a {kind.__name__}, got {raw!r}") from None

        defaults = cls()
        provider = (get("LLM_PROVIDER") or defaults.llm_provider).lower()
        if provider not in PROVIDERS:
            raise ConfigError(
                f"LLM_PROVIDER must be one of {', '.join(PROVIDERS)}, got {provider!r}"
            )

        api_key = None
        if provider == "gemini":
            api_key = get("GOOGLE_API_KEY")
            if api_key is None:
                raise ConfigError("LLM_PROVIDER=gemini needs GOOGLE_API_KEY")

        servers = get("MCP_SERVERS")
        config = cls(
            llm_provider=provider,
            llm_model=get("LLM_MODEL") or DEFAULT_MODELS[provider],
            llm_temperature=number("LLM_TEMPERATURE", float, defaults.llm_temperature),
            ollama_base_url=get("OLLAMA_BASE_URL") or defaults.ollama_base_url,
            google_api_key=api_key,
            embedding_model=get("EMBEDDING_MODEL") or defaults.embedding_model,
            rag_document=Path(get("RAG_DOCUMENT") or defaults.rag_document),
            chunk_size=number("CHUNK_SIZE", int, defaults.chunk_size),
            chunk_overlap=number("CHUNK_OVERLAP", int, defaults.chunk_overlap),
            retriever_k=number("RETRIEVER_K", int, defaults.retriever_k),
            chroma_dir=Path(get("CHROMA_DIR") or defaults.chroma_dir),
            drafts_dir=Path(get("DRAFTS_DIR") or defaults.drafts_dir),
            prompts_dir=Path(get("PROMPTS_DIR") or defaults.prompts_dir),
            max_steps=number("MAX_STEPS", int, defaults.max_steps),
            mcp_servers=tuple(s.strip() for s in servers.split(",") if s.strip())
            if servers
            else defaults.mcp_servers,
            go_server_url=get("GO_SERVER_URL") or defaults.go_server_url,
        )
        config.validate()
        return config

    def validate(self) -> None:
        if self.chunk_size <= 0:
            raise ConfigError("CHUNK_SIZE must be positive")
        if not 0 <= self.chunk_overlap < self.chunk_size:
            raise ConfigError("CHUNK_OVERLAP must be at least 0 and less than CHUNK_SIZE")
        if self.retriever_k <= 0:
            raise ConfigError("RETRIEVER_K must be positive")
        if self.max_steps <= 0:
            raise ConfigError("MAX_STEPS must be positive")
