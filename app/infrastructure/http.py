"""Translate HTTP client failures at the infrastructure boundary."""

from functools import wraps

import httpx

from app.domain.errors import UpstreamError


def translate_http_errors(operation):
    @wraps(operation)
    async def wrapped(*args, **kwargs):
        try:
            return await operation(*args, **kwargs)
        except httpx.HTTPError as exc:
            raise UpstreamError("An upstream service is unavailable.") from exc

    return wrapped
