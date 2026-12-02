
"""
Unit tests for the SnowHeightTracker route comparison module.

These tests verify that routes are correctly ranked
by estimated ice-condition scores and travel duration.
"""

from app.data_logic.compare_routes import compare_routes


def test_compare_routes_by_score():
    """Verify that routes with higher scores are ranked first."""

    routes = [
        {"route_id": "A", "score": 75, "duration_min": 18},
        {"route_id": "B", "score": 50, "duration_min": 15},
        {"route_id": "C", "score": 100, "duration_min": 22}
    ]

    result = compare_routes(routes)

    # Expected ranking: C (100), A (75), B (50).
    assert [route["route_id"] for route in result] == ["C", "A", "B"]


def test_compare_routes_by_duration():
    """Verify that shorter routes win when scores are equal."""

    routes = [
        {"route_id": "A", "score": 80, "duration_min": 20},
        {"route_id": "B", "score": 80, "duration_min": 15}
    ]

    result = compare_routes(routes)

    # Route B is faster and has the same score as Route A.
    assert [route["route_id"] for route in result] == ["B", "A"]


def test_compare_routes_missing_score():
    """Verify that routes without scores are excluded from ranking."""

    routes = [
        {"route_id": "A", "score": None, "duration_min": 18},
        {"route_id": "B", "score": 75, "duration_min": 20}
    ]

    result = compare_routes(routes)

    # Only Route B has sufficient information for ranking.
    assert len(result) == 1
    assert result[0]["route_id"] == "B"


def test_compare_routes_no_scores():
    """Verify that no ranking is produced without valid scores."""

    routes = [
        {"route_id": "A", "score": None, "duration_min": 18}
    ]

    assert compare_routes(routes) is None
    assert compare_routes([]) is None


def test_compare_routes_invalid_input():
    """Verify that invalid route structures are rejected."""

    assert compare_routes(None) is None
    assert compare_routes("routes") is None

    routes = [
        {"route_id": "A", "score": 150, "duration_min": 18}
    ]

    # Scores outside the accepted 0-100 range are invalid.
    assert compare_routes(routes) is None


def test_compare_routes_invalid_duration():
    """Verify that routes with invalid durations are rejected."""

    routes = [
        {"route_id": "A", "score": 75, "duration_min": -10}
    ]

    assert compare_routes(routes) is None
