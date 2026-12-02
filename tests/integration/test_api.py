from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


def test_demo_contract(client, trip):
    response = client.post("/api/v1/routes", json=trip)
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    data = response.json()
    assert data["returned_route_count"] == 4
    assert [r["id"] for r in data["routes"]] == ["A", "B", "C", "D"]
    assert len(data["comparisons"]) == 12
    assert [r["duration_minutes"] for r in data["routes"]] == [18, 20, 21, 26]
    assert [r["id"] for r in data["routes"] if r["recommended"]] == ["C"]
    for route in data["routes"]:
        assert route["snow_on_road_cm"] is None
        assert route["streets"] and route["steps"] and route["segments"]
        segment_ids = {s["id"] for s in route["segments"]}
        assert all(s.startswith(route["id"] + "-") for s in segment_ids)
        assert {s for step in route["steps"] for s in step["segment_ids"]} == segment_ids
        assert {s for street in route["streets"] for s in street["segment_ids"]} == segment_ids
        assert abs(sum(s["distance_m"] for s in route["segments"]) - route["distance_m"]) < 1
    comparison = next(
        c
        for c in data["comparisons"]
        if c["baseline_route_id"] == "A" and c["candidate_route_id"] == "C"
    )
    assert comparison["duration_difference_seconds"] == 180
    assert comparison["station_snow_depth_difference_cm"] == -6
    assert "DEMO" in data["warnings"][0]


def test_addresses_and_start_alias(client, trip):
    data = client.post(
        "/api/v1/routes", json={"start": "LaSalle College", "destination": "Université de Montréal"}
    ).json()
    assert data["returned_route_count"] == 4
    assert data["destination_name"] == "Université de Montréal"
    assert (
        client.post(
            "/api/v1/routes", json={"start": trip["origin"], "destination": trip["destination"]}
        ).status_code
        == 200
    )
    assert (
        client.post(
            "/api/v1/routes",
            json={"start": "Nonexistent address", "destination": "Université de Montréal"},
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/api/v1/routes", json={"start": "   ", "destination": "Université de Montréal"}
        ).status_code
        == 422
    )


def test_invalid_trip_and_auxiliary_endpoints(client, trip):
    assert client.get("/health").json()["mode"] == "demo"
    assert client.get("/openapi.json").status_code == 200
    assert client.get("/api/v1/places", params={"q": "universite"}).json()[0]["id"] == "udem"
    assert client.get("/api/v1/places", params={"q": "  "}).status_code == 422
    assert (
        client.get("/api/v1/weather", params=trip["origin"]).json()["observation"]["snow_depth_cm"]
        == 8
    )
    for destination in [
        trip["origin"],
        {"latitude": 100, "longitude": 0},
        {"latitude": 45.6066, "longitude": -73.7124},
    ]:
        assert (
            client.post("/api/v1/routes", json={**trip, "destination": destination}).status_code
            == 422
        )
    assert client.post("/api/v1/routes", json={}).status_code == 422


def test_optional_token():
    with TestClient(create_app(Settings(app_mode="demo", api_token="test-secret"))) as client:
        assert client.get("/api/v1/config").status_code == 401
        assert (
            client.get(
                "/api/v1/config", headers={"Authorization": "Bearer test-secret"}
            ).status_code
            == 200
        )


def test_missing_live_key_is_not_demo(trip, tmp_path):
    settings = Settings(
        app_mode="live", google_routes_api_key="", api_token="", geobase_path=tmp_path / "missing"
    )
    with TestClient(create_app(settings)) as client:
        response = client.post("/api/v1/routes", json=trip)
    assert response.status_code == 503
    assert "GOOGLE_ROUTES_API_KEY" in response.json()["detail"]
