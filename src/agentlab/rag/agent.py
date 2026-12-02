"""The RAG agent: the shared loop with one retrieval tool, plus how its answers are read."""

from __future__ import annotations

import re

from langchain_core.language_models import BaseChatModel
from langchain_core.tools import BaseTool

from agentlab.loop import build_tool_agent

# The fixed refusal the prompt asks for, so the eval can score refusals exactly.
REFUSAL = "The document doesn't say."

_BRACKETS = re.compile(r"\[([^\]]*)\]")
_PAGE = re.compile(r"\bp{1,2}\.\s*(\d+)")
_SPACES = re.compile(r"\s+")


def build_graph(model: BaseChatModel, retrieve_tool: BaseTool, system: str, *, max_steps: int = 10):
    return build_tool_agent(model, [retrieve_tool], system, max_steps=max_steps)


def cited_pages(answer: str) -> set[int]:
    """Pages cited as [p. 12], [p. 3; p. 5] or [pp. 3]."""
    return {int(page) for inner in _BRACKETS.findall(answer) for page in _PAGE.findall(inner)}


def _flatten(text: str) -> str:
    return _SPACES.sub(" ", text.lower().replace("’", "'")).strip()


def is_refusal(answer: str) -> bool:
    """Whether the answer contains the fixed refusal (case, curly quotes and spacing aside)."""
    return _flatten(REFUSAL) in _flatten(answer)
