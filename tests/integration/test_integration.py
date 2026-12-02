import asyncio
import json
from datetime import timedelta

import httpx

from app.bootstrap import build_service
from app.config import Settings
from app.domain.models import RouteRequest
from app.infrastructure.demo import now


def encode(points):
    output = ""
    previous = [0, 0]
    for point in points:
        for index, number in enumerate(point):
            value = round(number * 1e5)
            delta = value - previous[index]
            previous[index] = value
            value = ~(delta << 1) if delta < 0 else delta << 1
            while value >= 32:
                output += chr((32 | (value & 31)) + 63)
                value >>= 5
            output += chr(value + 63)
    return output


def test_google_steps_join_city_sides_and_weather_without_persistence(tmp_path):
    geometry = tmp_path / "geobase.json"
    features = [
        {
            "type": "Feature",
            "properties": {"COTE_RUE_ID": side, "ID_TRC": 100, "TYPE_F": "Rue", "NOM_VOIE": "Test"},
            "geometry": {
                "type": "LineString",
                "coordinates": [[-73.60004, 45.5], [-73.60004, 45.51]],
            },
        }
        for side in [1, 2]
    ]
    geometry.write_text(json.dumps({"type": "FeatureCollection", "features": features}))
    original = geometry.read_bytes()
    points = [(45.5, -73.6), (45.505, -73.6), (45.51, -73.6)]
    encoded = encode(points)
    calls = []

    def handler(request):
        calls.append(request.url.host)
        if request.url.host == "routes.googleapis.com":
            assert "routes.legs.steps.navigationInstruction" in request.headers["X-Goog-FieldMask"]
            steps = [
                {
                    "polyline": {"encodedPolyline": encode(points[i : i + 2])},
                    "distanceMeters": 550,
                    "staticDuration": "60s",
                    "navigationInstruction": {
                        "instructions": "Continue on Rue Test",
                        "maneuver": "STRAIGHT",
                    },
                }
                for i in [0, 1]
            ]
            route = {
                "duration": "130s",
                "distanceMeters": 1100,
                "polyline": {"encodedPolyline": encoded},
                "legs": [{"steps": steps}],
            }
            return httpx.Response(
                200, json={"routes": [route, route]}
            )  # Duplicate must be removed.
        if request.url.host == "api.weather.gc.ca":
            return httpx.Response(
                200,
                json={
                    "features": [
                        {
                            "geometry": {"coordinates": [-73.6, 45.5]},
                            "properties": {
                                "LOCAL_DATE": (now() - timedelta(days=1)).isoformat(),
                                "STATION_NAME": "Test station",
                                "SNOW_ON_GROUND": 8,
                                "TOTAL_SNOW": 0,
                                "MIN_TEMPERATURE": -5,
                                "MAX_TEMPERATURE": 1,
                                "TOTAL_RAIN": 0,
                            },
                        }
                    ]
                },
            )
        if request.url.host == "raw.githubusercontent.com":
            assert request.method == "GET"
            assert request.url.path.endswith("/data/planif-neige.json")
            return httpx.Response(
                200,
                json={
                    "generated_at": now().isoformat(),
                    "planifications": [
                        {
                            "cote_rue_id": side,
                            "etat_deneig": 2,
                            "date_maj": now().isoformat(),
                            "date_deb_planif": (now() + timedelta(hours=3)).isoformat(),
                        }
                        for side in [1, 2]
                    ],
                },
            )
        raise AssertionError("Unexpected provider")

    async def scenario():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            settings = Settings(
                app_mode="live", google_routes_api_key="fake", geobase_path=geometry
            )
            service = build_service(settings, client)
            request = RouteRequest(
                start={"latitude": 45.5, "longitude": -73.6},
                destination={"latitude": 45.51, "longitude": -73.6},
            )
            response = await service.routes(request)
            assert response.returned_route_count == 1
            assert any("not guaranteed" in warning for warning in response.warnings)
            route = response.routes[0]
            assert len(route.steps) == 2
            assert route.steps[0].instruction == "Continue on Rue Test"
            assert route.streets[0].name == "Rue Test"
            assert route.streets[0].cote_rue_ids == ["1", "2"]
            assert route.mean_station_snow_depth_cm == 8
            assert route.next_planned_removal_at is not None
            assert route.snow_on_road_cm is None
            assert route.recommended is False
            assert route.data_coverage == 1
            assert response.home_weather.current_temperature_c is None
            await service.routes(request)
            assert calls.count("raw.githubusercontent.com") == 1
            assert calls.count("api.weather.gc.ca") == 1
            service.source.removal.state["generated_at"] -= timedelta(days=1)
            stale = await service.routes(request)
            assert stale.routes[0].snow_score is None
            assert stale.routes[0].data_coverage == 0
            assert all(s.removal_status == "unknown" for s in stale.routes[0].segments)
            assert any("stale" in warning for warning in stale.warnings)

    asyncio.run(scenario())
    assert list(tmp_path.iterdir()) == [geometry]
    assert geometry.read_bytes() == original
