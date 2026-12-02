import asyncio
import json
from datetime import timedelta

import httpx
import pytest
from shapely.geometry import Point

from app.bootstrap import build_service
from app.config import Settings
from app.domain.errors import ProviderError
from app.domain.geometry import decode_polyline, project, route_chunks
from app.domain.models import Coordinate, RouteRequest
from app.domain.weather import nearest_observation
from app.infrastructure.demo import now, weather
from app.infrastructure.providers.google import GoogleProvider
from app.infrastructure.providers.removal import RemovalProvider
from app.infrastructure.providers.weather import WeatherProvider


def run(coro):
    return asyncio.run(coro)


def test_polyline_and_curved_segment_lengths():
    coords = decode_polyline("_p~iF~ps|U_ulLnnqC_mqNvxq`@")
    assert coords[0].latitude == 38.5
    assert coords[-1].longitude == -126.453
    with pytest.raises(ValueError):
        decode_polyline("____")
    local = [
        Coordinate(latitude=45.5, longitude=-73.6),
        Coordinate(latitude=45.51, longitude=-73.6),
        Coordinate(latitude=45.51, longitude=-73.59),
    ]
    chunks = list(route_chunks(local))
    assert chunks[0][0][0].latitude == pytest.approx(45.5)
    assert chunks[-1][0][-1].longitude == pytest.approx(-73.59)
    assert sum(c[1] for c in chunks) > 1800


def test_geomet_nulls_and_station_recency():
    async def scenario():
        date = (now() - timedelta(days=1)).strftime("%Y-%m-%d 00:00:00")
        payload = {
            "features": [
                {
                    "geometry": {"coordinates": [-73.6, 45.5]},
                    "properties": {
                        "STATION_NAME": "Montréal",
                        "LOCAL_DATE": date,
                        "SNOW_ON_GROUND": 7,
                        "TOTAL_SNOW": 0,
                        "MIN_TEMPERATURE": -2,
                        "MAX_TEMPERATURE": 2,
                        "TOTAL_RAIN": 0,
                    },
                }
            ]
        }
        calls = []

        def handler(req):
            calls.append(req)
            return httpx.Response(200, json=payload)

        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            p = WeatherProvider(Settings(), client)
            obs = await p.observations()
            assert obs[0].snow_depth_cm == 7
            assert obs[0].mean_temp_c is None
            assert obs[0].observed_at.tzinfo is not None
            await p.observations()
            assert len(calls) == 1
            assert (
                nearest_observation(Coordinate(latitude=45.5, longitude=-73.6), obs).station
                == "Montréal"
            )
            assert nearest_observation(Coordinate(latitude=46.5, longitude=-73.6), obs) is None

    run(scenario())


def test_latest_usable_weather_record_wins():
    c = Coordinate(latitude=45.5, longitude=-73.6)
    old = weather(c)
    old.observed_at = now() - timedelta(days=1)
    new = old.model_copy(update={"snow_depth_cm": 2, "observed_at": now()})
    null = old.model_copy(update={"snow_depth_cm": None, "observed_at": now() + timedelta(hours=1)})
    assert nearest_observation(c, [old, new, null]).snow_depth_cm == 2


def test_google_request_and_response(trip):
    async def scenario():
        # Encoded two-point Montréal route created with the standard encoded-polyline algorithm.
        def encode(points):
            out = ""
            last = [0, 0]
            for p in points:
                for i, n in enumerate(p):
                    value = round(n * 1e5)
                    d = value - last[i]
                    last[i] = value
                    v = ~(d << 1) if d < 0 else d << 1
                    while v >= 32:
                        out += chr((32 | (v & 31)) + 63)
                        v >>= 5
                    out += chr(v + 63)
            return out

        def handler(req):
            body = json.loads(req.content)
            assert body["computeAlternativeRoutes"] is True
            assert body["origin"]["location"]["latLng"]["latitude"] == trip["origin"]["latitude"]
            assert req.headers["X-Goog-Api-Key"] == "test-key"
            return httpx.Response(
                200,
                json={
                    "routes": [
                        {
                            "duration": "1000s",
                            "distanceMeters": 3000,
                            "description": "Test route",
                            "polyline": {
                                "encodedPolyline": encode(
                                    [(45.4906, -73.5814), (45.5048, -73.6138)]
                                )
                            },
                        }
                    ]
                },
            )

        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            result = await GoogleProvider(
                Settings(google_routes_api_key="test-key"), client
            ).routes(RouteRequest(**trip))
            assert len(result) == 1 and result[0]["duration_seconds"] == 1000

    run(scenario())


def test_github_throttle_in_memory_even_after_failure(tmp_path):
    async def scenario():
        calls = []

        def handler(req):
            calls.append(req)
            return httpx.Response(403)

        s = Settings(geobase_path=tmp_path / "missing")
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            p = RemovalProvider(s, client)
            assert await p.refresh() is not None
            p2 = p
            assert await p2.refresh() is not None
            assert len(calls) == 1

    run(scenario())


def test_side_matching_missing_side_and_stale_snapshot(tmp_path):
    path = tmp_path / "geo.json"

    def f(side):
        return {
            "type": "Feature",
            "geometry": {"type": "LineString", "coordinates": [[-73.6, 45.5], [-73.6, 45.51]]},
            "properties": {"COTE_RUE_ID": side, "ID_TRC": 1},
        }

    path.write_text(json.dumps({"type": "FeatureCollection", "features": [f(1), f(2)]}))

    async def scenario():
        async with httpx.AsyncClient() as client:
            p = RemovalProvider(Settings(geobase_path=path), client)
            p.state["fetched_at"] = now()
            p.state["generated_at"] = now()
            p.state["rows"] = {"1": {"status": 1, "updated_at": now().isoformat()}}
            point = Point(project(Coordinate(latitude=45.505, longitude=-73.6)))
            assert p.match(point)[0] == "unknown"
            p.state["rows"]["2"] = {"status": 2, "updated_at": now().isoformat()}
            assert p.match(point)[0] == "planned"
            p.state["generated_at"] = now() - timedelta(hours=2)
            assert p.match(point)[0] == "unknown"

    run(scenario())


def test_live_outage_results_have_no_recommendation(trip, tmp_path):
    async def scenario():
        def handler(req):
            return httpx.Response(503)

        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            service = build_service(
                Settings(app_mode="live", geobase_path=tmp_path / "missing"), client
            )

            async def fake_routes(req):
                return [
                    {
                        "coordinates": [req.origin, req.destination],
                        "distance_m": 3000,
                        "duration_seconds": 1000,
                        "summary": "Test",
                    }
                ]

            service.source.routing.routes = fake_routes
            result = await service.routes(RouteRequest(**trip))
            assert result.mode == "live"
            assert result.routes[0].snow_score is None
            assert result.routes[0].recommended is False
            assert result.routes[0].data_coverage == 0
            assert any("unavailable" in w for w in result.warnings)

    run(scenario())


def test_malformed_google_data_is_a_provider_error(trip):
    async def scenario():
        async with httpx.AsyncClient(
            transport=httpx.MockTransport(
                lambda req: httpx.Response(200, json={"routes": [{"duration": "not-a-duration"}]})
            )
        ) as client:
            with pytest.raises(ProviderError, match="unreadable"):
                await GoogleProvider(Settings(google_routes_api_key="key"), client).routes(
                    RouteRequest(**trip)
                )

    run(scenario())
