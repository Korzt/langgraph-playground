"""MCP servers' tools as plain functions; HTTP mocked with httpx.MockTransport."""

import asyncio

import httpx
import pytest

from agentlab.servers import arithmetic, products, weather

# --- Arithmetic ---------------------------------------------------------------------------


def test_arithmetic():
    assert arithmetic.add(2, 3) == 5
    assert arithmetic.subtract(2, 3) == -1
    assert arithmetic.multiply(4, 2.5) == 10
    assert arithmetic.divide(7, 2) == 3.5
    with pytest.raises(ValueError):
        arithmetic.divide(1, 0)


# --- Mocked HTTP ---------------------------------------------------------------------------


@pytest.fixture
def mock_http(monkeypatch):
    """Route every httpx.AsyncClient through `handler`; returns the requests made."""
    routes: dict[str, httpx.Response] = {}
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return routes.get(str(request.url), httpx.Response(404))

    real_client = httpx.AsyncClient

    def client(*args, **kwargs):
        return real_client(transport=httpx.MockTransport(handler))

    monkeypatch.setattr(httpx, "AsyncClient", client)
    return routes, seen


def run(coro):
    return asyncio.run(coro)


# --- Products ------------------------------------------------------------------------------

CATALOG = [
    {
        "id": 1,
        "name": "Wireless Mouse",
        "category": "electronics",
        "price": 29.99,
        "in_stock": True,
        "rating": 4.5,
        "tags": ["usb", "wireless"],
    },
    {
        "id": 2,
        "name": "Desk Lamp",
        "category": "home",
        "price": 15,
        "in_stock": False,
        "rating": 4.0,
        "tags": [],
    },
]


def test_format_product():
    text = products.format_product(CATALOG[1])
    assert "Name: Desk Lamp" in text
    assert "Price: $15.00" in text
    assert "In stock: no" in text


def test_format_products_filters_by_category_case_insensitively():
    text = products.format_products(CATALOG, "Electronics")
    assert "Wireless Mouse" in text and "Desk Lamp" not in text


def test_format_products_empty_cases():
    assert products.format_products(CATALOG, "toys") == "No products found in category 'toys'."
    assert products.format_products([]) == "The catalog is empty."


def test_products_url_from_env(monkeypatch):
    monkeypatch.setenv("GO_SERVER_URL", "http://catalog:8080/")
    assert products.products_url() == "http://catalog:8080/api/products"
    monkeypatch.delenv("GO_SERVER_URL")
    assert products.products_url() == "http://localhost:3000/api/products"


def test_list_products_tool(mock_http):
    routes, seen = mock_http
    routes["http://localhost:3000/api/products"] = httpx.Response(200, json=CATALOG)
    text = run(products.list_products("home"))
    assert "Desk Lamp" in text and "Wireless Mouse" not in text
    assert len(seen) == 1


@pytest.mark.parametrize("response", [httpx.Response(500), httpx.Response(200, text="not json")])
def test_list_products_unreachable(mock_http, response):
    routes, _ = mock_http
    routes["http://localhost:3000/api/products"] = response
    assert run(products.list_products()) == "Unable to reach the product catalog."


# --- Weather -------------------------------------------------------------------------------

NWS = weather.NWS_API_BASE


def test_alerts(mock_http):
    routes, seen = mock_http
    alert = {"properties": {"event": "Flood Warning", "areaDesc": "Napa", "severity": "Severe"}}
    routes[f"{NWS}/alerts/active/area/CA"] = httpx.Response(200, json={"features": [alert]})
    text = run(weather.get_alerts("ca"))
    assert "Event: Flood Warning" in text and "Area: Napa" in text
    assert "Instructions: None given" in text
    assert seen[0].headers["User-Agent"] == weather.USER_AGENT


def test_no_alerts_and_failure(mock_http):
    routes, _ = mock_http
    routes[f"{NWS}/alerts/active/area/NY"] = httpx.Response(200, json={"features": []})
    assert run(weather.get_alerts("NY")) == "No active alerts for NY."
    assert run(weather.get_alerts("TX")) == "Unable to fetch alerts."  # 404


def test_forecast_follows_points_link_and_keeps_five_periods(mock_http):
    routes, _ = mock_http
    forecast_url = f"{NWS}/gridpoints/MTR/85,105/forecast"
    routes[f"{NWS}/points/37.7,-122.4"] = httpx.Response(
        200, json={"properties": {"forecast": forecast_url}}
    )
    period = {
        "temperature": 60,
        "temperatureUnit": "F",
        "windSpeed": "5 mph",
        "windDirection": "W",
        "detailedForecast": "Sunny.",
    }
    periods = [{**period, "name": f"Period {i}"} for i in range(7)]
    routes[forecast_url] = httpx.Response(200, json={"properties": {"periods": periods}})
    text = run(weather.get_forecast(37.7, -122.4))
    assert "Period 4:" in text and "Period 5:" not in text
    assert "Temperature: 60°F" in text


def test_forecast_failures(mock_http):
    routes, _ = mock_http
    assert run(weather.get_forecast(0, 0)).startswith("Unable to fetch forecast data")
    routes[f"{NWS}/points/1.0,2.0"] = httpx.Response(
        200, json={"properties": {"forecast": f"{NWS}/missing"}}
    )
    assert run(weather.get_forecast(1.0, 2.0)) == "Unable to fetch the detailed forecast."
