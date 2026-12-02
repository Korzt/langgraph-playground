"""Calculator agent: arithmetic through tool calls, on the shared loop.

python -m agentlab.react
"""

from __future__ import annotations

from langchain_core.language_models import BaseChatModel
from langchain_core.tools import tool

from agentlab.loop import build_tool_agent


@tool
def add(a: float, b: float) -> float:
    """Return a + b."""
    return a + b


@tool
def subtract(a: float, b: float) -> float:
    """Return a - b."""
    return a - b


@tool
def multiply(a: float, b: float) -> float:
    """Return a * b."""
    return a * b


@tool
def divide(a: float, b: float) -> float:
    """Return a / b. Fails if b is 0."""
    if b == 0:
        raise ValueError("Cannot divide by zero.")
    return a / b


@tool
def power(base: float, exponent: float) -> float:
    """Return base raised to exponent."""
    return base**exponent


TOOLS = [add, subtract, multiply, divide, power]


def build_graph(model: BaseChatModel, system: str, *, max_steps: int = 10):
    return build_tool_agent(model, TOOLS, system, max_steps=max_steps)


def main() -> None:
    from agentlab.cli import chat, load_config
    from agentlab.models import get_chat_model
    from agentlab.prompts import load_prompt

    config = load_config()
    prompt = load_prompt("react", config.prompts_dir)
    graph = build_graph(get_chat_model(config), prompt.text, max_steps=config.max_steps)
    chat(graph, f"Calculator ({config.llm_provider}:{config.llm_model})")


if __name__ == "__main__":
    main()
