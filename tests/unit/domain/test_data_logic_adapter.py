from datetime import timedelta

import pytest

from app.domain.analysis import analyze_route
from app.domain.errors import ProviderError
from app.domain.ice_scoring import rank_routes
from app.domain.models import Coordinate, Segment
from app.infrastructure import demo

POINT = Coordinate(latitude=45.5, longitude=-73.6)


def route(risks, index=0, duration=60, depths=None):
    segments = [
        Segment(
            id=f"s-{i}",
            coordinates=[POINT],
            distance_m=100,
            removal_status="done",
            removal_updated_at=demo.now() - timedelta(hours=1),
            ice_risk=risk,
            exposure_index=10,
            station_snow_depth_cm=depths[i] if depths else 2,
        )
        for i, risk in enumerate(risks)
    ]
    return analyze_route(
        dict(summary="Test", coordinates=[POINT], distance_m=1000, duration_seconds=duration),
        segments,
        index,
        [],
    )


def test_api_uses_zip_scores_and_ranking(client, trip):
    result = client.post("/api/v1/routes", json=trip).json()
    assert [r["ice_condition_score"] for r in result["routes"]] == [0, 50, 100, 50]
    assert [r["ice_condition_rank"] for r in result["routes"]] == [4, 2, 1, 3]
    assert all(s["removal_data_recent"] for r in result["routes"] for s in r["segments"])
    assert result["routes"][2]["recommended"]


def test_mean_translation_and_freshness_preserve_server_vocabulary():
    result = route(["Low", "Moderate", "High"])
    assert result.ice_condition_score == 50
    assert result.ice_data_coverage == 1
    assert result.segments[1].ice_risk == "Moderate"
    assert result.segments[0].removal_status == "done"
    assert result.segments[0].removal_data_recent


def test_unknown_ice_remains_unscored_and_partial_data_cannot_win():
    unknown = route(["Unknown"], index=0)
    partial = route(["Low", "Unknown"], index=1)
    known = route(["Moderate"], index=2)
    assert unknown.ice_condition_score is None
    assert partial.ice_condition_score == 100
    assert partial.ice_data_coverage == 0.5
    assert not rank_routes([unknown, partial, known])
    assert unknown.ice_condition_rank is None
    assert not any(r.recommended for r in [unknown, partial, known])


def test_zip_rank_uses_highest_ice_score_then_shortest_duration():
    slow = route(["Low"], index=0, duration=120)
    fast = route(["Low"], index=1, duration=60)
    assert rank_routes([slow, fast])
    assert fast.recommended and fast.ice_condition_rank == 1
    assert not slow.recommended


@pytest.mark.parametrize("depth", [-1, float("nan"), float("inf")])
def test_zip_validation_rejects_invalid_enriched_weather(depth):
    with pytest.raises(ProviderError, match="data-logic validation"):
        route(["Low"], depths=[depth])


@pytest.mark.parametrize("age", [timedelta(days=2), timedelta(hours=-1)])
def test_old_and_future_removal_are_not_recent(age):
    result = route(["Low"])
    result.segments[0].removal_updated_at = demo.now() - age
    from app.domain.ice_scoring import apply_data_logic

    apply_data_logic(result)
    assert not result.segments[0].removal_data_recent
