# Test with Thunder Client in VS Code

Start the server using the README commands. Use the VS Code Thunder Client extension's **New Request** action. If your extension version requires sign-in, complete its own setup first. These manual requests do not depend on collection import support.

## 1. Check the server

- Method: `GET`
- URL: `http://127.0.0.1:8000/health`
- Click **Send**.

Expected HTTP 200:

```json
{"status":"ok","mode":"demo","version":"1.0.0"}
```

## 2. Request four demo routes

- Create another request; choose `POST`.
- URL: `http://127.0.0.1:8000/api/v1/routes`
- Select **Body → JSON**.
- Ensure the header `Content-Type: application/json` is present.
- Paste this body and click **Send**:

```json
{
  "start": "LaSalle College",
  "destination": "Université de Montréal"
}
```

Expected HTTP 200. Inspect:

| JSON location | Expected demo result |
|---|---|
| `mode` | `demo` |
| `returned_route_count` | `4` |
| `routes[0].id` | `A` |
| `routes[0].duration_minutes` | `18` |
| `routes[0].mean_station_snow_depth_cm` | `8` |
| `routes[0].ice_risk` | `High` |
| `routes[0].removal_summary` | `Loading planned` |
| `routes[0].steps[0].segment_ids` | IDs belonging only to A |
| `routes[0].streets[0].name` | `Chemin de la Côte-des-Neiges` (demo fixture) |
| `routes[0].segments[0].street_sides` | Side-level status and timestamps |
| `routes[2].id` | `C` |
| `routes[2].duration_minutes` | `21` |
| `routes[2].recommended` | `true` |
| `routes[2].mean_station_snow_depth_cm` | `2` |
| `routes[2].snow_on_road_cm` | `null` |
| `comparisons` | 12 ordered route pairs |

Find the comparison with `baseline_route_id: "A"` and `candidate_route_id: "C"`. It returns `duration_difference_seconds: 180`, `distance_difference_m: -800`, `station_snow_depth_difference_cm: -6`. That means C takes three minutes longer, travels 800 m less and has 6 cm lower synthetic station snow depth. The score assessment is an estimate, not a guarantee of safety.

Demo travel times/distances are fixed fixtures matching the prototype; its map lines are illustrative curves, even when you change the coordinates.

## 3. Simulate the iOS GPS request

Use the same POST endpoint and replace the body:

```json
{
  "start": {"latitude": 45.4919, "longitude": -73.5812},
  "destination": {"latitude": 45.5048, "longitude": -73.6138},
  "destination_name": "Université de Montréal"
}
```

The actual app obtains its start coordinate from Core Location; the server cannot obtain the user's GPS position from a string such as "My location".

## 4. Address lookup and home-screen weather

```http
GET http://127.0.0.1:8000/api/v1/places?q=Universit%C3%A9
GET http://127.0.0.1:8000/api/v1/weather?latitude=45.4919&longitude=-73.5812
GET http://127.0.0.1:8000/api/v1/config
```

Paste each URL into its own GET request. Use a place's `coordinate` as the destination in the route request. Weather returns a `mode`, an `observation` and a warning explaining its scope.

## 5. Confirm validation

Send this to `/api/v1/routes`:

```json
{"start":{"latitude":100,"longitude":-73.5812},"destination":"Université de Montréal"}
```

Expect HTTP 422, because latitude cannot exceed 90. Also try `{}` (missing required inputs) and the same start/destination coordinates (less than 100 metres apart): both return 422.

## 6. Test live data

Follow the README provider setup, change `.env` to `APP_MODE=live`, and restart. Repeat the coordinate request above. Expect `mode: "live"` and between one and four routes, or an explicit provider error. Missing city/weather data appears as unknown/null with warnings. No synthetic live fallback exists. Four demo routes are not proof that Google will return four for the same trip.

If you set `API_TOKEN` in `.env`, add `Authorization: Bearer YOUR_TOKEN` to all `/api/v1/...` requests. `/health` remains public. Never paste Google or city keys into route JSON.

## Troubleshooting

| Result | Meaning / next action |
|---|---|
| Connection refused | Start Uvicorn and check port 8000; keep its terminal open. |
| 401 | Supply the configured server access token. |
| 422 | Check JSON fields, coordinate bounds, address ambiguity and Montréal service area. |
| 502 | Upstream HTTP/network error; verify credentials, service permissions and connectivity. |
| 503 mentioning Google key | Set the required Google key and restart, or return to demo mode. |
| 200 with missing city status | Check `/api/v1/snow-removal/source` for stale/empty GitHub data and verify seasonal geometry. |
| 200 with null snow | The station has no usable recent measurement; null must stay unknown. |
| 200 with fewer than 4 routes | Google did not supply four distinct supported alternatives. |
| GitHub refresh cached | Requests share a RAM snapshot for 600 seconds; source age still controls freshness. |

An optional Postman v2.1 collection is provided at `examples/SnowTracker.postman_collection.json`. Thunder Client documents importing Postman collections; availability can depend on the installed version/plan. The manual requests above are the primary test procedure. The collection is generated and checked as JSON, but was not imported into a running Thunder Client instance here.

## Inspect the GitHub source without Google credentials

Set APP_MODE=live and restart, then send GET to
http://127.0.0.1:8000/api/v1/snow-removal/source. Add the same Authorization header
if API_TOKEN is configured. A 200 response with fresh=false means the server is
running but the feed is missing/stale. record_count=0 is not evidence of cleared
roads. Check generated_at and warning before interpreting any removal status.
