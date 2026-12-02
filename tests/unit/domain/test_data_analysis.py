import json
import math
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.domain.analysis import analyze_route
from app.domain.models import Coordinate, Route, Segment
from app.infrastructure import demo

POINT = Coordinate(latitude=45.5, longitude=-73.6)


def test_original_logic_fixture_flows_through_shared_models_and_scoring():
    data = json.loads(Path("fixtures/demo_response.json").read_text())
    for original in data["routes"]:
        index = ord(original["id"]) - ord("A")
        raw = dict(original, summary="Fixture route", coordinates=[POINT, POINT])
        # The original fixture has no lengths; simulate the server's geometry enrichment.
        segments = [
            Segment(
                **dict(
                    item,
                    distance_m=original["distance_m"] / len(original["segments"]),
                    coordinates=[POINT, POINT],
                    removal_status="unknown",
                )
            )
            for item in original["segments"]
        ]
        route = analyze_route(raw, segments, index, [])
        assert isinstance(route, Route)
        assert route.segments[0] is segments[0]
        assert route.distance_km == round(original["distance_m"] / 1000, 2)
        assert route.duration_minutes == math.ceil(original["duration_seconds"] / 60)
        assert [s.id for s in route.segments] == [s["id"] for s in original["segments"]]
        assert route.snow_score is None
        assert route.data_coverage == 0


@pytest.mark.parametrize("duration,minutes", [(60, 1), (61, 2), (119, 2), (120, 2)])
def test_conversion_is_part_of_analysis(duration, minutes):
    raw = dict(summary="Test", coordinates=[POINT], distance_m=6400, duration_seconds=duration)
    route = analyze_route(raw, [], 0, [])
    assert route.distance_km == 6.4
    assert route.duration_minutes == minutes
    assert route.snow_score is None
    assert route.recommended is False


@pytest.mark.parametrize(
    "field,value",
    [
        ("id", ""),
        ("id", "   "),
        ("id", 3),
        ("distance_m", None),
        ("distance_m", -1),
        ("distance_m", True),
        ("distance_m", float("nan")),
        ("distance_m", float("inf")),
        ("distance_m", "500"),
        ("street_name", 123),
        ("removal_status", "banana"),
        ("removal_status", "cleared"),
        ("removal_updated_at", "2026-11-25T12:00:00"),
        ("removal_updated_at", 12345),
        ("removal_updated_at", "yesterday"),
        ("weather_observed_at", "2026-11-25T12:00:00"),
        ("street_sides", None),
        ("street_sides", [{"cote_rue_id": "1", "raw_status_code": True}]),
        ("street_sides", [{"cote_rue_id": "1", "updated_at": "2026-11-25T12:00:00"}]),
    ],
)
def test_invalid_segments_rejected_by_the_server_model(field, value):
    values = dict(id="s", coordinates=[POINT], distance_m=10, removal_status="unknown")
    values[field] = value
    with pytest.raises(ValidationError):
        Segment(**values)


def test_zero_distance_and_raw_side_code_are_preserved():
    segment = Segment(
        id="s",
        coordinates=[POINT],
        distance_m=0,
        removal_status="unknown",
        removal_updated_at="2026-11-25T12:00:00Z",
        street_sides=[{"cote_rue_id": "1", "raw_status_code": 0}],
    )
    assert segment.distance_m == 0
    assert segment.street_sides[0].raw_status_code == 0
    assert segment.removal_updated_at.utcoffset().total_seconds() == 0
    route = analyze_route(
        dict(
            summary="Zero length segment", coordinates=[POINT], distance_m=1200, duration_seconds=61
        ),
        [segment],
        0,
        [],
    )
    assert route.snow_score is None
    assert route.data_coverage == 0


@pytest.mark.parametrize(
    "field,value",
    [("distance_m", True), ("distance_m", -1), ("static_duration_seconds", float("nan"))],
)
def test_bad_provider_steps_return_503(client, trip, monkeypatch, field, value):
    original = demo.raw_routes

    def bad(req):
        rows = original(req)
        row = rows[0]
        row["steps"] = [
            dict(
                coordinates=row["coordinates"],
                distance_m=row["distance_m"],
                static_duration_seconds=row["duration_seconds"],
                instruction="Test",
            )
        ]
        row["steps"][0][field] = value
        return rows

    monkeypatch.setattr(demo, "raw_routes", bad)
    response = client.post("/api/v1/routes", json=trip)
    assert response.status_code == 503
    assert response.json()["detail"] == "Provider route data failed validation before analysis."


def test_bad_enriched_timestamp_returns_503(client, trip, monkeypatch):
    original = demo.weather

    def bad(coordinate):
        observation = original(coordinate)
        observation.observed_at = observation.observed_at.replace(tzinfo=None)
        return observation

    monkeypatch.setattr(demo, "weather", bad)
    response = client.post("/api/v1/routes", json=trip)
    assert response.status_code == 503
