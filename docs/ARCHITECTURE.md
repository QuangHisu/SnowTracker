# Server architecture

SnowTracker is a **modular monolith with ports and adapters**. It runs as one
FastAPI process while keeping HTTP delivery, use cases, winter-condition rules,
and external providers in separate modules. The deployment entry point remains
`uvicorn app.main:app`.

## Why this architecture

There is no universally most capable architecture. This design fits the server's
actual work: combine several unreliable external data sources, apply deterministic
analysis, and return one coherent response without storing user trips.

| Need | Design choice | Benefit and tradeoff |
|---|---|---|
| Change Google, weather or removal providers | Application-owned `Protocol` interfaces | Providers can be replaced without changing route use cases; adapters must honor the contracts. |
| Test calculations without network access | Domain modules import no HTTP client, configuration or demo source | Fast deterministic tests; Pydantic and Shapely remain intentional domain dependencies for validation and geometry. |
| Keep demo behavior distinct from live data | Select `DemoRouteSource` or `LiveRouteSource` at startup | One request pipeline; live failures never turn into synthetic successes. |
| Deploy and operate a small service | One process and one Render service | Simple releases and tracing; caches are per process rather than shared between replicas. |
| Maintain response compatibility | Shared validated models plus an OpenAPI contract test | No unnecessary copies of every API DTO; a breaking schema change must be intentional. |
| Prevent the architecture from drifting | Dependency-boundary tests and CI | Invalid layer imports fail the build; tests enforce imports, not every possible dynamic dependency. |

Microservices would add network hops, deployment coordination and distributed
failure handling without a current need for independent services. A database,
repository abstraction, event bus and generic dependency-injection framework are
also unnecessary for the current stateless request flow. Add these only when a
real persistence, scaling or workflow requirement appears.

## Module map

```text
app/
  main.py                  ASGI entry point, lifespan, HTTP middleware
  bootstrap.py             Constructs and wires concrete dependencies
  config.py                Environment settings and project paths
  api/                     Endpoints, authentication, dependencies, HTTP errors
  application/
    ports.py               Source/gateway protocols and intermediate data types
    service.py             Address resolution and route/weather use cases
    sources.py             Live provider orchestration and graceful degradation
    assembler.py           Geometry-to-segment assembly
    concurrency.py         Cancellation and cleanup of concurrent operations
  domain/
    models.py              Validated route, segment, weather and response models
    analysis.py            Exposure, ice risk, summaries and comparisons
    ice_scoring.py         Maps server vocabulary to the supplied ZIP's logic
    data_logic/            ZIP parser, validation, freshness, scoring and ranking
    geometry.py            Service area, geometry sampling and distances
    weather.py             Nearest usable station selection
    clock.py               Timezone-aware current time
    errors.py              Provider/data and upstream failures
  infrastructure/
    providers/             Google, GeoMet, removal feed and source parsing
    demo.py                Synthetic source and fixture generators
    http.py                Converts HTTP client errors to application failures
  cli/                     Geometry preparation and one-request live diagnostics

tests/
  unit/domain/             Rules, validation and supplied ZIP regression tests
  unit/application/        Dependency injection and cancellation behavior
  unit/infrastructure/     Parsing, caching and provider adapters
  integration/             API, complete provider pipeline, CLI and schema contract
  architecture/            Enforced import boundaries
```

## Dependency rules

- Domain code depends on its own modules, the standard library, Pydantic and
  Shapely. It does not load `.env`, construct clients or import application code.
- Application code depends on domain code and its own provider/source contracts.
  It knows neither FastAPI nor HTTPX nor concrete provider classes.
- Infrastructure implements those contracts. It owns HTTP, source-specific
  parsing, public geometry loading and process-local caches.
- API code validates HTTP input, authenticates requests and calls the application
  service through FastAPI dependency injection.
- `bootstrap.py` is the composition root. `main.py` owns the shared HTTP client's
  lifespan. CLI tools are outer entry points and may use those composition pieces.

The standalone ZIP dataclasses remain private to `domain/data_logic`: preserving
their parser and regression tests avoids changing the supplied logic during an
architectural refactor. `domain/models.py` remains the frontend contract.
`ice_scoring.py` is the explicit translation boundary between these vocabularies.
The unused standalone sample-route generator was removed.

## Request lifecycle

1. FastAPI validates `RouteRequest` and checks the optional bearer token.
2. `RouteService` resolves addresses and checks the service area and trip distance.
3. The selected `RouteSource` supplies routes, observations and source warnings.
   `LiveRouteSource` fetches routing, weather and loading data concurrently through
   injected gateways. Optional-source failures leave explicit unknown values.
4. `RouteAssembler` samples each route and asks the source for local conditions.
   Domain analysis validates, scores, groups streets and summarizes each route.
5. The service ranks candidates, creates comparisons and returns `RoutesResponse`.
6. FastAPI serializes the response with `Cache-Control: no-store`.

Parallel work is cancelled and awaited if a required operation fails or the
request is cancelled. Provider transport failures become `UpstreamError` (HTTP
502); invalid provider data/configuration becomes `ProviderError` (HTTP 503).
Responses never expose transport URLs that might contain API keys.

## Operational boundaries

This refactor preserves endpoint URLs, JSON schemas, score direction, missing-data
rules, source freshness checks and request-local route identity. It does not make
stale source records fresh or supply missing municipal geometry. Weather and
removal caches live in provider instances for the process lifespan. Multiple
workers have independent caches; introduce shared caching only if scale requires it.

Local geometry is public reference data. `.env`, generated bytecode, test/lint
caches and `artifacts/` are ignored by Git. Diagnostic responses already captured
under `artifacts/` remain available locally.

## Development and checks

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m ruff check app tests
.\.venv\Scripts\python.exe -m ruff format --check app tests
.\.venv\Scripts\python.exe -m pytest -q
```

CI runs these checks on Python 3.12. Automated tests block real HTTPX transports;
use injected fakes or `MockTransport` for provider behavior. Real provider checks
are explicit CLI operations:

```powershell
.\.venv\Scripts\python.exe -m app.cli.prepare_data
.\.venv\Scripts\python.exe -m app.cli.live_check
```

See [the class diagrams](CLASS_DIAGRAM.md) for the implementation relationships
and [validation results](VALIDATION.md) for the scope of verification.
