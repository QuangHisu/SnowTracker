"""Map application failures to stable public HTTP responses."""

from fastapi import FastAPI
from fastapi.responses import JSONResponse

from app.domain.errors import ProviderError, UpstreamError


def register_error_handlers(app: FastAPI):
    @app.exception_handler(ProviderError)
    async def provider_error(request, exc):
        return JSONResponse(status_code=503, content={"detail": str(exc)})

    @app.exception_handler(UpstreamError)
    async def upstream_error(request, exc):
        return JSONResponse(
            status_code=502,
            content={
                "detail": "An upstream service is unavailable. Check credentials, API access and connectivity."
            },
        )
