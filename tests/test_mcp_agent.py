import asyncio
import sys
from dataclasses import replace

import pytest
from conftest import tool_call
from langchain_core.messages import AIMessage, HumanMessage

from agentlab.mcp_agent import build_graph, load_tools, server_connections


def test_connections_launch_servers_with_this_interpreter(config):
    connections = server_connections(replace(config, go_server_url="http://go:3000"))
    assert set(connections) == {"arithmetic", "products", "weather"}
    products = connections["products"]
    assert products["command"] == sys.executable
    assert products["args"] == ["-m", "agentlab.servers.products"]
    assert products["transport"] == "stdio"
    assert products["env"]["GO_SERVER_URL"] == "http://go:3000"


def test_unknown_server_rejected(config):
    with pytest.raises(ValueError, match="nope"):
        server_connections(replace(config, mcp_servers=("arithmetic", "nope")))


@pytest.mark.integration
def test_arithmetic_server_over_stdio(config, scripted):
    """Starts the real arithmetic server and calls it through the agent (no LLM)."""

    async def scenario():
        tools = await load_tools(replace(config, mcp_servers=("arithmetic",)))
        assert {t.name for t in tools} == {"add", "subtract", "multiply", "divide"}
        model = scripted(
            tool_call("multiply", {"a": 6, "b": 7}, "c1"),
            tool_call("divide", {"a": 1, "b": 0}, "c2"),
            AIMessage("done"),
        )
        graph = build_graph(model, tools, "mcp")
        return await graph.ainvoke({"messages": [HumanMessage("go")], "steps": 0})

    state = asyncio.run(scenario())
    product, division = [m for m in state["messages"] if m.type == "tool"]
    assert product.status == "success" and "42" in str(product.content)
    assert division.status == "error" and "divide by zero" in str(division.content)
