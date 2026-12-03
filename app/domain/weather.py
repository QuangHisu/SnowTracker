"""Station selection policy independent of the weather API implementation."""

from .clock import now
from .geometry import meters
from .models import Coordinate, WeatherObservation


def nearest_observation(
    coordinate: Coordinate, observations: list[WeatherObservation]
) -> WeatherObservation | None:
    stations = {}
    for observation in observations:
        # Temperature/precipitation can support ice estimates without snow depth.
        if observation.observed_at > now() or all(
            getattr(observation, field) is None
            for field in (
                "snow_depth_cm",
                "snowfall_cm",
                "min_temp_c",
                "max_temp_c",
                "mean_temp_c",
                "rain_mm",
            )
        ):
            continue
        key = (
            observation.station,
            observation.coordinate.latitude,
            observation.coordinate.longitude,
        )
        if key not in stations or observation.observed_at > stations[key].observed_at:
            stations[key] = observation
    candidates = [
        observation
        for observation in stations.values()
        if meters(coordinate, observation.coordinate) <= 40000
    ]
    return (
        min(candidates, key=lambda observation: meters(coordinate, observation.coordinate))
        if candidates
        else None
    )
