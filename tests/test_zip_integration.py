"""
Integration tests for SnowHeightTracker Data Logic.

Verify that route analysis, ice-condition scoring,
and route comparison work together.
"""

from app.data_logic.analysis import analyze_route
from app.data_logic.scoring import calculate_route_score
from app.data_logic.compare_routes import compare_routes


def test_analyze_score_and_compare_routes():
    """
    Verify the complete Data Logic workflow using
    two routes with demonstration ice-risk values.
    """

    demo_routes = [
        {
            "id": "A",
            "distance_m": 6400,
            "duration_seconds": 1080,
            "segments": [
                {"id": "A-1", "ice_risk": "Low"},
                {"id": "A-2", "ice_risk": "Medium"}
            ]
        },
        {
            "id": "B",
            "distance_m": 5900,
            "duration_seconds": 900,
            "segments": [
                {"id": "B-1", "ice_risk": "High"},
                {"id": "B-2", "ice_risk": "Medium"}
            ]
        }
    ]

    scored_routes = []

    for route_data in demo_routes:
        # Validate and analyze the route's segments.
        analysis = analyze_route(route_data)

        assert analysis is not None

        # Calculate the average estimated ice score.
        score = calculate_route_score(analysis["segments"])

        # Prepare the information needed for comparison.
        scored_routes.append({
            "route_id": analysis["route_id"],
            "score": score,
            "duration_min": route_data["duration_seconds"] / 60
        })

    # Rank routes by score, using duration as a tiebreaker.
    ranked_routes = compare_routes(scored_routes)

    assert ranked_routes is not None
    assert ranked_routes[0]["route_id"] == "A"
    assert ranked_routes[0]["score"] == 75
    assert ranked_routes[1]["route_id"] == "B"
    assert ranked_routes[1]["score"] == 25
