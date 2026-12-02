"""Bridge the ZIP's standalone data logic to the existing server contract."""

from .data_logic.analysis import analyze_route
from .data_logic.compare_routes import compare_routes
from .data_logic.route_parser import parse_route
from .data_logic.scoring import calculate_route_score
from .errors import ProviderError

# Loading completion is only a vocabulary translation, not proof of clear lanes.
REMOVAL = {
    "done": "cleared",
    "pending": "to_be_rescheduled",
    "clear_between": "unknown",
}
ICE = {"Moderate": "Medium", "Unknown": None}


def apply_data_logic(route):
    payload = {
        "id": route.id,
        "distance_m": route.distance_m,
        "duration_seconds": route.duration_seconds,
        "segments": [
            {
                "id": segment.id,
                "street_name": segment.street_name,
                # Zero-length navigation steps have no measurable segment length.
                "distance_m": segment.distance_m or None,
                "removal_status": REMOVAL.get(segment.removal_status, segment.removal_status),
                "station_snow_depth_cm": segment.station_snow_depth_cm,
                "ice_risk": ICE.get(segment.ice_risk, segment.ice_risk),
                "removal_updated_at": (
                    segment.removal_updated_at.isoformat() if segment.removal_updated_at else None
                ),
            }
            for segment in route.segments
        ],
    }
    parsed = parse_route(payload)
    analysis = analyze_route(payload)
    if parsed is None or analysis is None:
        raise ProviderError("Route conditions failed data-logic validation.")
    route.distance_km = round(parsed.distance_km, 2)
    for segment, analyzed in zip(route.segments, analysis["segments"]):
        segment.removal_data_recent = analyzed["removal_data_recent"]
    # Preserve the ZIP's arithmetic mean over segments with known ice risk.
    measurable = [
        analyzed
        for segment, analyzed in zip(route.segments, analysis["segments"])
        if segment.distance_m > 0
    ]
    route.ice_condition_score = calculate_route_score(measurable)
    total = sum(segment.distance_m for segment in route.segments)
    known = sum(segment.distance_m for segment in route.segments if segment.ice_risk != "Unknown")
    route.ice_data_coverage = round(known / total, 3) if total else 0


def rank_routes(routes):
    ranked = (
        compare_routes(
            [
                {
                    "route_id": route.id,
                    "score": route.ice_condition_score,
                    "duration_min": route.duration_seconds / 60,
                }
                for route in routes
            ]
        )
        or []
    )
    ranks = {row["route_id"]: index for index, row in enumerate(ranked, 1)}
    for route in routes:
        route.ice_condition_rank = ranks.get(route.id)
        route.recommended = False
    # Keep the server's evidence threshold for recommendations. A partial-data
    # score can be displayed but must not make an unknown route look preferable.
    if len(routes) > 1 and all(
        route.snow_score is not None and route.ice_data_coverage >= 0.9 for route in routes
    ):
        next(route for route in routes if route.ice_condition_rank == 1).recommended = True
        return True
    return False
