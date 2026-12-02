"""
Route comparison for SnowHeightTracker.

This module compares navigation routes using their
estimated ice-condition scores and travel durations.

Higher scores indicate more favorable estimated conditions.
Travel duration is used as a secondary comparison criterion.
"""


def compare_routes(routes):
    """
    Rank routes by estimated ice-condition score.

    Routes with higher scores are ranked first.
    When scores are equal, shorter travel durations
    are preferred.

    Args:
        routes: List of route dictionaries containing
                route_id, score, and duration_min.

    Returns:
        list: Routes sorted by score and duration.
        None: If the input is invalid or no scored
              routes are available.
    """

    # Verify that routes are provided as a list.
    if not isinstance(routes, list):
        return None

    valid_routes = []

    for route in routes:

        # Every route must be represented as a dictionary.
        if not isinstance(route, dict):
            return None

        route_id = route.get("route_id")
        score = route.get("score")
        duration = route.get("duration_min")

        # Validate the route identifier.
        if not isinstance(route_id, str) or not route_id.strip():
            return None

        # Reject invalid or missing travel durations.
        if not isinstance(duration, (int, float)):
            return None

        if isinstance(duration, bool) or not 0 < duration < float("inf"):
            return None

        # Routes without scores cannot be ranked.
        if score is None:
            continue

        # Reject invalid scores and scores outside 0-100.
        if not isinstance(score, (int, float)):
            return None

        if isinstance(score, bool) or not 0 <= score <= 100:
            return None

        valid_routes.append(route)

    # A comparison requires at least one scored route.
    if not valid_routes:
        return None

    # Sort by highest score, then shortest travel duration.
    return sorted(
        valid_routes,
        key=lambda route: (-route["score"], route["duration_min"])
    )
