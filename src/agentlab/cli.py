"""Shared interactive loop for the agent CLIs."""

from __future__ import annotations

import asyncio
from collections.abc import Callable

from dotenv import load_dotenv
from langchain_core.messages import AnyMessage, HumanMessage

from agentlab.config import Config, ConfigError

EXIT_WORDS = {"exit", "quit", ""}


def load_config() -> Config:
    load_dotenv()
    try:
        return Config.from_env()
    except ConfigError as error:
        raise SystemExit(f"Configuration error: {error}") from None


def read_line(prompt: str) -> str | None:
    try:
        line = input(prompt).strip()
    except (EOFError, KeyboardInterrupt):
        print()
        return None
    return None if line.lower() in EXIT_WORDS else line


StateFn = Callable[[dict], dict]


def chat(graph, title: str, *, carry: StateFn | None = None, stop=None) -> dict:
    """Run a conversation until the user exits. Returns the last state."""
    return asyncio.run(achat(graph, title, carry=carry, stop=stop))


async def achat(
    graph,
    title: str,
    *,
    carry: StateFn | None = None,
    stop: Callable[[dict], bool] | None = None,
) -> dict:
    """Async version; also what `chat` runs, so async-only tools (MCP) work in both.

    `carry(state)` picks state besides the messages to keep between turns; `stop(state)`
    ends the conversation early.
    """
    print(f"=== {title} === (empty line or 'exit' to quit)")
    state: dict = {"messages": []}
    while (line := read_line("\nYou: ")) is not None:
        history: list[AnyMessage] = state["messages"]
        run_input = {"messages": [*history, HumanMessage(line)], "steps": 0}
        if carry:
            run_input |= carry(state)
        state = await graph.ainvoke(run_input)
        print(f"\nAgent: {state['messages'][-1].content}")
        if stop and stop(state):
            break
    return state
