# Data interpretation and experimental scoring

Snow depth and snowfall use GeoMet's `climate-daily` collection: `SNOW_ON_GROUND` and `TOTAL_SNOW`, in centimetres. Snow depth is measured at a station; it does not decrease because a street was loaded. Missing, estimated or trace-marked fields are conservatively excluded by this adapter. A zero that is actually reported remains zero.

For each sampled route point, choose the nearest station within 40 km from the latest usable records no older than `WEATHER_MAX_AGE_HOURS` (72 by default). If the newest station row lacks snow depth, an older usable row within that age window may be used. The returned date identifies that row. Different streets may consequently have identical snow values; they are not independent street measurements. Daily source dates do not establish how much snow fell after a specific loading timestamp within that day.

The service samples each Google step's polyline at roughly 40 m intervals, with a maximum of 160 pieces per step for long steps. It uses a local metre approximation near Montréal, then joins a midpoint to the nearest municipal street side within 30 m. Competing different road-segment IDs within 3 m of the best match make the result unknown. Both sides linked by `ID_TRC` are retained and the more cautious status is summarized. This does not resolve grade separation, direction-specific lane conditions, every short street or all intersections. Distances are allocated proportionally to Google's step distances. This is an academic spatial join, not a validated road-matching/navigation system.

## Planif-Neige codes

| Code | API label | Meaning |
|---|---|---|
| 0 | `snowy` | Snowy / not loaded |
| 1 | `done` | Loading completed |
| 2 | `planned` | Loading planned |
| 3 | `rescheduled` | Loading rescheduled |
| 4 | `pending` | Will be rescheduled later |
| 5 | `in_progress` | Loading underway |
| 10 | `clear_between` | Between loading operations |
| Other / missing | `unknown` | No recognized usable status |

The GitHub JSON feed is fetched on demand at most once per 600 seconds per
process, with a lock for concurrent requests. The publisher queries a rolling
seven-day window; this is treated as a complete snapshot, never as a delta.
A valid empty snapshot clears cached rows and means unknown status, not clearance.
Malformed individual records are excluded; a malformed duplicate invalidates that
street side. For valid duplicates the newest date_maj wins. Unknown integer status
codes remain raw codes and produce unknown normalized status.

Both generated_at and the last successful fetch must be within 30 minutes by
default. A new download or unchanged file does not reset the source timestamp.
Snapshots older than the accepted snapshot are rejected. Generation timestamps
more than five minutes in the future are rejected; up to five minutes of clock
skew is allowed. A failed request preserves a cached snapshot only within its
original freshness window. No SOAP fallback or fabricated data is used.

The publisher writes naive generated_at timestamps using datetime.now() on a
GitHub-hosted Ubuntu runner without a TZ override. This adapter interprets those
as UTC. Offset-bearing timestamps retain their offset. Naive city row/schedule
timestamps are interpreted in America/Montreal, including daylight saving time.
If the publisher changes its execution timezone, this assumption must be reviewed.

Individual rows older than seven days or dated in the future become unknown.
Missing street sides are unknown. A later daily report with positive snowfall
invalidates a previous done/clear_between aggregate; this conservative rule cannot
locate snowfall within a reporting day. Timestamp validation and unknown-data
handling remain in the integrated server analysis pipeline.


## Ice heuristic

Without daily min/max temperature, risk is `Unknown`. Otherwise:

1. Minimum at/below 0 °C and positive daily rain: `High`.
2. Minimum below 0 °C and maximum above 0 °C: `High`.
3. Minimum at/below 0 °C with snow depth or snowfall above zero: `Moderate`.
4. Otherwise: `Low`.

This is not measured ice. It omits pavement temperature, salting, shading, drainage and precise precipitation timing.

## Exposure score

The experimental 0–100 score is:

`min(100, station_snow_depth_cm * 4 * loading_factor + ice_weight)`

Loading factors: done 0.35, between loadings 0.45, underway 0.8, other recognized statuses 1.0. Ice weights: Low 0, Moderate 12, High 25. Missing snow, unknown loading or unknown ice makes the score null. These coefficients are illustrative and uncalibrated; they are not physical snow-depth corrections or probabilities.

Route snow means and scores are weighted by sampled distance. A route score requires at least 90% scoreable sample distance. A comparative recommendation requires at least two routes and a non-null score on every candidate. The lowest score wins, with duration as the tie-breaker. Comparison wording is "lower/higher estimated exposure" rather than "safer". Condition labels/colors describe source data or estimates, never verified pavement conditions.
