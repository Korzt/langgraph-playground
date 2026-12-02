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
from langchain_core.runnables import RunnableConfig
from langchain_core.tools import BaseTool
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages
from langgraph.prebuilt import ToolNode
from langgraph.types import Command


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
    sequential_tools: bool = False,
):
    """Compile the loop. `system` is the system prompt, or a function of the state.

    `sequential_tools`: when the model makes several tool calls in one step, run them in
    order, each seeing the state the previous one left. Needed when tools change state
    other tools read (the drafter's `update` then `save`); by default they run in parallel
    against the same state.
    """
    if max_steps <= 0:
        raise ValueError("max_steps must be positive")
    bound = model.bind_tools(list(tools))
    tool_node = ToolNode(list(tools), handle_tool_errors=True)

    def run_tools_in_order(state, config: RunnableConfig) -> dict:
        *history, step = state["messages"]
        working = dict(state)
        produced: list[AnyMessage] = []
        changed: dict = {}
        for call in step.tool_calls:
            one_call = step.model_copy(update={"tool_calls": [call]})
            result = tool_node.invoke({**working, "messages": [*history, one_call]}, config)
            for item in result if isinstance(result, list) else [result]:
                update = item.update if isinstance(item, Command) else item
                for key, value in update.items():
                    if key == "messages":
                        produced.extend(value)
                    else:
                        working[key] = changed[key] = value
        return {"messages": produced, **changed}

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
    graph.add_node("tools", run_tools_in_order if sequential_tools else tool_node)
    graph.add_node("step_limit", stop_at_limit)
    graph.add_edge(START, "model")
    graph.add_conditional_edges("model", after_model, ["tools", "step_limit", END])
    graph.add_conditional_edges("tools", after_tools, ["model", END])
    graph.add_edge("step_limit", END)
    return graph.compile()
