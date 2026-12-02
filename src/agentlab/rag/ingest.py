"""PDF → pages → chunks → embeddings → Chroma.

Chunks never cross a page, so every chunk carries the one page it came from, and the
agent's citations can be checked against it. The store is rebuilt only when its
fingerprint changes: the document's hash, the embedding model or the chunking settings.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings
from langchain_text_splitters import RecursiveCharacterTextSplitter

from agentlab.config import Config

COLLECTION = "document"
FINGERPRINT_FILE = "fingerprint.json"


@dataclass(frozen=True)
class Page:
    number: int  # 1-based, as printed by a PDF viewer
    text: str


def read_pages(pdf_path: Path) -> list[Page]:
    from pypdf import PdfReader

    reader = PdfReader(pdf_path)
    pages = [Page(i, page.extract_text() or "") for i, page in enumerate(reader.pages, start=1)]
    return [page for page in pages if page.text.strip()]


def chunk_pages(pages: list[Page], chunk_size: int, chunk_overlap: int) -> list[Document]:
    splitter = RecursiveCharacterTextSplitter(chunk_size=chunk_size, chunk_overlap=chunk_overlap)
    return [
        Document(text, id=f"p{page.number}-c{i}", metadata={"page": page.number, "chunk": i})
        for page in pages
        for i, text in enumerate(splitter.split_text(page.text))
    ]


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as file:
        for block in iter(lambda: file.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def fingerprint(config: Config) -> dict:
    return {
        "source": config.rag_document.name,
        "source_sha256": file_sha256(config.rag_document),
        "embedding_model": config.embedding_model,
        "chunk_size": config.chunk_size,
        "chunk_overlap": config.chunk_overlap,
    }


def open_store(config: Config, embeddings: Embeddings):
    import chromadb
    from langchain_chroma import Chroma

    client = chromadb.PersistentClient(
        path=str(config.chroma_dir),
        settings=chromadb.Settings(anonymized_telemetry=False),
    )
    return Chroma(collection_name=COLLECTION, embedding_function=embeddings, client=client)


def ensure_store(config: Config, embeddings: Embeddings):
    """Open the store, rebuilding it first if it's missing or stale.

    Returns `(store, rebuilt)`.
    """
    if not config.rag_document.is_file():
        raise FileNotFoundError(
            f"RAG document not found: {config.rag_document}. See resources/SOURCES.md."
        )
    wanted = fingerprint(config)
    marker = config.chroma_dir / FINGERPRINT_FILE
    config.chroma_dir.mkdir(parents=True, exist_ok=True)
    store = open_store(config, embeddings)

    current = json.loads(marker.read_text(encoding="utf-8")) if marker.is_file() else None
    if current == wanted and store._collection.count() > 0:
        return store, False

    marker.unlink(missing_ok=True)  # a half-built store must not look current
    store.reset_collection()
    chunks = chunk_pages(read_pages(config.rag_document), config.chunk_size, config.chunk_overlap)
    if not chunks:
        raise ValueError(f"No text could be extracted from {config.rag_document}.")
    store.add_documents(chunks, ids=[chunk.id for chunk in chunks])
    marker.write_text(json.dumps(wanted, indent=2), encoding="utf-8")
    return store, True
