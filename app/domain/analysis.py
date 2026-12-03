"""Validate, score and compare routes using the server's shared API models."""

import math
from datetime import datetime
from typing import get_args

from pydantic import ValidationError

from .clock import now
from .errors import ProviderError
from .ice_scoring import apply_data_logic
from .models import (
    Comparison,
    Removal,
    Route,
    Segment,
    Street,
    WeatherObservation,
    nonnegative_number,
    positive_number,
)

REMOVAL_LABELS = {
    "done": "Loading done",
    "snowy": "Not loaded",
    "planned": "Loading planned",
    "rescheduled": "Rescheduled",
    "pending": "Pending",
    "in_progress": "Loading underway",
    "clear_between": "Between loadings",
    "unknown": "Unknown",
}
FACTORS = {
    "done": 0.35,
    "clear_between": 0.45,
    "in_progress": 0.8,
    "snowy": 1,
    "planned": 1,
    "rescheduled": 1,
    "pending": 1,
}


def ice_risk(w: WeatherObservation | None):
    if w is None or w.min_temp_c is None or w.max_temp_c is None:
        return "Unknown"
    if w.min_temp_c <= 0 and (w.rain_mm or 0) > 0:
        return "High"
    if w.min_temp_c < 0 < w.max_temp_c:
        return "High"
    if w.min_temp_c <= 0 and (w.snow_depth_cm or w.snowfall_cm or 0) > 0:
        return "Moderate"
    if w.min_temp_c <= 0 and any(
        value is None for value in (w.rain_mm, w.snow_depth_cm, w.snowfall_cm)
    ):
        # A UI default of zero snow is not evidence of dry, ice-free conditions.
        return "Unknown"
    return "Low"


def exposure(depth: float | None, removal: str, ice: str):
    # Educational index, NOT centimeters of snow on pavement or a safety probability.
    if depth is None or removal not in FACTORS or ice == "Unknown":
        return None
    return round(
        min(
            100, max(0, depth) * 4 * FACTORS[removal] + {"Low": 0, "Moderate": 12, "High": 25}[ice]
        ),
        1,
    )


def summarize(raw, segments: list[Segment], index: int) -> Route:
    route_data = dict(
        raw, id=chr(65 + index), segments=[s.model_dump(mode="json") for s in segments]
    )
    if not validate_route(route_data):
        raise ProviderError("Routing provider returned invalid distance or duration.")
    for segment in route_data["segments"]:
        if not validate_segment_distance(segment["distance_m"]) or segment["distance_m"] is None:
            raise ProviderError("Route segment distance is missing or invalid.")
        if not validate_removal_status(segment["removal_status"]):
            raise ProviderError("Route segment removal status is invalid.")
        for field in ("removal_updated_at", "planned_at", "weather_observed_at"):
            if segment[field] is not None and not validate_timestamp(segment[field]):
                raise ProviderError("Route segment timestamp is invalid.")
    total = sum(s.distance_m for s in segments)
    known = sum(s.distance_m for s in segments if s.exposure_index is not None)
    coverage = known / total if total else 0

    def avg(field):
        values = [
            (getattr(s, field), s.distance_m)
            for s in segments
            if getattr(s, field) is not None and s.distance_m > 0
        ]
        return (
            round(sum(v * d for v, d in values) / sum(d for _, d in values), 1) if values else None
        )

    # Require >=90% known length. Missing data must never win the ranking.
    score = avg("exposure_index") if coverage >= 0.9 else None
    ranks = {"Unknown": -1, "Low": 0, "Moderate": 1, "High": 2}
    risk = max((s.ice_risk for s in segments), key=lambda x: ranks[x], default="Unknown")
    if any(s.ice_risk == "Unknown" for s in segments):
        risk = "Unknown"
    statuses = set(s.removal_status for s in segments)
    summary = (
        REMOVAL_LABELS[next(iter(statuses))]
        if len(statuses) == 1
        else "Mixed / partial"
        if "unknown" in statuses
        else "Mixed loading status"
    )
    condition = (
        "Data limited"
        if score is None
        else "Lower exposure"
        if score < 25
        else "Moderate exposure"
        if score < 50
        else "Higher exposure"
    )
    try:
        return Route(
            id=chr(65 + index),
            label=chr(65 + index),
            summary=raw["summary"],
            distance_m=raw["distance_m"],
            duration_seconds=raw["duration_seconds"],
            distance_km=round(raw["distance_m"] / 1000, 2),
            duration_minutes=math.ceil(raw["duration_seconds"] / 60),
            coordinates=raw["coordinates"],
            segments=segments,
            snow_score=score,
            mean_station_snow_depth_cm=avg("station_snow_depth_cm"),
            mean_recent_snowfall_cm=avg("recent_snowfall_cm"),
            ice_risk=risk,
            removal_summary=summary,
            data_coverage=round(coverage, 3),
            condition=condition,
        )
    except ValidationError as exc:
        raise ProviderError("Provider route data failed validation before analysis.") from exc


def validate_distance(distance_m):
    try:
        positive_number(distance_m)
        return True
    except (ValueError, OverflowError):
        return False


def validate_duration(duration_seconds):
    return validate_distance(duration_seconds)


def validate_segments(segments):
    if not isinstance(segments, list):
        return False
    for segment in segments:
        if not isinstance(segment, dict):
            return False
        segment_id = segment.get("id")
        if not isinstance(segment_id, str):
            return False
        if not segment_id.strip():
            return False
    return True


def validate_removal_status(status):
    return isinstance(status, str) and status in get_args(Removal)


def validate_timestamp(timestamp):
    if not isinstance(timestamp, str):
        return False
    try:
        parsed_date = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
        return parsed_date.tzinfo is not None
    except ValueError:
        return False


def validate_route(route):
    if not isinstance(route, dict):
        return False
    route_id = route.get("id")
    if not isinstance(route_id, str) or not route_id.strip():
        return False
    if not validate_distance(route.get("distance_m")):
        return False
    if not validate_duration(route.get("duration_seconds")):
        return False
    if not validate_segments(route.get("segments")):
        return False
    return True


def validate_segment_distance(distance_m):
    # Structural validation can accept missing lengths; scoring requires measured lengths.
    if distance_m is None:
        return True
    try:
        nonnegative_number(distance_m)
        return True
    except (ValueError, OverflowError):
        return False


def analyze_route(raw, segments, index, steps):
    route = summarize(raw, segments, index)
    apply_data_logic(route)
    route.steps = steps
    route.streets = build_streets(segments, route.id)
    route.next_planned_removal_at = min(
        (s.planned_at for s in segments if s.planned_at and s.planned_at > now()), default=None
    )
    route.oldest_weather_observation_at = min(
        (s.weather_observed_at for s in segments if s.weather_observed_at), default=None
    )
    route.oldest_removal_update_at = min(
        (side.updated_at for s in segments for side in s.street_sides if side.updated_at),
        default=None,
    )
    for segment in segments:
        route.condition_distance_m[segment.display_condition] = (
            route.condition_distance_m.get(segment.display_condition, 0) + segment.distance_m
        )
    route.condition_distance_m = {k: round(v, 1) for k, v in route.condition_distance_m.items()}
    return route


def build_streets(segments, route_id):
    groups = []
    for segment in segments:
        key = (segment.road_segment_id, segment.street_name)
        # Unknown portions stay separate; repeated streets retain traversal order.
        if not groups or key[0] is None or groups[-1][0] != key:
            groups.append((key, []))
        groups[-1][1].append(segment)
    result = []
    for index, ((road_id, name), group) in enumerate(groups):
        statuses = {s.removal_status for s in group}
        known = [s for s in group if s.station_snow_depth_cm is not None and s.distance_m > 0]
        result.append(
            Street(
                id=f"{route_id}-street-{index + 1}",
                name=name,
                road_segment_id=road_id,
                cote_rue_ids=sorted({side.cote_rue_id for s in group for side in s.street_sides}),
                segment_ids=[s.id for s in group],
                distance_m=round(sum(s.distance_m for s in group), 1),
                removal_status=next(iter(statuses)) if len(statuses) == 1 else "mixed",
                mean_station_snow_depth_cm=round(
                    sum(s.station_snow_depth_cm * s.distance_m for s in known)
                    / sum(s.distance_m for s in known),
                    1,
                )
                if known
                else None,
            )
        )
    return result


def compare(routes):
    result = []
    for baseline in routes:
        for candidate in routes:
            if candidate.id == baseline.id:
                continue

            def delta(field):
                a, b = getattr(candidate, field), getattr(baseline, field)
                return round(a - b, 1) if a is not None and b is not None else None

            score = delta("snow_score")
            result.append(
                Comparison(
                    baseline_route_id=baseline.id,
                    candidate_route_id=candidate.id,
                    duration_difference_seconds=candidate.duration_seconds
                    - baseline.duration_seconds,
                    distance_difference_m=candidate.distance_m - baseline.distance_m,
                    station_snow_depth_difference_cm=delta("mean_station_snow_depth_cm"),
                    exposure_difference=score,
                    assessment="Insufficient data"
                    if score is None
                    else "Lower estimated exposure"
                    if score < 0
                    else "Higher estimated exposure"
                    if score > 0
                    else "Same estimated exposure",
                )
            )
    return result
