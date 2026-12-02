import asyncio

import pytest
from fastapi.testclient import TestClient

from app.api.dependencies import get_service
from app.application.concurrency import gather_or_cancel
from app.application.ports import RouteBatch
from app.application.service import RouteService
from app.config import Settings
from app.domain.errors import ProviderError
from app.domain.models import RouteRequest
from app.main import create_app


def test_route_use_case_accepts_an_injected_source_without_http(trip):
    class Source:
        mode = "live"
        sources = ["Test source"]

        async def fetch_routes(self, request):
            assert request.origin.latitude == trip["origin"]["latitude"]
            return RouteBatch([])

        def home_weather(self, coordinate, observations):
            return {"mode": "live", "observation": None}

    response = asyncio.run(RouteService(Source()).routes(RouteRequest(**trip)))
    assert response.mode == "live"
    assert response.routes == []
    assert response.sources == ["Test source"]


def test_api_dependency_can_be_overridden_without_provider_construction():
    class Service:
        async def places(self, query):
            assert query == "Montreal"
            return []

    app = create_app(Settings(app_mode="demo", api_token=""))
    app.dependency_overrides[get_service] = lambda: Service()
    with TestClient(app) as client:
        response = client.get("/api/v1/places", params={"q": "Montreal"})
    assert response.status_code == 200
    assert response.json() == []


def test_failing_parallel_provider_cancels_and_drains_sibling():
    async def scenario():
        started = asyncio.Event()
        cleaned_up = asyncio.Event()

        async def failed():
            await started.wait()
            raise ProviderError("Provider failure")

        async def waiting():
            started.set()
            try:
                await asyncio.Event().wait()
            finally:
                cleaned_up.set()

        with pytest.raises(ProviderError, match="Provider failure"):
            await gather_or_cancel(failed(), waiting())
        assert cleaned_up.is_set()

    asyncio.run(scenario())


def test_cancelling_request_cleans_up_all_parallel_providers():
    async def scenario():
        started = [asyncio.Event(), asyncio.Event()]
        cleaned_up = []

        async def waiting(index):
            started[index].set()
            try:
                await asyncio.Event().wait()
            finally:
                cleaned_up.append(index)

        task = asyncio.create_task(gather_or_cancel(waiting(0), waiting(1)))
        await asyncio.gather(*(event.wait() for event in started))
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert sorted(cleaned_up) == [0, 1]

    asyncio.run(scenario())
