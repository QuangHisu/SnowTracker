"""HTTP input validation and dispatch to application use cases."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query

from app.application.service import RouteService
from app.config import Settings
from app.domain.models import Coordinate, Place, RouteRequest, RoutesResponse, WeatherResponse

from .dependencies import authorize, get_service, get_settings

router = APIRouter(prefix="/api/v1", dependencies=[Depends(authorize)])
Service = Annotated[RouteService, Depends(get_service)]


@router.get("/config")
def config(settings: Annotated[Settings, Depends(get_settings)]):
    return {
        "mode": settings.app_mode,
        "requires_google_map": settings.app_mode == "live",
        "service_area": "Montréal island (simplified service polygon)",
        "score_description": "snow_score: 0–100 exposure index, lower is preferable. ice_condition_score: 0–100 mean ice-condition score, higher is preferable. Unknown data is not scored; recommendations require adequate coverage.",
    }


@router.get("/places", response_model=list[Place])
async def places(q: Annotated[str, Query(min_length=2, max_length=300)], service: Service):
    if len(q.strip()) < 2:
        raise HTTPException(422, "Enter at least two non-space characters.")
    return await service.places(q.strip())


@router.get("/snow-removal/source")
async def snow_removal_source(service: Service):
    return await service.removal_source()


@router.get("/weather", response_model=WeatherResponse)
async def weather(
    latitude: Annotated[float, Query(ge=-90, le=90)],
    longitude: Annotated[float, Query(ge=-180, le=180)],
    service: Service,
):
    try:
        return await service.local_weather(Coordinate(latitude=latitude, longitude=longitude))
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@router.post("/routes", response_model=RoutesResponse)
async def routes(req: RouteRequest, service: Service):
    try:
        return await service.routes(req)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
