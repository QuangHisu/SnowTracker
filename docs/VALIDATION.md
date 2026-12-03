# Validation

## Snow display and weather evidence update

`python -m pytest -q`: **204 tests passed** after adding the requested no-snow
display default. Tests cover absent weather, weather outages, missing snow depth,
reported zero/positive snow, temperature-only observations, insufficient moisture
evidence in freezing weather, and end-to-end route/home weather responses.
The OpenAPI snapshot and demo response include the new read-only display fields
and home-weather ice risk. Existing measurement fields retain their meanings.

A local live request after this change returned HTTP 200 and three routes.
GeoMet supplied a MCTAVISH daily observation dated December 1, 2026, with minimum
temperature -2.1 C, maximum 2.0 C, and no reported snow depth. The response returned
0 / "No snow" with the default flag true, and High experimental ice risk from the
temperature crossing zero. This validates local behavior with real providers;
it does not claim the Render deployment has been updated.

## Architecture refactor

Verified locally on Python 3.12 with `requirements-dev.txt`:

- `python -m pytest -q`: **189 tests passed**.
- `python -m ruff check app tests`: passed.
- `python -m ruff format --check app tests`: passed.
- OpenAPI response schemas and endpoint paths match the committed frontend contract.
- The same 189 tests pass with `.env` loading disabled, matching a clean CI environment.

The suite retains all 180 pre-refactor tests and adds nine architecture,
injection, cancellation and contract checks. Tests are grouped by domain,
application, infrastructure, integration and architectural boundaries. An
automatic fixture blocks real HTTPX transports so tests cannot use live API quota.

Coverage includes validation and ZIP rules, score directions, missing-data
handling, timestamp freshness, malformed provider payloads, station selection,
street-side joins, source-cache expiration, request deduplication, HTTP auth,
secret redaction, and full mocked live and demo requests. New tests ensure that
required-provider failure and request cancellation clean up concurrent siblings,
and that use cases can run against injected sources without concrete providers.

One existing Starlette/httpx deprecation warning remains. It does not fail the
tests. HTTPX and FastAPI runtime dependencies were not upgraded in this refactor.
The CI workflow is configured to run the same checks; no CI execution is claimed
until the workflow is pushed and run.

## Previously verified live deployment

Before this architecture refactor, commit `6975985` was pushed to `origin/main`.
The Render server at https://snowtracker-j3jq.onrender.com returned HTTP 200 in
live mode for the sample coordinate request, with three routes. Its OpenAPI
schema included the integrated ice-condition score/ranking fields.

The captured response remains in local `artifacts/render_frontend_response.json`
and request metadata in `artifacts/render_check.json`. These generated files are
ignored by Git. The local live diagnostic similarly returned HTTP 200.

Those responses contained null snow/ice scores and no recommendation because
there was no recent usable nearby weather observation, the GitHub removal
snapshot was stale/empty, and local street geometry was missing. A successful
routing response does not establish that winter-condition data is available.

The refactored code was validated offline; the earlier hosted result is evidence
for the previous deployment, not a claim that Render already runs this refactor.
