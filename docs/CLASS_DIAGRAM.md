# SnowTracker class diagrams

Rendered views: [Open the zoomable viewer](diagrams/index.html),
[application/provider SVG](diagrams/application-providers.svg), and
[frontend/domain SVG](diagrams/domain-models.svg).
PNG copies are available in the same `diagrams/` folder.

These Mermaid diagrams describe the implemented classes. `<<interface>>` means
a Python `Protocol`: implementations satisfy it structurally without inheriting
from it. `..|>` means implements; `-->` means depends on; `*--` means contains.
The factory functions `create_app()` and `build_service()` wire these objects and
are documented in [Architecture](ARCHITECTURE.md).

Method signatures include parameter names, types, defaults where applicable, and
return types. `self` is omitted. Return types on asynchronous methods describe the
awaited result. Types on currently unannotated implementation methods are inferred
from their protocol and implementation; this document does not change the code.

Mermaid uses `list~T~` for `list[T]` and `Optional~T~` for `T | None`. The following
short names keep signatures readable; they are documentation aliases, not extra
runtime classes:

| Diagram type | Meaning |
|---|---|
| `JsonObject` | `dict[str, Any]`; provider routes, removal details or source status |
| `FloatMap` | `dict[str, float]` |
| `CoordinateOrAddress` | `Coordinate \| Address` |
| `AppMode` | `Literal["live", "demo"]` |
| `IceRisk` | `Literal["Low", "Moderate", "High", "Unknown"]` |
| `WeatherResult` | `tuple[list[WeatherObservation], str \| None]` |
| `RemovalMatch` | Tuple of status, update timestamp and planned timestamp |
| `OverrideMap` | FastAPI dependency callable to override callable mapping |
| `Identifier`, `Distance`, `PositiveInteger`, `Timestamp`, `Address`, `Removal` | Validated aliases defined in `app/domain/models.py` |

`new list` in a dataclass constructor means its per-instance default factory;
these are not shared mutable defaults.

## Application and provider classes

```mermaid
classDiagram
    direction TB

    class FastAPI {
        +State state
        +OverrideMap dependency_overrides
    }
    class Settings {
        +AppMode app_mode
        +float request_timeout_seconds
        +Path geobase_path
    }
    class RouteService {
        +RouteSource source
        +RouteAssembler assembler
        +__init__(source: RouteSource)
        +places(query: str) list~Place~
        +resolve(value: CoordinateOrAddress) Coordinate
        +routes(request: RouteRequest) RoutesResponse
        +local_weather(coordinate: Coordinate) WeatherResponse
        +removal_source() JsonObject
    }
    class RouteAssembler {
        +RouteSource source
        +__init__(source: RouteSource)
        +assemble(row: JsonObject, i: int, observations: list~WeatherObservation~) Route
    }
    class RouteSource {
        <<interface>>
        +AppMode mode
        +list~str~ sources
        +places(query: str) list~Place~
        +fetch_routes(request: RouteRequest) RouteBatch
        +segment_conditions(coordinate: Coordinate, point: Point, route_index: int, observations: list~WeatherObservation~) SegmentConditions
        +home_weather(coordinate: Coordinate, observations: list~WeatherObservation~) WeatherResponse
        +local_weather(coordinate: Coordinate) WeatherResponse
        +removal_source() JsonObject
    }
    class LiveRouteSource {
        +RoutingGateway routing
        +WeatherGateway weather
        +RemovalGateway removal
        +__init__(routing: RoutingGateway, weather: WeatherGateway, removal: RemovalGateway)
        +places(query: str) list~Place~
        +safe_observations() WeatherResult
        +fetch_routes(request: RouteRequest) RouteBatch
        +home_weather(coordinate: Coordinate, observations: list~WeatherObservation~, warning: Optional~str~ = None) WeatherResponse
        +local_weather(coordinate: Coordinate) WeatherResponse
        +removal_source() JsonObject
        +segment_conditions(coordinate: Coordinate, point: Point, route_index: int, observations: list~WeatherObservation~) SegmentConditions
    }
    class DemoRouteSource {
        +AppMode mode = demo
        +list~str~ sources
        +places(query: str) list~Place~
        +fetch_routes(request: RouteRequest) RouteBatch
        +home_weather(coordinate: Coordinate, observations: list~WeatherObservation~) WeatherResponse
        +local_weather(coordinate: Coordinate) WeatherResponse
        +removal_source() JsonObject
        +segment_conditions(coordinate: Coordinate, point: Point, route_index: int, observations: list~WeatherObservation~) SegmentConditions
    }
    class RoutingGateway {
        <<interface>>
        +places(query: str) list~Place~
        +routes(request: RouteRequest) list~JsonObject~
    }
    class WeatherGateway {
        <<interface>>
        +observations() list~WeatherObservation~
    }
    class RemovalGateway {
        <<interface>>
        +bool has_geometry
        +Optional~str~ geometry_warning
        +refresh() Optional~str~
        +details(point: Point) JsonObject
        +source_status() JsonObject
    }
    class GoogleProvider {
        +__init__(settings: Settings, client: AsyncClient)
        +places(query: str) list~Place~
        +routes(req: RouteRequest) list~JsonObject~
    }
    class WeatherProvider {
        +list~WeatherObservation~ cached
        +Optional~float~ cached_at
        +__init__(s: Settings, client: AsyncClient)
        +observations() list~WeatherObservation~
    }
    class RemovalProvider {
        +JsonObject state
        +Optional~STRtree~ tree
        +bool has_geometry
        +Optional~str~ geometry_warning
        +bool fresh
        +__init__(s: Settings, client: AsyncClient)
        +refresh() Optional~str~
        +warning() Optional~str~
        +details(point: Point) JsonObject
        +source_status() JsonObject
        +match(point: Point) RemovalMatch
    }
    class AsyncClient
    class RouteBatch {
        +list~JsonObject~ routes
        +list~WeatherObservation~ observations
        +list~str~ warnings
        +__init__(routes: list~JsonObject~, observations: list~WeatherObservation~ = new list, warnings: list~str~ = new list)
    }
    class SegmentConditions {
        +Optional~WeatherObservation~ weather
        +JsonObject removal
        +__init__(weather: Optional~WeatherObservation~, removal: JsonObject)
    }

    FastAPI --> RouteService : HTTP dependencies
    FastAPI --> Settings : configuration
    FastAPI *-- AsyncClient : lifespan
    RouteService *-- RouteAssembler
    RouteService --> RouteSource
    RouteAssembler --> RouteSource
    RouteService ..> RouteBatch
    RouteAssembler ..> SegmentConditions
    LiveRouteSource ..|> RouteSource
    DemoRouteSource ..|> RouteSource
    LiveRouteSource --> RoutingGateway
    LiveRouteSource --> WeatherGateway
    LiveRouteSource --> RemovalGateway
    GoogleProvider ..|> RoutingGateway
    WeatherProvider ..|> WeatherGateway
    RemovalProvider ..|> RemovalGateway
    GoogleProvider --> AsyncClient
    WeatherProvider --> AsyncClient
    RemovalProvider --> AsyncClient
    GoogleProvider --> Settings
    WeatherProvider --> Settings
    RemovalProvider --> Settings
```

## Frontend response and domain classes

The models below are Pydantic models from `app/domain/models.py`. Scoring,
validation, geometry and comparison algorithms are functions in domain modules;
they are not fictitious service classes in the diagram. All model fields are
shown with their types. Stored fields are keyword parameters accepted by the
generated Pydantic constructors. The three `snow_accumulation_cm`,
`snow_accumulation_defaulted`, and `snow_condition` properties on Route, Segment
and WeatherResponse are derived, read-only output fields, not constructor inputs.
`SnowCondition` means `Literal["No snow", "Snow reported"]`.
`RouteRequest` accepts `start` as an input alias
for `origin`. Optional means nullable; a nullable field without a default is still
required when constructing a model. Consult the Python model or OpenAPI schema
for defaults and validation constraints.

```mermaid
classDiagram
    direction LR
    class RouteRequest {
        +CoordinateOrAddress origin
        +CoordinateOrAddress destination
        +str destination_name
    }
    class RoutesResponse {
        +str request_id
        +AppMode mode
        +Timestamp generated_at
        +Coordinate origin
        +Coordinate destination
        +str destination_name
        +int requested_route_count
        +int returned_route_count
        +list~Route~ routes
        +list~Comparison~ comparisons
        +WeatherResponse home_weather
        +list~str~ warnings
        +list~str~ sources
    }
    class Route {
        +float snow_accumulation_cm
        +bool snow_accumulation_defaulted
        +SnowCondition snow_condition
        +Identifier id
        +str label
        +str summary
        +PositiveInteger distance_m
        +PositiveInteger duration_seconds
        +list~Coordinate~ coordinates
        +list~Segment~ segments
        +list~RouteStep~ steps
        +list~Street~ streets
        +Optional~float~ snow_score
        +Optional~float~ mean_station_snow_depth_cm
        +Optional~float~ mean_recent_snowfall_cm
        +Optional~float~ snow_on_road_cm
        +str ice_risk
        +str ice_risk_method
        +str removal_summary
        +float data_coverage
        +str condition
        +bool recommended
        +Optional~float~ ice_condition_score
        +Optional~int~ ice_condition_rank
        +float ice_data_coverage
        +float distance_km
        +int duration_minutes
        +Optional~Timestamp~ next_planned_removal_at
        +Optional~Timestamp~ oldest_weather_observation_at
        +Optional~Timestamp~ oldest_removal_update_at
        +FloatMap condition_distance_m
    }
    class Segment {
        +float snow_accumulation_cm
        +bool snow_accumulation_defaulted
        +SnowCondition snow_condition
        +Identifier id
        +Optional~str~ step_id
        +Optional~str~ street_name
        +Optional~str~ road_segment_id
        +list~StreetSide~ street_sides
        +Optional~float~ match_distance_m
        +list~Coordinate~ coordinates
        +Distance distance_m
        +Removal removal_status
        +Optional~Timestamp~ removal_updated_at
        +Optional~Timestamp~ planned_at
        +bool removal_data_recent
        +Optional~str~ station
        +Optional~float~ station_distance_km
        +Optional~Timestamp~ weather_observed_at
        +Optional~float~ station_snow_depth_cm
        +Optional~float~ recent_snowfall_cm
        +Optional~float~ snow_on_road_cm
        +Optional~float~ exposure_index
        +IceRisk ice_risk
        +str display_condition
        +str color
    }
    class RouteStep {
        +Identifier id
        +str instruction
        +Optional~str~ maneuver
        +Distance distance_m
        +Distance static_duration_seconds
        +list~Coordinate~ coordinates
        +list~str~ street_names
        +list~str~ segment_ids
    }
    class Street {
        +Identifier id
        +Optional~str~ name
        +Optional~str~ road_segment_id
        +list~str~ cote_rue_ids
        +list~str~ segment_ids
        +Distance distance_m
        +str removal_status
        +Optional~float~ mean_station_snow_depth_cm
    }
    class StreetSide {
        +Identifier cote_rue_id
        +Optional~StrictInt~ raw_status_code
        +Removal status
        +Optional~Timestamp~ updated_at
        +Optional~Timestamp~ planned_start
        +Optional~Timestamp~ planned_end
    }
    class Comparison {
        +str baseline_route_id
        +str candidate_route_id
        +int duration_difference_seconds
        +int distance_difference_m
        +Optional~float~ station_snow_depth_difference_cm
        +Optional~float~ exposure_difference
        +str assessment
    }
    class WeatherResponse {
        +float snow_accumulation_cm
        +bool snow_accumulation_defaulted
        +SnowCondition snow_condition
        +IceRisk ice_risk
        +str mode
        +Optional~WeatherObservation~ observation
        +Optional~str~ warning
        +Optional~float~ current_temperature_c
        +Optional~str~ current_condition
        +Optional~float~ snowfall_since_6am_cm
    }
    class WeatherObservation {
        +str station
        +Coordinate coordinate
        +Timestamp observed_at
        +Optional~float~ snow_depth_cm
        +Optional~float~ snowfall_cm
        +Optional~float~ mean_temp_c
        +Optional~float~ min_temp_c
        +Optional~float~ max_temp_c
        +Optional~float~ rain_mm
        +str source
        +str temporal_resolution
    }
    class Coordinate {
        +float latitude
        +float longitude
    }
    class Place {
        +Identifier id
        +str name
        +str address
        +Coordinate coordinate
    }

    RouteRequest --> Coordinate : coordinate or address input
    RoutesResponse "1" *-- "0..4" Route
    RoutesResponse "1" *-- "0..12" Comparison
    RoutesResponse "1" *-- "1" WeatherResponse
    RoutesResponse --> Coordinate : origin and destination
    Route "1" *-- "0..*" Segment
    Route "1" *-- "0..*" RouteStep
    Route "1" *-- "0..*" Street
    Route --> Coordinate : geometry
    Segment "1" *-- "0..*" StreetSide
    Segment --> Coordinate : sampled geometry
    RouteStep --> Segment : segment IDs
    Street --> Segment : segment IDs
    Comparison --> Route : route IDs
    WeatherResponse "1" *-- "0..1" WeatherObservation
    WeatherObservation --> Coordinate
    Place --> Coordinate
```

The ZIP's internal `Route` and `StreetSegment` dataclasses are deliberately omitted
from the public model diagram: they are parser results inside
`app/domain/data_logic/`, not additional frontend response types.


## Composition functions

These are module-level functions, not methods on invented classes:

| Function | Parameters | Return |
|---|---|---|
| `app.main.create_app` | `settings: Settings \| None = None` | `FastAPI` |
| `app.bootstrap.build_service` | `settings: Settings`, `client: httpx.AsyncClient` | `RouteService` |

Constructors receive the dependencies listed in the first diagram. Interfaces
show the common contract; `LiveRouteSource.home_weather` additionally accepts an
optional warning. `RoutingGateway.routes` declares its request positional-only;
provider implementations may use a different parameter name (`req`).
