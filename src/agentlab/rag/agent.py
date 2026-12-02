"""The RAG agent: the shared loop with one retrieval tool."""

from __future__ import annotations

from langchain_core.language_models import BaseChatModel
from langchain_core.tools import BaseTool

from agentlab.loop import build_tool_agent

# The fixed refusal the prompt asks for, so the eval can score refusals exactly.
REFUSAL = "The document doesn't say."


def build_graph(model: BaseChatModel, retrieve_tool: BaseTool, system: str, *, max_steps: int = 10):
    return build_tool_agent(model, [retrieve_tool], system, max_steps=max_steps)
