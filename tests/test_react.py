import pytest
from conftest import tool_call
from langchain_core.messages import AIMessage, HumanMessage

from agentlab import react


@pytest.mark.parametrize(
    ("tool", "args", "expected"),
    [
        (react.add, {"a": 2, "b": 3.5}, 5.5),
        (react.subtract, {"a": 2, "b": 3}, -1),
        (react.multiply, {"a": -4, "b": 2.5}, -10),
        (react.divide, {"a": 7, "b": 2}, 3.5),
        (react.power, {"base": 2, "exponent": 10}, 1024),
    ],
)
def test_tools(tool, args, expected):
    assert tool.invoke(args) == pytest.approx(expected)


def test_divide_by_zero_raises():
    with pytest.raises(ValueError, match="divide by zero"):
        react.divide.invoke({"a": 1, "b": 0})


def test_graph_uses_tools_in_sequence(scripted):
    model = scripted(
        tool_call("multiply", {"a": 6, "b": 7}, "c1"),
        tool_call("add", {"a": 42, "b": 1}, "c2"),
        AIMessage("Answer: 43"),
    )
    state = react.build_graph(model, "calc").invoke(
        {"messages": [HumanMessage("6*7+1")], "steps": 0}
    )
    results = [m.content for m in state["messages"] if m.type == "tool"]
    assert results == ["42.0", "43.0"]
    assert state["messages"][-1].content == "Answer: 43"
    assert {t.name for t in model.bound_tools} == {
        "add",
        "subtract",
        "multiply",
        "divide",
        "power",
    }


def test_divide_by_zero_reaches_model_as_error(scripted):
    model = scripted(tool_call("divide", {"a": 1, "b": 0}), AIMessage("Can't divide by zero."))
    state = react.build_graph(model, "calc").invoke({"messages": [HumanMessage("1/0")]})
    error = state["messages"][2]
    assert error.status == "error" and "divide by zero" in error.content
