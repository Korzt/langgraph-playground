"""The retrieval tool the agent calls. Passages are tagged with their page for citation."""

from __future__ import annotations

from collections.abc import Callable

from langchain_core.documents import Document
from langchain_core.tools import BaseTool, tool

NO_RESULTS = "No passages in the document match that query."

Search = Callable[[str], list[Document]]


def format_passages(docs: list[Document]) -> str:
    return "\n\n".join(f"[p. {doc.metadata['page']}] {doc.page_content}" for doc in docs)


def store_search(store, k: int) -> Search:
    return lambda query: store.similarity_search(query, k=k)


def make_retrieve_tool(search: Search) -> BaseTool:
    @tool
    def search_document(query: str) -> str:
        """Search the document for passages relevant to `query`. Each passage starts with
        its page, like [p. 12]."""
        docs = search(query)
        return format_passages(docs) if docs else NO_RESULTS

    return search_document
