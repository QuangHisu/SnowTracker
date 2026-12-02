import pytest

from app.domain.models import Route
from app.infrastructure import demo


def test_api_routes_parse_with_contract(client, trip):
    response = client.post("/api/v1/routes", json=trip)
    assert response.status_code == 200
    for raw in response.json()["routes"]:
        parsed = Route.model_validate(raw)
        assert raw["distance_km"] == round(raw["distance_m"] / 1000, 2)
        assert len(parsed.segments) == len(raw["segments"])
        for actual, expected in zip(parsed.segments, raw["segments"]):
            assert actual.removal_status == expected["removal_status"]
            assert [side.model_dump(mode="json") for side in actual.street_sides] == expected[
                "street_sides"
            ]
            assert actual.removal_updated_at.isoformat() == expected["removal_updated_at"].replace(
                "Z", "+00:00"
            )
        assert raw["steps"] and raw["streets"]
        assert raw["snow_on_road_cm"] is None


@pytest.mark.parametrize(
    "field,value",
    [
        ("distance_m", -1),
        ("distance_m", True),
        ("distance_m", float("nan")),
        ("duration_seconds", 0),
        ("duration_seconds", float("inf")),
    ],
)
def test_invalid_provider_totals(client, trip, monkeypatch, field, value):
    original = demo.raw_routes

    def bad(req):
        rows = original(req)
        rows[0][field] = value
        return rows

    monkeypatch.setattr(demo, "raw_routes", bad)
    response = client.post("/api/v1/routes", json=trip)
    assert response.status_code == 503
    assert "invalid distance or duration" in response.json()["detail"]


def test_empty_segments_stay_unknown(client, trip, monkeypatch):
    original = demo.raw_routes

    def no_geometry(req):
        rows = original(req)
        for row in rows:
            row["steps"] = []
            row["coordinates"] = [row["coordinates"][0]]
        return rows

    monkeypatch.setattr(demo, "raw_routes", no_geometry)
    data = client.post("/api/v1/routes", json=trip).json()
    for route in data["routes"]:
        assert route["segments"] == []
        assert route["snow_score"] is None
        assert route["data_coverage"] == 0
        assert route["recommended"] is False


def test_weather_fetches_on_fresh_process(monkeypatch):
    import asyncio

    import httpx

    from app.config import Settings
    from app.infrastructure.providers.weather import WeatherProvider

    monkeypatch.setattr("app.infrastructure.providers.weather.time.monotonic", lambda: 10.0)
    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(200, json={"features": []})

    async def check():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            provider = WeatherProvider(Settings(), client)
            await provider.observations()
            await provider.observations()

    asyncio.run(check())
    assert len(calls) == 1
