import asyncio
from datetime import timedelta, timezone

import httpx
import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.domain.errors import ProviderError
from app.infrastructure.demo import now
from app.infrastructure.providers.parsing import parse_github_snapshot
from app.infrastructure.providers.removal import RemovalProvider
from app.main import create_app


def row(side=12, status=2, **changes):
    return dict(
        cote_rue_id=side,
        etat_deneig=status,
        date_maj=(now() - timedelta(minutes=2)).isoformat(),
        **changes,
    )


def payload(rows=None, generated=None):
    return {
        "generated_at": generated or now().isoformat(),
        "planifications": rows if rows is not None else [row()],
    }


def test_json_status_codes_and_replanning():
    rows = [row(code + 1, code) for code in (0, 1, 2, 3, 4, 5, 10)]
    rows[3].update(
        date_deb_planif="2026-11-26T01:00:00",
        date_deb_replanif="2026-11-27T07:00:00",
        date_fin_replanif="2026-11-27T19:00:00",
    )
    _, parsed, rejected = parse_github_snapshot(payload(rows))
    assert rejected == 0
    assert [r["status"] for r in parsed.values()] == [0, 1, 2, 3, 4, 5, 10]
    assert parsed["4"]["planned_at"].day == 27
    assert parsed["4"]["planned_at"].utcoffset() == timedelta(hours=-5)
    assert parsed["4"]["planned_end"].hour == 19


def test_publisher_and_city_timestamps_have_different_default_timezones():
    item = row()
    item["date_maj"] = "2026-01-15T10:00:00"
    generated, rows, _ = parse_github_snapshot(payload([item], "2026-01-15T10:00:00"))
    assert generated.tzinfo == timezone.utc
    assert rows["12"]["updated_at"].utcoffset() == timedelta(hours=-5)


@pytest.mark.parametrize(
    "bad",
    [
        None,
        [],
        {},
        {"planifications": {}},
        {"planifications": [], "generated_at": "yesterday"},
        {"planifications": [], "generated_at": True},
    ],
)
def test_invalid_envelopes_are_rejected(bad):
    with pytest.raises(ProviderError):
        parse_github_snapshot(bad)


def test_future_generation_is_rejected():
    with pytest.raises(ProviderError):
        parse_github_snapshot(payload(generated=(now() + timedelta(hours=2)).isoformat()))


@pytest.mark.parametrize(
    "field,value",
    [
        ("cote_rue_id", True),
        ("cote_rue_id", 1.5),
        ("etat_deneig", True),
        ("etat_deneig", "1"),
        ("date_maj", "bad"),
        ("date_deb_planif", "bad"),
    ],
)
def test_malformed_rows_do_not_become_clear(field, value):
    item = row()
    item[field] = value
    _, rows, rejected = parse_github_snapshot(payload([item]))
    assert not rows
    assert rejected == 1


def test_duplicate_records_use_newest_and_invalid_duplicates_block_side():
    older = row(status=1)
    newer = row(status=2)
    older["date_maj"] = (now() - timedelta(days=1)).isoformat()
    _, rows, _ = parse_github_snapshot(payload([newer, older]))
    assert rows["12"]["status"] == 2
    invalid = dict(newer, etat_deneig=True)
    _, rows, rejected = parse_github_snapshot(payload([older, invalid]))
    assert not rows and rejected == 1


def test_full_snapshots_replace_rows_and_empty_never_means_cleared(tmp_path):
    async def scenario():
        replies = [payload([row(1), row(2)]), payload([row(2)]), payload([])]
        async with httpx.AsyncClient(
            transport=httpx.MockTransport(lambda request: httpx.Response(200, json=replies.pop(0)))
        ) as client:
            provider = RemovalProvider(Settings(geobase_path=tmp_path / "none"), client)
            await provider.refresh()
            assert set(provider.state["rows"]) == {"1", "2"}
            provider.state["last_attempt"] = None
            await provider.refresh()
            assert set(provider.state["rows"]) == {"2"}
            provider.state["last_attempt"] = None
            warning = await provider.refresh()
            assert provider.fresh and provider.state["rows"] == {}
            assert "empty does not mean cleared" in warning

    asyncio.run(scenario())


def test_stale_generation_not_made_fresh_by_new_download(tmp_path):
    async def scenario():
        async with httpx.AsyncClient(
            transport=httpx.MockTransport(
                lambda req: httpx.Response(
                    200, json=payload(generated=(now() - timedelta(days=2)).isoformat())
                )
            )
        ) as client:
            provider = RemovalProvider(Settings(geobase_path=tmp_path / "none"), client)
            assert "stale" in await provider.refresh()
            assert provider.state["fetched_at"] is not None
            assert not provider.fresh

    asyncio.run(scenario())


def test_failure_retains_only_fresh_cache_and_rollback_is_rejected(tmp_path):
    async def scenario():
        stamp = now()
        replies = [
            httpx.Response(200, json=payload(generated=stamp.isoformat())),
            httpx.Response(404),
            httpx.Response(200, json=payload([], (stamp - timedelta(minutes=1)).isoformat())),
        ]
        async with httpx.AsyncClient(
            transport=httpx.MockTransport(lambda req: replies.pop(0))
        ) as client:
            provider = RemovalProvider(Settings(geobase_path=tmp_path / "none"), client)
            await provider.refresh()
            for _ in range(2):
                provider.state["last_attempt"] = None
                assert "unavailable or invalid" in await provider.refresh()
                assert provider.fresh
                assert set(provider.state["rows"]) == {"12"}
                assert provider.state["generated_at"] == stamp
            provider.state["generated_at"] -= timedelta(hours=1)
            assert not provider.fresh
            assert "stale" in provider.warning()

    asyncio.run(scenario())


def test_concurrent_requests_share_initial_fetch(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr("app.infrastructure.providers.removal.time.monotonic", lambda: 1.0)

    async def handler(request):
        calls.append(request)
        return httpx.Response(200, json=payload())

    async def scenario():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            provider = RemovalProvider(Settings(geobase_path=tmp_path / "none"), client)
            await asyncio.gather(*(provider.refresh() for _ in range(10)))
            assert len(calls) == 1
            assert provider.fresh

    asyncio.run(scenario())


def test_source_endpoint_works_without_google_keys(tmp_path):
    app = create_app(Settings(app_mode="live", geobase_path=tmp_path / "none", api_token="test"))
    with TestClient(app) as client:
        # Replace only the upstream HTTP client; keep the real provider and endpoint.
        upstream = httpx.AsyncClient(
            transport=httpx.MockTransport(
                lambda req: httpx.Response(200, json=payload([], "2026-05-07T13:19:05.718805"))
            )
        )
        app.state.service.source.removal.client = upstream
        assert client.get("/api/v1/snow-removal/source").status_code == 401
        response = client.get(
            "/api/v1/snow-removal/source", headers={"Authorization": "Bearer test"}
        )
        assert response.status_code == 200
        data = response.json()
        assert data["provider"] == "github"
        assert data["record_count"] == 0 and not data["fresh"]
        assert data["generated_at"].startswith("2026-05-07")
        asyncio.run(upstream.aclose())


def test_demo_source_endpoint_is_explicit(client):
    response = client.get("/api/v1/snow-removal/source")
    assert response.json()["provider"] == "synthetic"
