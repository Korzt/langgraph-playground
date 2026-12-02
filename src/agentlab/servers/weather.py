"""Weather MCP server for US locations, using the National Weather Service API.

Adapted from the MCP quickstart's weather server
(https://modelcontextprotocol.io/quickstart/server). Calls the live NWS API; tests mock it.
"""

from __future__ import annotations

from typing import Any

import httpx
from mcp.server.fastmcp import FastMCP

mcp = FastMCP("Weather", log_level="WARNING")

NWS_API_BASE = "https://api.weather.gov"
USER_AGENT = "agentlab-weather/1.0"


async def nws_get(client: httpx.AsyncClient, url: str) -> dict[str, Any] | None:
    headers = {"User-Agent": USER_AGENT, "Accept": "application/geo+json"}
    try:
        response = await client.get(url, headers=headers, timeout=30.0)
        response.raise_for_status()
        return response.json()
    except (httpx.HTTPError, ValueError):
        return None


def format_alert(feature: dict[str, Any]) -> str:
    props = feature.get("properties", {})
    return "\n".join(
        [
            f"Event: {props.get('event', 'Unknown')}",
            f"Area: {props.get('areaDesc', 'Unknown')}",
            f"Severity: {props.get('severity', 'Unknown')}",
            f"Description: {props.get('description', 'No description available')}",
            f"Instructions: {props.get('instruction', 'None given')}",
        ]
    )


def format_period(period: dict[str, Any]) -> str:
    return "\n".join(
        [
            f"{period['name']}:",
            f"Temperature: {period['temperature']}°{period['temperatureUnit']}",
            f"Wind: {period['windSpeed']} {period['windDirection']}",
            f"Forecast: {period['detailedForecast']}",
        ]
    )


@mcp.tool()
async def get_alerts(state: str) -> str:
    """Get active weather alerts for a US state (two-letter code, e.g. CA, NY)."""
    async with httpx.AsyncClient() as client:
        data = await nws_get(client, f"{NWS_API_BASE}/alerts/active/area/{state.upper()}")
    if not data or "features" not in data:
        return "Unable to fetch alerts."
    if not data["features"]:
        return f"No active alerts for {state.upper()}."
    return "\n---\n".join(format_alert(f) for f in data["features"])


@mcp.tool()
async def get_forecast(latitude: float, longitude: float) -> str:
    """Get the weather forecast for a US location."""
    async with httpx.AsyncClient() as client:
        points = await nws_get(client, f"{NWS_API_BASE}/points/{latitude},{longitude}")
        if not points:
            return "Unable to fetch forecast data for this location."
        forecast = await nws_get(client, points["properties"]["forecast"])
    if not forecast:
        return "Unable to fetch the detailed forecast."
    periods = forecast["properties"]["periods"][:5]
    return "\n---\n".join(format_period(p) for p in periods)


if __name__ == "__main__":
    mcp.run(transport="stdio")
