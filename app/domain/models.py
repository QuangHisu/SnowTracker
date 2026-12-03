from datetime import datetime
from math import isfinite
from typing import Annotated, Literal

from pydantic import (
    AliasChoices,
    AwareDatetime,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    StrictInt,
    StringConstraints,
    computed_field,
)


def nonnegative_number(value):
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not isfinite(value)
        or value < 0
    ):
        raise ValueError("Expected a finite nonnegative number.")
    return value


def positive_number(value):
    value = nonnegative_number(value)
    if value == 0:
        raise ValueError("Expected a positive number.")
    return value


def aware_timestamp(value):
    if not isinstance(value, (str, datetime)):
        raise ValueError("Expected an ISO timestamp or datetime with timezone.")
    return value


Identifier = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
Distance = Annotated[float, BeforeValidator(nonnegative_number)]
PositiveInteger = Annotated[int, BeforeValidator(positive_number)]
Timestamp = Annotated[AwareDatetime, BeforeValidator(aware_timestamp)]


class Coordinate(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)


class Place(BaseModel):
    id: Identifier
    name: str
    address: str
    coordinate: Coordinate


Address = Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=300)]


class RouteRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    origin: Coordinate | Address = Field(validation_alias=AliasChoices("start", "origin"))
    destination: Coordinate | Address
    destination_name: str = Field(default="Destination", max_length=160)


Removal = Literal[
    "done", "snowy", "planned", "rescheduled", "pending", "in_progress", "clear_between", "unknown"
]


class WeatherObservation(BaseModel):
    station: str
    coordinate: Coordinate
    observed_at: Timestamp
    snow_depth_cm: float | None = None
    snowfall_cm: float | None = None
    mean_temp_c: float | None = None
    min_temp_c: float | None = None
    max_temp_c: float | None = None
    rain_mm: float | None = None
    source: str
    temporal_resolution: str = "daily"


class StreetSide(BaseModel):
    cote_rue_id: Identifier
    raw_status_code: StrictInt | None = None
    status: Removal = "unknown"
    updated_at: Timestamp | None = None
    planned_start: Timestamp | None = None
    planned_end: Timestamp | None = None


class Segment(BaseModel):
    id: Identifier
    step_id: str | None = None
    street_name: str | None = None
    road_segment_id: str | None = None
    street_sides: list[StreetSide] = Field(default_factory=list)
    match_distance_m: float | None = None
    coordinates: list[Coordinate]
    distance_m: Distance
    removal_status: Removal
    removal_updated_at: Timestamp | None = None
    planned_at: Timestamp | None = None
    removal_data_recent: bool = False
    station: str | None = None
    station_distance_km: float | None = None
    weather_observed_at: Timestamp | None = None
    station_snow_depth_cm: float | None = None
    recent_snowfall_cm: float | None = None
    snow_on_road_cm: float | None = None
    exposure_index: float | None = None
    ice_risk: Literal["Low", "Moderate", "High", "Unknown"] = "Unknown"
    display_condition: str = "Unknown"
    color: str = "#808080"

    @computed_field
    @property
    def snow_accumulation_cm(self) -> float:
        """Nearby snow depth for display; missing measurements default to zero."""
        return self.station_snow_depth_cm if self.station_snow_depth_cm is not None else 0.0

    @computed_field
    @property
    def snow_accumulation_defaulted(self) -> bool:
        return self.station_snow_depth_cm is None

    @computed_field
    @property
    def snow_condition(self) -> Literal["No snow", "Snow reported"]:
        return "Snow reported" if self.snow_accumulation_cm > 0 else "No snow"


class RouteStep(BaseModel):
    id: Identifier
    instruction: str
    maneuver: str | None = None
    distance_m: Distance
    static_duration_seconds: Distance
    coordinates: list[Coordinate]
    street_names: list[str] = Field(default_factory=list)
    segment_ids: list[str] = Field(default_factory=list)


class Street(BaseModel):
    id: Identifier
    name: str | None
    road_segment_id: str | None
    cote_rue_ids: list[str]
    segment_ids: list[str]
    distance_m: Distance
    removal_status: str
    mean_station_snow_depth_cm: float | None


class Route(BaseModel):
    id: Identifier
    label: str
    summary: str
    distance_m: PositiveInteger
    duration_seconds: PositiveInteger
    coordinates: list[Coordinate]
    segments: list[Segment]
    steps: list[RouteStep] = Field(default_factory=list)
    streets: list[Street] = Field(default_factory=list)
    snow_score: float | None
    mean_station_snow_depth_cm: float | None
    mean_recent_snowfall_cm: float | None
    snow_on_road_cm: float | None = None
    ice_risk: str
    ice_risk_method: str = "Experimental heuristic from daily station temperature, rain and snow; not measured road ice."
    removal_summary: str
    data_coverage: float
    condition: str
    recommended: bool = False
    ice_condition_score: float | None = None
    ice_condition_rank: int | None = None
    ice_data_coverage: float = 0
    distance_km: float = 0
    duration_minutes: int = 0
    next_planned_removal_at: Timestamp | None = None
    oldest_weather_observation_at: Timestamp | None = None
    oldest_removal_update_at: Timestamp | None = None
    condition_distance_m: dict[str, float] = Field(default_factory=dict)

    @computed_field
    @property
    def snow_accumulation_cm(self) -> float:
        """Mean nearby snow depth for display; missing measurements default to zero."""
        return (
            self.mean_station_snow_depth_cm if self.mean_station_snow_depth_cm is not None else 0.0
        )

    @computed_field
    @property
    def snow_accumulation_defaulted(self) -> bool:
        return self.mean_station_snow_depth_cm is None

    @computed_field
    @property
    def snow_condition(self) -> Literal["No snow", "Snow reported"]:
        return "Snow reported" if self.snow_accumulation_cm > 0 else "No snow"


class Comparison(BaseModel):
    baseline_route_id: str
    candidate_route_id: str
    duration_difference_seconds: int
    distance_difference_m: int
    station_snow_depth_difference_cm: float | None
    exposure_difference: float | None
    assessment: str


class WeatherResponse(BaseModel):
    mode: str
    observation: WeatherObservation | None
    warning: str | None = None
    current_temperature_c: float | None = None
    current_condition: str | None = None
    snowfall_since_6am_cm: float | None = None
    ice_risk: Literal["Low", "Moderate", "High", "Unknown"] = "Unknown"

    @computed_field
    @property
    def snow_accumulation_cm(self) -> float:
        """Nearby snow depth for display; missing measurements default to zero."""
        if self.observation is None or self.observation.snow_depth_cm is None:
            return 0.0
        return self.observation.snow_depth_cm

    @computed_field
    @property
    def snow_accumulation_defaulted(self) -> bool:
        return self.observation is None or self.observation.snow_depth_cm is None

    @computed_field
    @property
    def snow_condition(self) -> Literal["No snow", "Snow reported"]:
        return "Snow reported" if self.snow_accumulation_cm > 0 else "No snow"


class RoutesResponse(BaseModel):
    request_id: str
    mode: Literal["demo", "live"]
    generated_at: Timestamp
    origin: Coordinate
    destination: Coordinate
    destination_name: str
    requested_route_count: int = 4
    returned_route_count: int
    routes: list[Route]
    comparisons: list[Comparison]
    home_weather: WeatherResponse
    warnings: list[str]
    sources: list[str]
