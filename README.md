# SnowTracker

A FastAPI server organized as a modular monolith with ports and adapters.
See [Architecture](docs/ARCHITECTURE.md) for the design rationale and
[Class diagrams](docs/CLASS_DIAGRAM.md) for the server relationships.

## Snow-removal source

This version reads snow-removal records from
[ludodefgh/planif-neige-public-api](https://github.com/ludodefgh/planif-neige-public-api).
Google routing, GeoMet weather, and the integrated data-analysis pipeline remain
in place. No Planif-Neige token or GitHub token is required.

**Source check on November 26, 2026:** the published snapshot contains zero
records and its generated_at is May 7, 2026. The repository workflow has its
schedule commented out. Live removal statuses therefore remain unknown until
the publisher provides fresh records. This server cannot restart their workflow.

## FastAPI server

Python backend for the four Snow Route prototype screens. Receives a start and destination, asks Google for driving alternatives, joins route geometry to Montréal street-side IDs, attaches GitHub-published Planif-Neige loading status and MSC GeoMet daily snow observations, and returns independent route objects. No database is required.

## Run on Windows / VS Code

Install Python 3.12, extract this folder, and open **SnowTrackerServer** in VS Code. In a PowerShell terminal:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-access-log
```

No environment activation is required. The default `APP_MODE=demo` runs without credentials or internet access. Leave the terminal running. Open http://127.0.0.1:8000/docs for Swagger, or follow [THUNDER_CLIENT.md](docs/THUNDER_CLIENT.md).

macOS/Linux:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
cp .env.example .env
.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-access-log
```

## Your first request

`POST http://127.0.0.1:8000/api/v1/routes`, with `Content-Type: application/json`:

```json
{
  "start": "LaSalle College",
  "destination": "Université de Montréal"
}
```

Both fields also accept coordinates, which are preferable after the user chooses an address or grants GPS permission:

```json
{
  "start": {"latitude": 45.4919, "longitude": -73.5812},
  "destination": {"latitude": 45.5048, "longitude": -73.6138},
  "destination_name": "Université de Montréal"
}
```

`origin` is accepted as an alternative to `start`; do not send both. In demo mode, address lookup uses the fixture places in `app/infrastructure/demo.py`. In live mode, it uses Google's Geocoding API. Ambiguous or unmatched addresses return 422: call `/api/v1/places?q=...`, let the user select a result, and send its `coordinate`.

## Response structure

Each element of `routes` owns its own `steps`, `streets`, and `segments`. IDs contain the route letter. The response's `request_id` distinguishes separate searches; A–D are identifiers within that response, not persistent route identities.

```text
routes[0] -> route A
routes[1] -> route B, when returned
routes[2] -> route C, when returned
routes[3] -> route D, when returned
```

In Swift, find by `id` and iterate the actual array length. Google returns **up to four** routes; it can return fewer. The server removes identical route polylines, limits results to four and excludes routes leaving the simplified Montréal island boundary. It never invents extra live routes. Use `returned_route_count` to render the available cards. Demo mode returns four synthetic routes.

See [API.md](docs/API.md) for all endpoint details and the prototype-to-JSON mapping. `examples/demo_response.json` is a complete generated example; `examples/openapi.json` is the generated schema. The live `/openapi.json` endpoint is authoritative for the running version.

## Enable real providers

1. Enable Google **Routes API** in your Google Cloud project and configure its billing and server key restrictions. Set `GOOGLE_ROUTES_API_KEY` in `.env`.
2. For address input/search, also enable Google's **Geocoding API**. Set `GOOGLE_GEOCODING_API_KEY`, or use the Routes key if it has permission for both. Coordinate requests only need Routes API access.
3. The public GitHub feed URL is preconfigured in `.env.example`. Leave
   `GITHUB_PLANIF_URL` unchanged unless you have a compatible mirror. The server
   downloads a JSON snapshot on demand, at most once every 600 seconds per process.
   `PLANIF_MAX_AGE_MINUTES=30` limits how old a source snapshot can be used.
4. Prepare the municipal geometry (no API token needed):

   ```powershell
   .\.venv\Scripts\python.exe -m app.cli.prepare_data
   ```

   This downloads **seasonal Géobase double** geometry into `data/geobase.json`. It preserves `COTE_RUE_ID`, `ID_TRC`, street name/type and geometry. The public geometry file is static reference data, not a user database. Planif-Neige uses a seasonal snapshot: confirm the published winter matches the published feed's street-side IDs. During the original geometry review the catalog's GeoJSON was labelled **2025–2026**; a 2026–2027 snapshot was not verified. If discovery fails or the city publishes multiple winters, set `GEOBASE_URL` to the correct official seasonal WGS84 GeoJSON URL and rerun. Missing geometry produces unknown street/loading fields rather than guessed matches.
5. Set `APP_MODE=live` and restart the server. MSC GeoMet requires no key for the public collection used here.

GitHub is a read-only source of JSON records; no SQL/database service is needed.
Each process maintains its own RAM cache. A valid new snapshot replaces the old
one, including when it is empty. Failed requests preserve only still-fresh cached
data. Downloading an old file again does not make its records fresh. There is no
fallback to the municipal SOAP API.

After starting in live mode, open:

```
http://127.0.0.1:8000/api/v1/snow-removal/source
```

This endpoint needs no Google key and reports the feed URL, source generation time,
fetch time, record count, freshness and warning. It honors optional `API_TOKEN`
authentication. In demo mode it explicitly reports synthetic data instead.
Refresh happens when this endpoint or a route request is used; it is not a
background scheduled job.

The repository's geobase-map.json provides names/address ranges but omits line
coordinates. The existing seasonal municipal geometry download is still required
for route-to-street-side matching. Street names alone cannot identify a side.


Google failure returns 502 or 503. A weather or municipal outage can still return routes with null/unknown fields and warnings. Live mode never falls back to demo values.

## What the prototype can truthfully display

- **Travel time/distance:** Google route values in live mode. These are not recalculated for snow delays.
- **Streets/directions:** Google step instructions plus spatially matched municipal street names and IDs. Unmatched names stay null; the original navigation instruction remains available. Matching is approximate, with a 30 m limit and rejection of competing street segments within 3 m of the nearest match; bridges and intersections can remain uncertain.
- **Snow accumulation:** `mean_station_snow_depth_cm` is nearby daily station snow depth. `mean_recent_snowfall_cm` is the reported daily snowfall, not current road accumulation or snowfall since 6 am. The adapter uses the latest usable station record within 40 km and a default age limit of 72 hours. Dates, station names and station distances accompany the data. Null is not zero.
- **Snow on road:** `snow_on_road_cm` remains null because neither provider supplies measured pavement snow depth here. Label the UI "Nearby station snow depth" when showing the station field.
- **Ice risk:** an explicitly experimental rule using daily minimum/maximum temperature, rain and snow. There is no road-surface temperature or ice sensor input. Unknown input is not evidence of a clear road.
- **Snow removal:** Planif-Neige describes snow **loading** from street sides. Loading completion does not guarantee a plowed, ice-free lane. Both sides are returned; the segment summary uses the more cautious status. Data older than seven days, stale cache data, missing sides and ambiguous geometry become unknown.
- **Home screen:** live daily weather is available under `home_weather.observation`. Current temperature, "light snow now" and "since 6 am" stay null in live mode. Demo mode provides marked fixture values for these widgets.
- **Comparison:** pairwise time, distance, station snow and exposure differences. Use "lower estimated exposure", not the prototype's unverified "safer" claim. See [DATA_AND_SCORING.md](docs/DATA_AND_SCORING.md).
- **Updated X minutes ago:** use the source observation/update timestamps, not `generated_at`, which only records when the response was assembled. A successful provider poll is not a fresh measurement.

## RAM and frontend ownership

The server does not save requests, selected routes, destinations, history, accounts or comparisons. The frontend keeps its response, Home/Work entries and last selection in device RAM. Provider weather and loading caches live temporarily in server RAM; `.env` contains server configuration and credentials, and the geometry file is public reference data. Responses use `Cache-Control: no-store`. The provided launch command disables access logs, including address-query URLs. HTTP request bodies are not logged by the app.

Keep Google credentials on the server. For a real iPhone on the same Wi-Fi, launch with `--host 0.0.0.0` and use your laptop's LAN IPv4 address in the app, e.g. `http://192.168.1.20:8000`; `localhost` on the phone means the phone itself. Permit port 8000 through the laptop firewall on your private network. Local HTTP may need a development-only iOS transport-security configuration. Use HTTPS for a deployed server. Native iOS and Thunder Client do not need CORS; browser clients can set `CORS_ORIGINS` to their exact origins. Optional `API_TOKEN` enables a server access token, sent as `Authorization: Bearer ...`.

## Source files

| File | Responsibility |
|---|---|
| `app/main.py`, `app/bootstrap.py` | ASGI lifespan and dependency construction |
| `app/api/` | HTTP endpoints, authentication, dependencies and error responses |
| `app/domain/models.py` | Shared route/segment parsing, validation and explicit JSON response types |
| `app/application/` | Use cases, source/gateway contracts, live orchestration and geometry assembly |
| `app/infrastructure/providers/` | Google, GeoMet and GitHub JSON adapters; RAM caches |
| `app/domain/geometry.py` | Polyline decoding, approximate coordinate projection and route sampling |
| `app/domain/analysis.py` | Validation, unit conversion, exposure/ice rules, street summaries and comparisons |
| `app/infrastructure/demo.py` | Four clearly synthetic test routes and weather |
| `app/cli/prepare_data.py` | Download the city's seasonal street geometry |

## Integrated data logic

The frontend can use `snow_accumulation_cm` and `snow_condition` on each route,
segment and weather response. Missing snow depth displays as **0 cm / No snow**,
with `snow_accumulation_defaulted=true`. Reported measurements stay in the existing
station fields; defaulted zero is not used for risk scoring. Accumulation here
means nearby station snow depth on the ground; daily snowfall remains separate.

Planif-Neige supplies loading progress, not road ice measurements. Weather
temperature/precipitation supplies the experimental `ice_risk`, including on the
home weather response. Observations without snow depth can still support an ice
estimate; insufficient weather evidence returns `Unknown`.

The data logic from `SnowHeightTracker-DataLogic 2.zip` is integrated under
`app/domain/data_logic/`. Its standalone models and imports are namespaced to coexist
with the server models. `app/domain/ice_scoring.py` invokes its parser, condition
validation, freshness checks, scoring and ranking on every route response.

Routes now include `ice_condition_score` (0–100, higher is preferable),
`ice_condition_rank` (1 is best, ties use shorter travel time), and
`ice_data_coverage` (fraction of segment distance with known ice risk).
The ZIP averages known segment scores: Low=100, Medium=50, High=0.
The adapter translates the server's Moderate to Medium and Unknown to missing.
Zero-length segments do not contribute to this score. Partial scores remain
visible; recommendations require at least two routes, at least 90% known ice
coverage on every route, and sufficient existing exposure data on every route.
Recommendations then use the ZIP's ranking. Existing `snow_score` and pairwise
exposure comparisons retain their original meaning: lower exposure is preferable.
These are separate experimental metrics, not road safety guarantees.

Segments include `removal_data_recent`, using the ZIP's 24-hour timestamp check.
This flag does not override the provider's stricter snapshot freshness checks.
Loading labels are translated internally for the ZIP; public status names remain
the same and loading completion does not establish pavement clearance.

Run a single live request with the credentials in `.env`:

```powershell
.\.venv\Scripts\python.exe -m app.cli.live_check
```

This calls `/api/v1/routes` once in process using the sample coordinate request
and real providers, saves sanitized diagnostics to `artifacts/live_check.json`
and the frontend response body to `artifacts/frontend_response.json`, and exits.
It does not start a persistent listener or change `.env`.

## Development checks

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m ruff check app tests
.\.venv\Scripts\python.exe -m ruff format --check app tests
.\.venv\Scripts\python.exe -m pytest -q
```

Automated tests exercise real application logic with fixture provider responses. See [VALIDATION.md](docs/VALIDATION.md) for exactly what was checked, including live-service limitations. Official references and attribution are in [SOURCES.md](docs/SOURCES.md).


Collaboration with kellyMape: [Data Logic](https://github.com/kellyMape/SnowHeightTracker-DataLogic)

Collaboration with Alejandra-gonza-13: [iOS Frontend](https://github.com/Alejandra-gonza-13/SnowTracker-iOS)
