import asyncio
import json

import httpx
import pytest

from app.cli import live_check
from app.config import Settings
from app.infrastructure import demo


@pytest.mark.parametrize("google_status", [200, 403])
def test_live_check_saves_timestamps_and_redacts_errors(
    tmp_path, monkeypatch, capsys, google_status
):
    (tmp_path / "examples").mkdir()
    request = {
        "start": {"latitude": 45.4919, "longitude": -73.5812},
        "destination": {"latitude": 45.5048, "longitude": -73.6138},
    }
    (tmp_path / "examples/request_coordinates.json").write_text(json.dumps(request))
    monkeypatch.setattr(live_check, "ROOT", tmp_path)
    key = "private-test-key"
    settings = Settings(
        _env_file=None,
        app_mode="live",
        google_routes_api_key=key,
        api_token="",
        geobase_path=tmp_path / "missing.json",
    )
    monkeypatch.setattr(live_check, "Settings", lambda **kwargs: settings)
    google_requests = []

    def handler(request):
        if request.url.host == "routes.googleapis.com":
            google_requests.append(request)
            if google_status == 403:
                return httpx.Response(
                    403,
                    json={
                        "error": {
                            "status": "PERMISSION_DENIED",
                            "message": f"Denied for {key}",
                            "details": [{"reason": "API_KEY_SERVICE_BLOCKED"}],
                        }
                    },
                )
            # Encoded geometry between two supported Montreal points.
            return httpx.Response(
                200,
                json={
                    "routes": [
                        {
                            "duration": "60s",
                            "distanceMeters": 1000,
                            "polyline": {"encodedPolyline": "_`utG~xg`MgE?"},
                        }
                    ]
                },
            )
        if request.url.host == "api.weather.gc.ca":
            return httpx.Response(200, json={"features": []})
        if request.url.host == "raw.githubusercontent.com":
            return httpx.Response(
                200, json={"generated_at": demo.now().isoformat(), "planifications": []}
            )
        raise AssertionError("Unexpected upstream host")

    original = httpx.AsyncClient

    def client(**kwargs):
        kwargs.setdefault("transport", httpx.MockTransport(handler))
        return original(**kwargs)

    monkeypatch.setattr(httpx, "AsyncClient", client)
    exit_code = asyncio.run(live_check.run())
    saved = (tmp_path / "artifacts/live_check.json").read_text(encoding="utf-8")
    report = json.loads(saved)
    frontend = json.loads(
        (tmp_path / "artifacts/frontend_response.json").read_text(encoding="utf-8")
    )
    assert frontend == report["result"]
    assert len(google_requests) == 1
    assert key not in saved and key not in capsys.readouterr().out
    assert isinstance(report["removal_source"]["fetched_at"], str)
    assert report["http_status"] == (200 if google_status == 200 else 502)
    assert exit_code == (0 if google_status == 200 else 1)
    if google_status == 403:
        failure = next(
            item for item in report["upstream_responses"] if item["host"] == "routes.googleapis.com"
        )
        assert failure["message"] == "Denied for [REDACTED]"
        assert failure["reasons"] == ["API_KEY_SERVICE_BLOCKED"]
