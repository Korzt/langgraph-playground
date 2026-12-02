"""Product catalog MCP server, backed by the Go JSON server (`servers/go-json-server`).

The Go server's URL comes from `GO_SERVER_URL` (default `http://localhost:3000`).
"""

from __future__ import annotations

import os
from typing import Any

import httpx
from mcp.server.fastmcp import FastMCP

mcp = FastMCP("ProductCatalog", log_level="WARNING")

DEFAULT_URL = "http://localhost:3000"


def products_url() -> str:
    return os.environ.get("GO_SERVER_URL", DEFAULT_URL).rstrip("/") + "/api/products"


async def fetch_products(client: httpx.AsyncClient, url: str) -> list[dict[str, Any]] | None:
    try:
        response = await client.get(url, headers={"Accept": "application/json"}, timeout=10.0)
        response.raise_for_status()
        return response.json()
    except (httpx.HTTPError, ValueError):
        return None


def format_product(product: dict[str, Any]) -> str:
    return "\n".join(
        [
            f"ID: {product['id']}",
            f"Name: {product['name']}",
            f"Category: {product['category']}",
            f"Price: ${product['price']:.2f}",
            f"In stock: {'yes' if product['in_stock'] else 'no'}",
            f"Rating: {product['rating']}/5",
            f"Tags: {', '.join(product.get('tags', []))}",
        ]
    )


def format_products(products: list[dict[str, Any]], category: str | None = None) -> str:
    if category:
        products = [p for p in products if p.get("category", "").lower() == category.lower()]
        if not products:
            return f"No products found in category '{category}'."
    if not products:
        return "The catalog is empty."
    return "\n-----\n".join(format_product(p) for p in products)


@mcp.tool()
async def list_products(category: str | None = None) -> str:
    """List products in the catalog, optionally only one category (e.g. electronics)."""
    async with httpx.AsyncClient() as client:
        products = await fetch_products(client, products_url())
    if products is None:
        return "Unable to reach the product catalog."
    return format_products(products, category)


if __name__ == "__main__":
    mcp.run(transport="stdio")
