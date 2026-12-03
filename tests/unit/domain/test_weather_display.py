from datetime import timedelta

import pytest

from app.application.sources import LiveRouteSource
from app.domain.analysis import ice_risk
from app.domain.clock import now
from app.domain.models import Coordinate, WeatherObservation
from app.domain.weather import nearest_observation

POINT = Coordinate(latitude=45.5, longitude=-73.6)


def observation(**values):
    return WeatherObservation(
        station="Test station",
        coordinate=POINT,
        observed_at=now() - timedelta(hours=1),
        source="Test weather API",
        **values,
    )


@pytest.mark.parametrize(
    "depth,expected,label,defaulted",
    [
        (None, 0.0, "No snow", True),
        (0, 0.0, "No snow", False),
        (7.5, 7.5, "Snow reported", False),
    ],
)
def test_weather_returns_display_default_without_changing_measurements(
    depth, expected, label, defaulted
):
    measured = observation(
        snow_depth_cm=depth, min_temp_c=-4, max_temp_c=-1, rain_mm=0, snowfall_cm=0
    )
    response = LiveRouteSource(None, None, None).home_weather(POINT, [measured])
    data = response.model_dump(mode="json")
    assert data["snow_accumulation_cm"] == expected
    assert data["snow_condition"] == label
    assert data["snow_accumulation_defaulted"] is defaulted
    assert data["observation"]["snow_depth_cm"] == depth


def test_empty_weather_returns_no_snow_but_unknown_ice_without_a_fake_station():
    response = LiveRouteSource(None, None, None).home_weather(POINT, [])
    assert response.observation is None
    assert response.snow_accumulation_cm == 0
    assert response.snow_condition == "No snow"
    assert response.snow_accumulation_defaulted
    assert response.ice_risk == "Unknown"


@pytest.mark.parametrize(
    "minimum,maximum,rain,snow,expected",
    [
        (-4, 2, None, None, "High"),
        (-4, -1, 1, None, "High"),
        (-4, -1, None, 2, "Moderate"),
        (-4, -1, None, None, "Unknown"),
        (2, 5, None, None, "Low"),
        (None, 5, 1, None, "Unknown"),
    ],
)
def test_ice_uses_weather_evidence_independently_of_snow_display(
    minimum, maximum, rain, snow, expected
):
    measured = observation(min_temp_c=minimum, max_temp_c=maximum, rain_mm=rain, snow_depth_cm=snow)
    assert ice_risk(measured) == expected


def test_newest_temperature_only_record_is_used_for_ice_not_discarded():
    old = observation(snow_depth_cm=10, min_temp_c=-4, max_temp_c=-1)
    old.observed_at -= timedelta(hours=1)
    new = observation(min_temp_c=-4, max_temp_c=2)
    assert nearest_observation(POINT, [old, new]) is new
    response = LiveRouteSource(None, None, None).home_weather(POINT, [old, new])
    assert response.ice_risk == "High"
    assert response.snow_accumulation_cm == 0
    assert response.snow_accumulation_defaulted


def test_empty_and_distant_records_do_not_supply_weather():
    empty = observation()
    distant = observation(min_temp_c=-4, max_temp_c=2)
    distant.coordinate = Coordinate(latitude=46.5, longitude=-73.6)
    assert nearest_observation(POINT, [empty, distant]) is None
