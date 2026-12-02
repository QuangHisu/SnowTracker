import httpx

from app.config import Settings
from app.domain.errors import ProviderError
from app.domain.geometry import decode_polyline, inside
from app.domain.models import Coordinate, Place
from app.infrastructure.http import translate_http_errors


class GoogleProvider:
    def __init__(self, settings: Settings, client: httpx.AsyncClient):
        self.s = settings
        self.client = client

    @translate_http_errors
    async def places(self, query: str):
        key = self.s.google_geocoding_api_key or self.s.google_routes_api_key
        if not key:
            raise ProviderError("Configure GOOGLE_GEOCODING_API_KEY for live address search.")
        r = await self.client.get(
            "https://maps.googleapis.com/maps/api/geocode/json",
            params={
                "address": query,
                "components": "country:CA",
                "bounds": "45.39,-73.98|45.71,-73.47",
                "key": key,
                "language": "en",
            },
        )
        r.raise_for_status()
        try:
            data = r.json()
            if not isinstance(data, dict):
                raise ValueError()
        except ValueError:
            raise ProviderError("Google address search returned unreadable data.")
        if data.get("status") == "ZERO_RESULTS":
            return []
        if data.get("status") != "OK":
            raise ProviderError(
                "Google address search failed. Check Geocoding API access and key restrictions."
            )
        result = []
        try:
            for p in data.get("results", [])[:8]:
                c = Coordinate(
                    latitude=p["geometry"]["location"]["lat"],
                    longitude=p["geometry"]["location"]["lng"],
                )
                if inside(c):
                    result.append(
                        Place(
                            id=p["place_id"],
                            name=p["formatted_address"].split(",")[0],
                            address=p["formatted_address"],
                            coordinate=c,
                        )
                    )
        except (KeyError, TypeError, ValueError):
            raise ProviderError("Google address search returned an unsupported result.")
        return result

    @translate_http_errors
    async def routes(self, req):
        if not self.s.google_routes_api_key:
            raise ProviderError("Configure GOOGLE_ROUTES_API_KEY for live routing.")

        def waypoint(coordinate):
            return {"location": {"latLng": coordinate.model_dump()}}

        r = await self.client.post(
            "https://routes.googleapis.com/directions/v2:computeRoutes",
            headers={
                "X-Goog-Api-Key": self.s.google_routes_api_key,
                "X-Goog-FieldMask": "routes.duration,routes.distanceMeters,routes.polyline.encodedPolyline,routes.description,routes.legs.steps.distanceMeters,routes.legs.steps.staticDuration,routes.legs.steps.polyline.encodedPolyline,routes.legs.steps.navigationInstruction",
            },
            json={
                "origin": waypoint(req.origin),
                "destination": waypoint(req.destination),
                "travelMode": "DRIVE",
                "routingPreference": "TRAFFIC_AWARE",
                "computeAlternativeRoutes": True,
                "polylineQuality": "HIGH_QUALITY",
                "languageCode": "en-CA",
                "units": "METRIC",
            },
        )
        r.raise_for_status()
        routes = []
        seen = set()
        try:
            for row in r.json().get("routes", []):
                coords = decode_polyline(row["polyline"]["encodedPolyline"])
                # Exclude routes that leave the supported island area, including bridge detours.
                encoded = row["polyline"]["encodedPolyline"]
                if all(inside(c) for c in coords) and encoded not in seen:
                    steps = []
                    for leg in row.get("legs", []):
                        for step in leg.get("steps", []):
                            step_coords = decode_polyline(step["polyline"]["encodedPolyline"])
                            instruction = step.get("navigationInstruction", {})
                            steps.append(
                                {
                                    "coordinates": step_coords,
                                    "distance_m": step.get("distanceMeters", 0),
                                    "static_duration_seconds": float(
                                        step.get("staticDuration", "0s").rstrip("s")
                                    ),
                                    "instruction": instruction.get("instructions", ""),
                                    "maneuver": instruction.get("maneuver"),
                                }
                            )
                    routes.append(
                        {
                            "coordinates": coords,
                            "duration_seconds": round(float(row["duration"].rstrip("s"))),
                            "distance_m": row["distanceMeters"],
                            "summary": row.get("description") or "Montréal route",
                            "steps": steps,
                        }
                    )
                    seen.add(encoded)
                    if len(routes) == 4:
                        break
        except (KeyError, TypeError, ValueError, AttributeError):
            raise ProviderError("Google returned unreadable route geometry or travel times.")
        if not routes:
            raise ProviderError(
                "No driving route entirely within the supported Montréal island area was returned."
            )
        return routes
