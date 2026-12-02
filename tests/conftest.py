import httpx
import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


@pytest.fixture(autouse=True)
def block_real_provider_network(monkeypatch):
    """Tests must supply fakes or MockTransport; never spend live API quota."""

    async def reject_async(*args, **kwargs):
        raise AssertionError("Use an injected fake or httpx.MockTransport in tests.")

    def reject_sync(*args, **kwargs):
        raise AssertionError("Use an injected fake or httpx.MockTransport in tests.")

    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", reject_async)
    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", reject_sync)


@pytest.fixture
def client():
    with TestClient(create_app(Settings(app_mode="demo", api_token=""))) as c:
        yield c


@pytest.fixture
def trip():
    return {
        "origin": {"latitude": 45.4906, "longitude": -73.5814},
        "destination": {"latitude": 45.5048, "longitude": -73.6138},
        "destination_name": "Université de Montréal",
    }
