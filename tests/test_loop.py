import pytest
from conftest import tool_call
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.tools import tool

from agentlab.loop import build_tool_agent, step_limit_message


@tool
def echo(text: str) -> str:
    """Return the text."""
    return text


@tool
def broken(text: str) -> str:
    """Always fails."""
    raise RuntimeError("tool exploded")


def run(model, *, max_steps=5, tools=(echo, broken), system="be helpful", done=None):
    graph = build_tool_agent(model, tools, system, max_steps=max_steps, done=done)
    return graph.invoke({"messages": [HumanMessage("hi")], "steps": 0})


def kinds(state):
    return [m.type for m in state["messages"]]


def test_answer_without_tools_ends(scripted):
    state = run(scripted(AIMessage("hello")))
    assert kinds(state) == ["human", "ai"]
    assert state["steps"] == 1


def test_tool_call_goes_to_tools_then_back_to_model(scripted):
    model = scripted(tool_call("echo", {"text": "ping"}), AIMessage("done"))
    state = run(model)
    assert kinds(state) == ["human", "ai", "tool", "ai"]
    assert state["messages"][2].content == "ping"
    assert state["messages"][-1].content == "done"
    assert state["steps"] == 2


def test_system_prompt_sent_first_and_tools_bound(scripted):
    model = scripted(AIMessage("ok"))
    run(model, system="SYSTEM TEXT")
    sent = model.calls[0]
    assert isinstance(sent[0], SystemMessage) and sent[0].content == "SYSTEM TEXT"
    assert [t.name for t in model.bound_tools] == ["echo", "broken"]


def test_system_prompt_can_depend_on_state(scripted):
    model = scripted(AIMessage("ok"))
    run(model, system=lambda state: f"{len(state['messages'])} messages")
    assert model.calls[0][0].content == "1 messages"


def test_tool_error_becomes_error_message_and_run_continues(scripted):
    state = run(scripted(tool_call("broken", {"text": "x"}), AIMessage("sorry")))
    result = state["messages"][2]
    assert isinstance(result, ToolMessage) and result.status == "error"
    assert "tool exploded" in result.content
    assert state["messages"][-1].content == "sorry"


def test_unknown_tool_becomes_error_message(scripted):
    state = run(scripted(tool_call("no_such_tool"), AIMessage("sorry")))
    result = state["messages"][2]
    assert result.status == "error"
    assert "not a valid tool" in result.content


def test_bad_arguments_become_error_message(scripted):
    state = run(scripted(tool_call("echo", {}), AIMessage("sorry")))
    assert state["messages"][2].status == "error"


def test_step_limit_ends_with_plain_answer(scripted):
    model = scripted(*(tool_call("echo", {"text": "again"}, f"c{i}") for i in range(3)))
    state = run(model, max_steps=2)
    last = state["messages"][-1]
    assert isinstance(last, AIMessage) and not last.tool_calls
    assert last.content == step_limit_message(2)
    assert state["steps"] == 2
    assert len(model.responses) == 1  # the third scripted call was never requested


def test_step_limit_answers_pending_tool_calls(scripted):
    state = run(scripted(tool_call("echo", {"text": "x"}, "c1")), max_steps=1)
    skipped = state["messages"][-2]
    assert isinstance(skipped, ToolMessage)
    assert skipped.tool_call_id == "c1" and skipped.status == "error"


def test_done_ends_after_tools(scripted):
    model = scripted(tool_call("echo", {"text": "x"}), AIMessage("not reached"))
    state = run(model, done=lambda state: True)
    assert kinds(state)[-1] == "tool"
    assert len(model.responses) == 1


def test_max_steps_must_be_positive(scripted):
    with pytest.raises(ValueError):
        build_tool_agent(scripted(), [echo], "s", max_steps=0)


# The tests catch a broken route (epics E3): with `after_model` sending tool calls to END,
# 6 of the tests above fail. Checked by hand on 2026-12-02.
