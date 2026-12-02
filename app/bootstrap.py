"""Composition root: construct concrete dependencies in one place."""

import httpx

from app.application.service import RouteService
from app.application.sources import LiveRouteSource
from app.config import Settings
from app.infrastructure.demo import DemoRouteSource
from app.infrastructure.providers.google import GoogleProvider
from app.infrastructure.providers.removal import RemovalProvider
from app.infrastructure.providers.weather import WeatherProvider


def build_service(settings: Settings, client: httpx.AsyncClient) -> RouteService:
    if settings.app_mode == "demo":
        return RouteService(DemoRouteSource())
    return RouteService(
        LiveRouteSource(
            routing=GoogleProvider(settings, client),
            weather=WeatherProvider(settings, client),
            removal=RemovalProvider(settings, client),
        )
    )
