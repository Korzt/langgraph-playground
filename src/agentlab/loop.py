"""The tool-calling loop every agent runs on.

model → tools → model → … until the model answers without calling a tool. Three things
the course scripts didn't handle:

- A step limit. When the model still wants tools after `max_steps` calls, the run ends
  with a plain answer saying so, instead of LangGraph's `GraphRecursionError`.
- Tool failures. A tool that raises, gets bad arguments or doesn't exist becomes an error
  `ToolMessage` the model can react to; the run doesn't crash.
- An optional `done(state)` check after the tools run, so an agent can end on a tool's
  result (the drafter ends on a successful save).
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import Annotated, Any, TypedDict

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, AnyMessage, SystemMessage, ToolMessage
from langchain_core.tools import BaseTool
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages
from langgraph.prebuilt import ToolNode


class LoopState(TypedDict, total=False):
    messages: Annotated[list[AnyMessage], add_messages]
    steps: int  # model calls in this run; callers start each run at 0


def step_limit_message(max_steps: int) -> str:
    return f"I stopped after {max_steps} steps without reaching an answer."


def build_tool_agent(
    model: BaseChatModel,
    tools: Sequence[BaseTool],
    system: str | Callable[[Any], str],
    *,
    max_steps: int,
    state_schema: type = LoopState,
    done: Callable[[Any], bool] | None = None,
):
    """Compile the loop. `system` is the system prompt, or a function of the state."""
    if max_steps <= 0:
        raise ValueError("max_steps must be positive")
    bound = model.bind_tools(list(tools))

    def system_message(state) -> SystemMessage:
        return SystemMessage(system(state) if callable(system) else system)

    def call_model(state) -> dict:
        response = bound.invoke([system_message(state), *state["messages"]])
        return {"messages": [response], "steps": state.get("steps", 0) + 1}

    def stop_at_limit(state) -> dict:
        # Answer the pending tool calls so the history stays valid for the next turn.
        pending = state["messages"][-1].tool_calls
        skipped = [
            ToolMessage(
                "Not run: step limit reached.",
                tool_call_id=call["id"],
                name=call["name"],
                status="error",
            )
            for call in pending
        ]
        return {"messages": [*skipped, AIMessage(step_limit_message(max_steps))]}

    def after_model(state) -> str:
        last = state["messages"][-1]
        if not getattr(last, "tool_calls", None):
            return END
        if state.get("steps", 0) >= max_steps:
            return "step_limit"
        return "tools"

    def after_tools(state) -> str:
        return END if done is not None and done(state) else "model"

    graph = StateGraph(state_schema)
    graph.add_node("model", call_model)
    graph.add_node("tools", ToolNode(list(tools), handle_tool_errors=True))
    graph.add_node("step_limit", stop_at_limit)
    graph.add_edge(START, "model")
    graph.add_conditional_edges("model", after_model, ["tools", "step_limit", END])
    graph.add_conditional_edges("tools", after_tools, ["model", END])
    graph.add_edge("step_limit", END)
    return graph.compile()
