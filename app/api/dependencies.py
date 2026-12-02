"""Request-scoped access to the application's lifespan-managed service."""

import hmac
from typing import Annotated

from fastapi import Header, HTTPException, Request

from app.application.service import RouteService
from app.config import Settings


def get_service(request: Request) -> RouteService:
    return request.app.state.service


def get_settings(request: Request) -> Settings:
    return request.app.state.settings


def authorize(request: Request, authorization: Annotated[str | None, Header()] = None):
    token = get_settings(request).api_token
    if token and not hmac.compare_digest(authorization or "", f"Bearer {token}"):
        raise HTTPException(401, "Invalid or missing app access token.")
