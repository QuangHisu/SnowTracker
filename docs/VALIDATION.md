# Validation performed

Build date: November 26, 2026. Python 3.12 with the dependencies in requirements-dev.txt.

`python -m pytest -q`: **100 tests passed**.

The checks cover the original route analysis, shared models, Google routing,
GeoMet weather, API validation and authentication, plus:

- GitHub JSON field parsing and all published removal codes.
- UTC publication timestamps and Montréal city timestamps.
- Replanning date selection and raw status-code preservation.
- Duplicate records, malformed rows, malformed envelopes and future timestamps.
- Full snapshot replacement, removed IDs and fresh empty snapshots.
- Stale source timestamps even after a successful new download.
- Failed requests, snapshot rollback, cache expiry and concurrent refresh locking.
- The source-status endpoint without Google credentials, including authentication.
- A complete mocked Google + GeoMet + GitHub + municipal geometry route request.
- The same route becoming unscoreable when its GitHub snapshot expires.
- No runtime trip/status file writes; local geometry remains unchanged.

Two dependency deprecation warnings were emitted (AnyIO and Starlette/httpx).
Neither caused a test failure.

## Actual GitHub check

The adapter made a real HTTPS GET request to the configured raw GitHub feed.
The response contained generated_at=2026-05-07T13:19:05.718805 and zero records.
The adapter returned fresh=false and warnings for stale/empty data, as intended.
The repository's README, publisher script, metadata and workflow were also inspected.
The scheduled trigger is commented out; workflow_dispatch remains available to
repository maintainers. No repository content or workflow was modified.

## Limits

No Google API key was supplied, so authenticated live Google routing was not
verified. Fresh nonempty GitHub feeds were tested with mocked HTTP responses;
the actual source currently contains no records. A current seasonal geometry
snapshot was not downloaded or bundled. Follow README.md to configure Google,
prepare matching street geometry and enable live mode.

This server is ready to consume future valid snapshots when requests trigger a
refresh. Its readiness does not imply the upstream publisher is updating data.
