"""Build analyzed route models from provider geometry and segment conditions."""

from pydantic import ValidationError

from app.domain.analysis import analyze_route, exposure, ice_risk, validate_route
from app.domain.errors import ProviderError
from app.domain.geometry import meters, route_chunks, unproject
from app.domain.models import RouteStep, Segment

from .ports import RouteSource


class RouteAssembler:
    def __init__(self, source: RouteSource):
        self.source = source

    def assemble(self, row, i, observations):
        route_id = chr(65 + i)
        if not validate_route(
            {
                "id": route_id,
                "distance_m": row.get("distance_m"),
                "duration_seconds": row.get("duration_seconds"),
                "segments": [],
            }
        ):
            raise ProviderError("Routing provider returned invalid distance or duration.")
        segments, steps = [], []
        raw_steps = row.get("steps") or [
            {
                "coordinates": row["coordinates"],
                "distance_m": row["distance_m"],
                "static_duration_seconds": row["duration_seconds"],
                "instruction": row["summary"],
                "maneuver": None,
            }
        ]
        for step_index, raw_step in enumerate(raw_steps):
            step_id = f"{route_id}-step-{step_index + 1}"
            step = provider_model(RouteStep, id=step_id, **raw_step)
            chunks = (
                list(route_chunks(step.coordinates, step=40))
                if any(meters(step.coordinates[0], c) > 1 for c in step.coordinates[1:])
                else []
            )
            geometry_length = sum(length for _, length, _ in chunks)
            for coords, length, point in chunks:
                coordinate = unproject((point.x, point.y))
                conditions = self.source.segment_conditions(coordinate, point, i, observations)
                weather, details = conditions.weather, conditions.removal
                risk = ice_risk(weather)
                depth = weather.snow_depth_cm if weather else None
                status = details["removal_status"]
                condition = (
                    "Ice risk (estimated)"
                    if risk == "High"
                    else "Loading done"
                    if status == "done"
                    else "Snow present nearby"
                    if depth is not None and depth > 0
                    else "Unknown"
                )
                color = {
                    "Ice risk (estimated)": "#E67E22",
                    "Loading done": "#2EAD72",
                    "Snow present nearby": "#5599DD",
                    "Unknown": "#808080",
                }[condition]
                segment = provider_model(
                    Segment,
                    id=f"{route_id}-segment-{len(segments) + 1}",
                    step_id=step_id,
                    coordinates=coords,
                    distance_m=length / geometry_length * step.distance_m if geometry_length else 0,
                    station=weather.station if weather else None,
                    station_distance_km=round(meters(coordinate, weather.coordinate) / 1000, 1)
                    if weather
                    else None,
                    weather_observed_at=weather.observed_at if weather else None,
                    station_snow_depth_cm=depth,
                    recent_snowfall_cm=weather.snowfall_cm if weather else None,
                    exposure_index=exposure(depth, status, risk),
                    ice_risk=risk,
                    display_condition=condition,
                    color=color,
                    **details,
                )
                segments.append(segment)
                step.segment_ids.append(segment.id)
                if segment.street_name and segment.street_name not in step.street_names:
                    step.street_names.append(segment.street_name)
            steps.append(step)
        route = analyze_route(row, segments, i, steps)
        return route


def provider_model(model, **values):
    try:
        return model(**values)
    except ValidationError as exc:
        raise ProviderError("Provider route data failed validation before analysis.") from exc
