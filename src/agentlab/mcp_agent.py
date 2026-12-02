"""MCP agent: the shared loop with tools loaded from MCP servers over stdio.

    python -m agentlab.mcp_agent

Servers come from `MCP_SERVERS` (default: arithmetic, products, weather) and are launched
with the current interpreter, so they run in the same environment as the agent.
"""

from __future__ import annotations

import os
import sys

from langchain_core.language_models import BaseChatModel
from langchain_core.tools import BaseTool

from agentlab.config import Config
from agentlab.loop import build_tool_agent

KNOWN_SERVERS = ("arithmetic", "products", "weather")


def server_connections(config: Config) -> dict[str, dict]:
    unknown = set(config.mcp_servers) - set(KNOWN_SERVERS)
    if unknown:
        raise ValueError(f"Unknown MCP servers: {', '.join(sorted(unknown))}")
    # stdio servers get a minimal environment by default; pass ours through.
    env = {**os.environ, "GO_SERVER_URL": config.go_server_url}
    return {
        name: {
            "transport": "stdio",
            "command": sys.executable,
            "args": ["-m", f"agentlab.servers.{name}"],
            "env": env,
        }
        for name in config.mcp_servers
    }


async def load_tools(config: Config) -> list[BaseTool]:
    from langchain_mcp_adapters.client import MultiServerMCPClient

    return await MultiServerMCPClient(server_connections(config)).get_tools()


def build_graph(model: BaseChatModel, tools: list[BaseTool], system: str, *, max_steps: int = 10):
    return build_tool_agent(model, tools, system, max_steps=max_steps)


async def amain() -> None:
    from agentlab.cli import achat, load_config
    from agentlab.models import get_chat_model
    from agentlab.prompts import load_prompt

    config = load_config()
    tools = await load_tools(config)
    print(f"Loaded tools: {', '.join(t.name for t in tools)}")
    prompt = load_prompt("mcp_agent", config.prompts_dir)
    graph = build_graph(get_chat_model(config), tools, prompt.text, max_steps=config.max_steps)
    await achat(graph, f"MCP agent ({config.llm_provider}:{config.llm_model})")


def main() -> None:
    import asyncio

    asyncio.run(amain())


if __name__ == "__main__":
    main()
