"""Run one live coordinate request with .env credentials and sanitized diagnostics.

Usage: python -m app.cli.live_check
No persistent server is started and no credential values are printed or saved.
"""

import asyncio
import json

import httpx
from fastapi.encoders import jsonable_encoder

from app.config import ROOT, Settings
from app.main import create_app


async def run():
    settings = Settings(app_mode="live")
    secrets = [
        value
        for value in (
            settings.google_routes_api_key,
            settings.google_geocoding_api_key,
            settings.api_token,
        )
        if value
    ]

    def redact(value):
        text = str(value)
        for secret in secrets:
            text = text.replace(secret, "[REDACTED]")
        return text

    upstream = []

    async def record_response(response):
        item = {"host": response.request.url.host, "status": response.status_code}
        if response.is_error:
            await response.aread()
            try:
                error = response.json().get("error", {})
                if isinstance(error, dict):
                    item["error_status"] = redact(error.get("status", ""))
                    item["message"] = redact(error.get("message", ""))
                    item["reasons"] = [
                        redact(detail["reason"])
                        for detail in error.get("details", [])
                        if isinstance(detail, dict) and "reason" in detail
                    ]
            except (ValueError, AttributeError):
                pass
        upstream.append(item)

    app = create_app(settings)
    async with app.router.lifespan_context(app):
        service = app.state.service
        app.state.http_client.event_hooks["response"].append(record_response)
        headers = {"Authorization": f"Bearer {settings.api_token}"} if settings.api_token else {}
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://localhost") as client:
            response = await client.post(
                "/api/v1/routes",
                headers=headers,
                json=json.loads(
                    (ROOT / "examples/request_coordinates.json").read_text(encoding="utf-8")
                ),
            )
        result = response.json()
        report = jsonable_encoder(
            {
                "mode": "live",
                "http_status": response.status_code,
                "geometry_exists": settings.geobase_path.exists(),
                "upstream_responses": upstream,
                "removal_source": service.source.removal.source_status(),
                "result": result,
            }
        )
    output = ROOT / "artifacts/live_check.json"
    output.parent.mkdir(exist_ok=True)
    output.write_text(redact(json.dumps(report, ensure_ascii=False, indent=2)), encoding="utf-8")
    frontend_output = ROOT / "artifacts/frontend_response.json"
    frontend_output.write_text(
        redact(json.dumps(result, ensure_ascii=False, indent=2)), encoding="utf-8"
    )
    summary = {key: value for key, value in report.items() if key != "result"}
    if response.is_success:
        summary.update(
            returned_route_count=result["returned_route_count"], warnings=result["warnings"]
        )
        summary["routes"] = [
            {
                key: route[key]
                for key in (
                    "id",
                    "distance_m",
                    "duration_seconds",
                    "ice_condition_score",
                    "ice_condition_rank",
                    "ice_data_coverage",
                    "snow_score",
                    "recommended",
                    "ice_risk",
                    "snow_accumulation_cm",
                    "snow_condition",
                    "snow_accumulation_defaulted",
                )
            }
            for route in result["routes"]
        ]
    else:
        summary["detail"] = result.get("detail")
    print(redact(json.dumps(summary, ensure_ascii=True, indent=2)))
    print("Full result: artifacts/live_check.json")
    print("Frontend response: artifacts/frontend_response.json")
    return 0 if response.is_success else 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(run()))
