"""Public response schemas remain compatible across internal reorganizations."""

import json
from pathlib import Path

from app.config import Settings
from app.main import create_app


def test_public_schema_matches_committed_frontend_contract():
    path = Path(__file__).resolve().parents[2] / "examples/openapi.json"
    published = json.loads(path.read_text(encoding="utf-8"))
    current = create_app(Settings(app_mode="demo", api_token="")).openapi()
    assert current == published
