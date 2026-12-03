from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.domain.clock import now
from app.domain.errors import UpstreamError
from app.domain.models import Coordinate, WeatherObservation
from app.infrastructure.providers.google import GoogleProvider
from app.infrastructure.providers.removal import RemovalProvider
from app.infrastructure.providers.weather import WeatherProvider
from app.main import create_app


@pytest.mark.parametrize(
    "case,expected_risk",
    [("empty", "Unknown"), ("outage", "Unknown"), ("temperature_only", "High")],
)
def test_live_api_snow_display_and_ice_are_independent(
    monkeypatch, tmp_path, trip, case, expected_risk
):
    async def routes(self, request):
        return [
            {
                "coordinates": [request.origin, request.destination],
                "distance_m": 3000,
                "duration_seconds": 600,
                "summary": "Test route",
            }
        ]

    async def observations(self):
        if case == "outage":
            raise UpstreamError("Weather unavailable")
        if case == "empty":
            return []
        return [
            WeatherObservation(
                station="Test station",
                coordinate=Coordinate(**trip["origin"]),
                observed_at=now() - timedelta(hours=1),
                source="Test API",
                min_temp_c=-4,
                max_temp_c=2,
                snow_depth_cm=None,
            )
        ]

    async def removal(self):
        return "Removal data unavailable."

    monkeypatch.setattr(GoogleProvider, "routes", routes)
    monkeypatch.setattr(WeatherProvider, "observations", observations)
    monkeypatch.setattr(RemovalProvider, "refresh", removal)
    settings = Settings(
        _env_file=None, app_mode="live", api_token="", geobase_path=tmp_path / "missing"
    )
    with TestClient(create_app(settings)) as client:
        response = client.post("/api/v1/routes", json=trip)
        weather_response = client.get("/api/v1/weather", params=trip["origin"])
    assert response.status_code == weather_response.status_code == 200
    data = response.json()
    route = data["routes"][0]
    assert route["segments"]
    for item in [route, *route["segments"], data["home_weather"], weather_response.json()]:
        assert item["snow_accumulation_cm"] == 0
        assert item["snow_condition"] == "No snow"
        assert item["snow_accumulation_defaulted"] is True
        assert item["ice_risk"] == expected_risk
    assert route["mean_station_snow_depth_cm"] is None
    assert route["snow_score"] is None
    assert route["recommended"] is False
    assert all(segment["snow_on_road_cm"] is None for segment in route["segments"])
