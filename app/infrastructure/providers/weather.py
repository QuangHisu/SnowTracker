import asyncio
import time
from datetime import timedelta

import httpx

from app.config import Settings
from app.domain.clock import now
from app.domain.models import Coordinate, WeatherObservation
from app.infrastructure.http import translate_http_errors

from .parsing import parse_time


class WeatherProvider:
    def __init__(self, s: Settings, client: httpx.AsyncClient):
        self.s, self.client = s, client
        self.cached = []
        self.cached_at = None
        self.lock = asyncio.Lock()

    @translate_http_errors
    async def observations(self):
        async with self.lock:
            if self.cached_at is not None and time.monotonic() - self.cached_at < 600:
                return self.cached
            start = now() - timedelta(hours=self.s.weather_max_age_hours + 24)
            params = {
                "f": "json",
                "bbox": "-74.1,45.2,-73.2,45.95",
                "datetime": start.strftime("%Y-%m-%dT00:00:00Z")
                + "/"
                + now().strftime("%Y-%m-%dT%H:%M:%SZ"),
                "limit": 1000,
                "sortby": "-LOCAL_DATE",
            }
            observations = []
            for offset in range(0, 5000, 1000):
                r = await self.client.get(
                    self.s.weather_base_url + "/collections/climate-daily/items",
                    params={**params, "offset": offset},
                )
                r.raise_for_status()
                data = r.json()
                rows = data.get("features", [])
                for f in rows:
                    p = f["properties"]
                    c = f.get("geometry", {}).get("coordinates")
                    dt = parse_time(p.get("LOCAL_DATE"))
                    if (
                        not c
                        or not dt
                        or dt > now()
                        or now() - dt > timedelta(hours=self.s.weather_max_age_hours)
                    ):
                        continue

                    def number(k):
                        v = p.get(k)
                        if v is None or p.get(k + "_FLAG") in ("M", "E", "T"):
                            return None
                        try:
                            value = float(v)
                            return (
                                value
                                if -100 < value < 1000
                                and (
                                    k not in ("SNOW_ON_GROUND", "TOTAL_SNOW", "TOTAL_RAIN")
                                    or value >= 0
                                )
                                else None
                            )
                        except (ValueError, TypeError):
                            return None

                    depth = number("SNOW_ON_GROUND")
                    if depth is not None and depth < 0:
                        depth = None
                    # Daily station values, not street-level sensors or a current forecast.
                    observations.append(
                        WeatherObservation(
                            station=p.get("STATION_NAME", "Unknown station"),
                            coordinate=Coordinate(longitude=c[0], latitude=c[1]),
                            observed_at=dt,
                            snow_depth_cm=depth,
                            snowfall_cm=number("TOTAL_SNOW"),
                            mean_temp_c=number("MEAN_TEMPERATURE"),
                            min_temp_c=number("MIN_TEMPERATURE"),
                            max_temp_c=number("MAX_TEMPERATURE"),
                            rain_mm=number("TOTAL_RAIN"),
                            source="ECCC MSC GeoMet · daily climate station",
                        )
                    )
                if len(rows) < 1000:
                    break
            self.cached = observations
            self.cached_at = time.monotonic()
            return observations
