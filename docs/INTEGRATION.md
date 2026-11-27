# Logic merged into the server's data analysis

The data logic ZIP is now incorporated into the server's active analysis code.
There is one Route model and one Segment model, both in app/models.py.
The separate app/data_logic package, duplicate dataclasses, parser wrapper and
standalone sample-data module have been removed.

## Request flow

POST /api/v1/routes calls RouteService.routes in app/service.py:

1. Resolve the origin/destination and obtain provider routes.
2. Validate route totals using the imported structural checks in app/data_analysis.py.
3. Sample route geometry, join municipal street sides and weather, and parse the
   resulting values directly into the shared Segment and RouteStep models.
4. Call analyze_route in app/data_analysis.py. This validates enriched data,
   calculates length-weighted snow exposure and coverage, converts metres to
   kilometres and seconds to display minutes, groups streets, and summarizes
   conditions and timestamps. It returns the actual API Route object.
5. Select the recommended route when evidence supports comparison, and use the
   same analysis module to produce pairwise comparisons.
6. Return the existing routes/steps/streets/segments response to Swift.

## File changes

| File | Change and purpose |
|---|---|
| app/data_analysis.py | Combines the logic ZIP's structural validation with the former scoring.py rules, unit conversions, street grouping, condition summaries and route comparisons. This is called for every route request. |
| app/models.py | The existing Pydantic models now perform segment parsing and validate IDs, numeric distances/durations, timestamps and side codes. Replaces the duplicate logic dataclasses. |
| app/service.py | Calls the unified analysis directly. Removes the conversion to a second Route object and the duplicate JSON parsing pass. Invalid provider-derived models produce a controlled 503 response. |
| app/scoring.py | Removed; its functions are incorporated into app/data_analysis.py. |
| app/data_logic/ | Removed completely. Its behavior is merged into the files above. |
| tests/ | Validation tests now import the active analysis module. Tests for separate dataclasses/parser are replaced with shared-model and request-pipeline tests. |
| examples/openapi.json | Regenerated to reflect model validation constraints. |

## Compatibility decisions

The endpoint paths, JSON field names, nesting and successful response values are
preserved. No new dependencies or settings are required. Kilometres are rounded
to two decimals and display minutes are rounded up, as before.

Route totals must be positive finite numbers; the server contract uses whole
metres and seconds. Zero-length segments and maneuvers are accepted. Structural
validation can accept a missing segment length, as in the original logic ZIP,
but a scored server segment requires a measured length from route geometry.
Unknown lengths are never silently replaced with zero. The original minimal
fixture remains under fixtures/ for structural tests only.

The server's normalized removal statuses are authoritative: done, snowy,
planned, rescheduled, pending, in_progress, clear_between and unknown.
The standalone logic's provisional cleared/to_be_rescheduled values are not
emitted or accepted as server statuses. Loading completion is not interpreted
as pavement clearance. Per-side raw codes, including zero, stay in street_sides.
No single code is inferred for an entire street with multiple sides.

Timestamps must contain a timezone. Timestamp parsing checks format, while the
existing providers retain responsibility for freshness. Missing weather/loading
data still produces unknown/null analysis values and cannot improve ranking.
The logic ZIP contained validation and parsing, not a new snow-scoring formula;
the server's existing exposure and ice-risk rules are preserved.

## Validation

100 tests passed on Python 3.12. These cover structural validation, shared models,
unit conversions, weighted scores, missing evidence, raw side codes, malformed
provider steps and enriched timestamps, demo HTTP requests, and a mocked live
Google + GeoMet + GitHub JSON + municipal geometry integration. Two dependency deprecation warnings
were emitted; neither failed the tests.

Authenticated live provider calls were not performed. The original provider
configuration and runtime instructions remain in README.md.

## GitHub source migration

The snow-removal adapter in app/providers.py now uses the public JSON feed from
ludodefgh/planif-neige-public-api. SOAP parsing, the city token/endpoint settings,
and the defusedxml dependency have been removed. No data_logic folder or duplicate
route model was introduced. app/config.py and .env.example define the feed URL and
refresh interval. app/main.py exposes GET /api/v1/snow-removal/source for diagnostics.
The route response keeps the same shape and includes GitHub in its source attribution.
See README.md for current upstream availability and live-mode setup.
