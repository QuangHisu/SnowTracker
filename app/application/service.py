"""Application use cases; no HTTP client, provider construction or fixture logic."""

from uuid import uuid4

from app.domain.analysis import compare
from app.domain.clock import now
from app.domain.geometry import inside, meters
from app.domain.ice_scoring import rank_routes
from app.domain.models import Coordinate, RouteRequest, RoutesResponse

from .assembler import RouteAssembler
from .concurrency import gather_or_cancel
from .ports import RouteSource


class RouteService:
    def __init__(self, source: RouteSource):
        self.source = source
        self.assembler = RouteAssembler(source)

    async def places(self, query: str):
        return await self.source.places(query)

    async def resolve(self, value):
        if isinstance(value, Coordinate):
            return value
        places = await self.places(value)
        if len(places) != 1:
            raise ValueError(
                "Address not found or ambiguous. Use GET /api/v1/places and submit the selected latitude/longitude. Demo mode accepts fixture place names only."
            )
        return places[0].coordinate

    async def local_weather(self, coordinate: Coordinate):
        if not inside(coordinate):
            raise ValueError("Choose a location in the supported Montréal island area.")
        return await self.source.local_weather(coordinate)

    async def removal_source(self):
        return await self.source.removal_source()

    async def routes(self, request: RouteRequest) -> RoutesResponse:
        origin, destination = await gather_or_cancel(
            self.resolve(request.origin), self.resolve(request.destination)
        )
        if not inside(origin) or not inside(destination):
            raise ValueError("Only the simplified Montréal island service area is supported.")
        if meters(origin, destination) < 100:
            raise ValueError("Choose a destination at least 100 metres from the start.")
        name = (
            request.destination
            if isinstance(request.destination, str)
            else request.destination_name
        )
        resolved = request.model_copy(update={"origin": origin, "destination": destination})
        batch = await self.source.fetch_routes(resolved)
        raw = batch.routes[:4]
        warnings = list(batch.warnings)
        if len(raw) < 4:
            warnings.append(
                f"Only {len(raw)} distinct supported route(s) were returned by Google; four are not guaranteed."
            )
        routes = [
            self.assembler.assemble(row, index, batch.observations) for index, row in enumerate(raw)
        ]
        if not rank_routes(routes):
            warnings.append(
                "No comparative recommendation: fewer than two routes or insufficient evidence."
            )
        return RoutesResponse(
            request_id=str(uuid4()),
            mode=self.source.mode,
            generated_at=now(),
            origin=origin,
            destination=destination,
            destination_name=name,
            returned_route_count=len(routes),
            routes=routes,
            comparisons=compare(routes),
            home_weather=self.source.home_weather(origin, batch.observations),
            warnings=warnings,
            sources=self.source.sources,
        )
