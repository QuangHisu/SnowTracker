# Data logic integration

The logic supplied in `SnowHeightTracker-DataLogic 2.zip` runs inside the server's
request pipeline. Its validation, parser, freshness checks, arithmetic ice score
and score/duration ranking live in `app/domain/data_logic/`.

## How it connects

1. `app/bootstrap.py` chooses a live or synthetic source and injects it into
   `RouteService`. Live gateways are constructed here, not inside use cases.
2. `RouteService` resolves the trip and retrieves a `RouteBatch` through the
   `RouteSource` contract.
3. `RouteAssembler` samples geometry and obtains segment weather/loading details.
4. `domain/analysis.py` validates and summarizes shared Pydantic route models.
   It calls `domain/ice_scoring.py`, which translates server status vocabulary and
   invokes the ZIP's parser, analysis, freshness and scoring functions.
5. ZIP ranking orders scored routes by highest ice-condition score, then shortest
   duration. Recommendations also require the existing evidence thresholds.
6. The API serializes the shared `RoutesResponse` model for the frontend.

## Compatibility

The public models are in `app/domain/models.py`. ZIP dataclasses are internal
parser results, not HTTP schemas. The unused ZIP sample-route generator was
removed; its parsing and model regression tests remain.

`ice_condition_score` is the mean of known positive-length segment ice scores:
Low=100, Medium=50, High=0. Higher is preferable. The adapter maps Moderate to
Medium, Unknown to missing, done to cleared, pending to to_be_rescheduled, and
clear_between to unknown for internal ZIP validation only. Public server status
labels remain unchanged.

`snow_score` is the original distance-weighted exposure metric; lower is
preferable. Pairwise exposure comparisons keep this meaning. Station snow depth
is never presented as measured pavement depth. Unknown data remains unknown.

`removal_data_recent` checks whether the segment's timestamp falls within the
past 24 hours. This descriptive flag does not override provider snapshot
freshness or prove lane clearance.

Endpoint URLs, response schemas, route identity and frontend nesting are
preserved. See [Architecture](ARCHITECTURE.md), [Class diagrams](CLASS_DIAGRAM.md),
[Data and scoring](DATA_AND_SCORING.md), and [Validation](VALIDATION.md).
