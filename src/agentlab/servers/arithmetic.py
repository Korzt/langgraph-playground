"""Arithmetic MCP server. The functions are plain Python so tests can call them directly."""

from mcp.server.fastmcp import FastMCP

mcp = FastMCP("Arithmetic", log_level="WARNING")


@mcp.tool()
def add(a: float, b: float) -> float:
    """Return a + b."""
    return a + b


@mcp.tool()
def subtract(a: float, b: float) -> float:
    """Return a - b."""
    return a - b


@mcp.tool()
def multiply(a: float, b: float) -> float:
    """Return a * b."""
    return a * b


@mcp.tool()
def divide(a: float, b: float) -> float:
    """Return a / b. Fails if b is 0."""
    if b == 0:
        raise ValueError("Cannot divide by zero.")
    return a / b


if __name__ == "__main__":
    mcp.run(transport="stdio")
