"""Live-provider orchestration through injected gateway contracts."""

from typing import Literal

from app.domain.analysis import ice_risk
from app.domain.errors import UpstreamError
from app.domain.models import WeatherResponse
from app.domain.weather import nearest_observation

from .concurrency import gather_or_cancel
from .ports import RemovalGateway, RouteBatch, RoutingGateway, SegmentConditions, WeatherGateway


class LiveRouteSource:
    mode: Literal["live"] = "live"
    sources = [
        "Google Maps",
        "ECCC MSC GeoMet: climate-daily",
        "Planif-Neige via github.com/ludodefgh/planif-neige-public-api",
        "© Ville de Montréal: Planif-Neige and seasonal Géobase double (CC BY 4.0)",
    ]

    def __init__(self, routing: RoutingGateway, weather: WeatherGateway, removal: RemovalGateway):
        self.routing = routing
        self.weather = weather
        self.removal = removal

    async def places(self, query):
        return await self.routing.places(query)

    async def safe_observations(self):
        try:
            return await self.weather.observations(), None
        except (UpstreamError, ValueError, KeyError, TypeError, AttributeError):
            return (
                [],
                "MSC GeoMet observations are unavailable; measurements remain null and the snow display defaults to zero.",
            )

    async def fetch_routes(self, request):
        raw, weather_result, removal_warning = await gather_or_cancel(
            self.routing.routes(request), self.safe_observations(), self.removal.refresh()
        )
        observations, weather_warning = weather_result
        warnings = [
            warning
            for warning in (weather_warning, removal_warning, self.removal.geometry_warning)
            if warning
        ]
        if not self.removal.has_geometry:
            warnings.append(
                "Seasonal Géobase double is missing. Run python -m app.cli.prepare_data for street matching."
            )
        warnings.extend(
            [
                "Station snow depth is not snow on pavement. snow_on_road_cm is null.",
                "Planif-Neige describes snow loading, not lane plowing or verified driving conditions.",
                "Street matching uses approximate geometry within 30 m; ambiguous matches are unknown.",
                "Ice risk and exposure scores are experimental estimates, not measured road ice or safety ratings.",
                "Missing snow depth displays as 0 cm / No snow with snow_accumulation_defaulted=true; this is not a measured zero or an ice-free-road claim.",
            ]
        )
        return RouteBatch(raw, observations, warnings)

    def home_weather(self, coordinate, observations, warning=None):
        observation = nearest_observation(coordinate, observations)
        return WeatherResponse(
            mode="live",
            observation=observation,
            ice_risk=ice_risk(observation),
            warning=warning
            or (
                "Daily station data; current conditions and snowfall since 6 am are unavailable from this adapter."
                if observation
                else "No recent usable daily weather observation within 40 km. Snow displays as 0 cm / No snow by default; ice risk is unknown."
            ),
        )

    async def local_weather(self, coordinate):
        observations, warning = await self.safe_observations()
        return self.home_weather(coordinate, observations, warning)

    async def removal_source(self):
        await self.removal.refresh()
        return self.removal.source_status()

    def segment_conditions(self, coordinate, point, route_index, observations):
        weather = nearest_observation(coordinate, observations)
        details = self.removal.details(point)
        if (
            details["removal_status"] in ("done", "clear_between")
            and weather
            and (weather.snowfall_cm or 0) > 0
            and details["removal_updated_at"]
            and weather.observed_at > details["removal_updated_at"]
        ):
            details["removal_status"] = "unknown"
        return SegmentConditions(weather, details)
