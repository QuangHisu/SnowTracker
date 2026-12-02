from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[1]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / ".env", extra="ignore")
    app_mode: Literal["demo", "live"] = "demo"
    google_routes_api_key: str = ""
    google_geocoding_api_key: str = ""
    github_planif_url: str = "https://raw.githubusercontent.com/ludodefgh/planif-neige-public-api/main/data/planif-neige.json"
    github_refresh_seconds: int = Field(default=600, ge=60, le=1800)
    geobase_path: Path = ROOT / "data/geobase.json"
    geobase_url: str = ""
    weather_base_url: str = "https://api.weather.gc.ca"
    weather_max_age_hours: int = Field(default=72, ge=1, le=168)
    planif_max_age_minutes: int = Field(default=30, ge=5, le=60)
    api_token: str = ""
    request_timeout_seconds: float = Field(default=20, gt=0, le=60)
    cors_origins: list[str] = []
