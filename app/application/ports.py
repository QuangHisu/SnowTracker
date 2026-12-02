"""Contracts owned by use cases; implementations are supplied at startup."""

from dataclasses import dataclass, field
from typing import Any, Literal, Protocol

from shapely.geometry import Point

from app.domain.models import Coordinate, Place, RouteRequest, WeatherObservation, WeatherResponse


@dataclass
class RouteBatch:
    routes: list[dict[str, Any]]
    observations: list[WeatherObservation] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


@dataclass
class SegmentConditions:
    weather: WeatherObservation | None
    removal: dict[str, Any]


class RoutingGateway(Protocol):
    async def places(self, query: str) -> list[Place]: ...
    async def routes(self, request: RouteRequest, /) -> list[dict[str, Any]]: ...


class WeatherGateway(Protocol):
    async def observations(self) -> list[WeatherObservation]: ...


class RemovalGateway(Protocol):
    @property
    def has_geometry(self) -> bool: ...
    @property
    def geometry_warning(self) -> str | None: ...
    async def refresh(self) -> str | None: ...
    def details(self, point: Point) -> dict[str, Any]: ...
    def source_status(self) -> dict[str, Any]: ...


class RouteSource(Protocol):
    """A coherent live or synthetic source, with no runtime fallback between them."""

    sources: list[str]

    @property
    def mode(self) -> Literal["live", "demo"]: ...
    async def places(self, query: str) -> list[Place]: ...
    async def fetch_routes(self, request: RouteRequest) -> RouteBatch: ...
    async def local_weather(self, coordinate: Coordinate) -> WeatherResponse: ...
    async def removal_source(self) -> dict[str, Any]: ...
    def home_weather(
        self, coordinate: Coordinate, observations: list[WeatherObservation]
    ) -> WeatherResponse: ...
    def segment_conditions(
        self,
        coordinate: Coordinate,
        point: Point,
        route_index: int,
        observations: list[WeatherObservation],
    ) -> SegmentConditions: ...
