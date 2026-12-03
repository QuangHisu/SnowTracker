# API contract and frontend mapping

All routes return JSON. Use `http://127.0.0.1:8000/docs` to see the full validated schema and run requests interactively. Units are metres, seconds, centimetres and degrees Celsius unless a field explicitly says otherwise. Timestamps include a UTC offset; format them using `America/Montreal` for the UI. Daily weather dates label a reporting day, not an exact current measurement time.

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/health` | Server status and current demo/live mode |
| GET | `/api/v1/config` | Mode, service-area description and score explanation |
| GET | `/api/v1/places?q=...` | Address candidates with coordinates |
| GET | `/api/v1/weather?latitude=...&longitude=...` | Home-screen weather data |
| POST | `/api/v1/routes` | All available alternatives and their comparison data |

## Prototype field mapping

| Screen / element | Response field | Interpretation |
|---|---|---|
| Home: current weather | `home_weather.current_condition`, `current_temperature_c` | Demo only; live values null |
| Home: snowfall since 6 am | `home_weather.snowfall_since_6am_cm` | Demo only; daily snowfall is not this value |
| Home: available daily weather | `home_weather.observation` | Includes station, date, temperature and snow |
| A/B/C/D cards | `routes[].id`, `duration_minutes`, `condition` | Iterate actual array count |
| Route map line | `routes[].coordinates` | Ordered latitude/longitude objects |
| Colored condition sections | `routes[].segments[].coordinates`, `color`, `display_condition` | Estimated or source-reported conditions, not lane clearance |
| Icy-distance badge | `routes[].condition_distance_m["Ice risk (estimated)"]` | Approximate summed segment metres; missing key means none classified |
| Time and distance | `duration_seconds`, `distance_m`, `duration_minutes`, `distance_km` | Google values in live mode |
| Via street / directions | `summary`, `steps[].instruction`, `streets[].name` | Street names can be null when geometry cannot be matched |
| Snow field | `mean_station_snow_depth_cm` | Label "Nearby station snow depth" |
| Snow display | `snow_accumulation_cm`, `snow_condition` | Nearby snow depth; missing depth displays as 0 cm / "No snow" |
| Defaulted snow display | `snow_accumulation_defaulted` | True when 0 is a display default rather than a reported measurement |
| New snowfall | `mean_recent_snowfall_cm` | Daily station snowfall |
| Exact snow on road | `snow_on_road_cm` | Null; unavailable |
| Ice risk | `ice_risk`, `ice_risk_method` | Experimental estimate |
| Removal summary | `removal_summary`, `next_planned_removal_at` | Aggregated loading status and earliest future planned start, not a whole-route deadline |
| Exact street-side schedule | `segments[].street_sides[].planned_start`, `planned_end` | Each side's own window |
| Update label | `oldest_weather_observation_at`, `oldest_removal_update_at` | Oldest available source records; inspect coverage and nulls too |
| Source attribution | `sources` | Keep visible in UI |
| Compare last pick | `comparisons[]` selected by baseline and candidate route IDs | Candidate minus baseline; negative time means faster |
| Suggested route | `routes[].recommended` | Highest ice-condition score, then shortest duration, when all alternatives have adequate coverage |
| Ice-condition score | `routes[].ice_condition_score` | ZIP logic's mean of known segment ice scores; 0–100, higher is preferable; null when unknown |
| Ice-condition ranking | `routes[].ice_condition_rank` | 1 is best; unscored routes have null rank |
| Ice-data coverage | `routes[].ice_data_coverage` | Fraction of sampled distance with known ice risk |
| Recent loading update | `routes[].segments[].removal_data_recent` | Timestamp is within the previous 24 hours; does not establish lane clearance |
| Home / Work, last pick | Frontend memory | No server persistence or account API |

## Route ownership and references

`request_id` identifies a search response. IDs A–D are scoped to it. Keep that response in RAM while switching between details and comparison; don't compare A from an old request with C from a new request.

Within a route:

- `steps` preserves Google's navigation order and instructions. Each step lists its matching `segment_ids` and any matched `street_names`.
- `segments` holds map geometry, approximate route distance, street IDs, side-specific loading records, weather source, snow, ice estimate and color.
- `streets` groups contiguous samples sharing a municipal road-segment ID, in traversal order. Two sections of the same named street can have different IDs/statuses. It references `segment_ids`; consult these for complete source values and timestamps.
- `street_sides` preserves `COTE_RUE_ID`, raw numeric city status, effective status and schedule. An expired raw city status may still be included for provenance while effective status is `unknown`.

Google's route-leg step API supplies navigation instructions rather than a dedicated normalized street-name list. The server does not try to parse street names out of natural-language instructions. It derives named street sections from the city's geometry and keeps the original Google instructions intact.

## No-data and failure contract

Null means unavailable, not zero; `unknown` means no sufficiently reliable status. `data_coverage` is the fraction of route sample distance for which the combined exposure rule can be computed. It is not measurement accuracy. `generated_at` is response assembly time, not upstream freshness.

For the frontend's snow display, `routes[]`, `routes[].segments[]`, `home_weather`
and the standalone weather response now include three derived, read-only fields:

```json
{
  "snow_accumulation_cm": 0.0,
  "snow_condition": "No snow",
  "snow_accumulation_defaulted": true,
  "ice_risk": "Unknown"
}
```

The display uses nearby station **snow depth on the ground**, not new snowfall or
measured snow on pavement. A reported positive depth returns that depth and
`"Snow reported"`; a reported zero returns `"No snow"` with the default flag false.
An empty response, unusable station, missing snow depth or weather outage returns
0 / `"No snow"` with the default flag true. Raw station measurements remain null
when absent, and a route's mean still averages only known positive-length portions.
Inspect per-segment fields for partial coverage.

Ice risk is estimated from available weather independently of this display
default. Both home and route responses expose `ice_risk`. Temperature-only
observations are retained; a freezing/thawing temperature range can indicate high
estimated risk even when the snow display defaults to zero. Missing moisture
evidence in freezing conditions remains unknown. The display default never feeds
the exposure score or establishes an ice-free road. Planif-Neige loading codes
do not supply an icy/not-icy measurement.

Google route retrieval is essential; failure returns an HTTP error. Weather/removal failures are partial successes when Google supplied routes, and appear in `warnings`. No live values are replaced with fixtures. The live `/health` response means the app is running, not that its external credentials have been validated.

The API is stateless with respect to trips. There is no server route-history lookup or selection endpoint. For navigation, draw the returned geometry on a Google map and retain required attribution. This project supplies route information; it is not a complete turn-by-turn navigation engine.

## GET /api/v1/snow-removal/source

Returns source diagnostics without calling Google or GeoMet. In live mode this
refreshes the GitHub cache subject to GITHUB_REFRESH_SECONDS and returns:
mode, provider, url, generated_at, fetched_at, record_count, rejected_rows, fresh,
refresh_interval_seconds, warning. Timestamps may be null before any successful
fetch. fresh describes snapshot age, not record completeness or road clearance.
An unavailable source is reported in the body with HTTP 200. Optional API_TOKEN
protection applies. Demo mode returns mode=demo, provider=synthetic, fresh=false
and a warning instead of contacting GitHub.
