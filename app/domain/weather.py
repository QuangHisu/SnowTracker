"""Station selection policy independent of the weather API implementation."""

from .geometry import meters
from .models import Coordinate, WeatherObservation


def nearest_observation(
    coordinate: Coordinate, observations: list[WeatherObservation]
) -> WeatherObservation | None:
    stations = {}
    for observation in observations:
        if observation.snow_depth_cm is None:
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
