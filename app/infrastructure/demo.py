import math
import unicodedata
from datetime import timedelta
from typing import Literal

from app.application.ports import RouteBatch, SegmentConditions
from app.domain.analysis import ice_risk
from app.domain.clock import now
from app.domain.models import Coordinate, Place, StreetSide, WeatherObservation, WeatherResponse

PLACES = [
    Place(
        id="udem",
        name="Université de Montréal",
        address="2900 boulevard Édouard-Montpetit",
        coordinate=Coordinate(latitude=45.5048, longitude=-73.6138),
    ),
    Place(
        id="lasalle",
        name="LaSalle College",
        address="2000 rue Sainte-Catherine Ouest",
        coordinate=Coordinate(latitude=45.4919, longitude=-73.5812),
    ),
    Place(
        id="mcgill",
        name="McGill University",
        address="845 rue Sherbrooke Ouest",
        coordinate=Coordinate(latitude=45.5048, longitude=-73.5772),
    ),
    Place(
        id="oldport",
        name="Old Port of Montréal",
        address="Rue de la Commune",
        coordinate=Coordinate(latitude=45.5074, longitude=-73.5515),
    ),
    Place(
        id="biodome",
        name="Montréal Biodôme",
        address="4777 avenue Pierre-De Coubertin",
        coordinate=Coordinate(latitude=45.5598, longitude=-73.5494),
    ),
    Place(
        id="airport",
        name="Montréal-Trudeau Airport",
        address="Boulevard Roméo-Vachon",
        coordinate=Coordinate(latitude=45.4577, longitude=-73.7497),
    ),
    Place(
        id="atwater",
        name="Atwater Market",
        address="138 avenue Atwater",
        coordinate=Coordinate(latitude=45.4793, longitude=-73.5764),
    ),
    Place(
        id="home",
        name="Demo Home",
        address="Downtown Montréal (sample location)",
        coordinate=Coordinate(latitude=45.4906, longitude=-73.5814),
    ),
]


def weather(c):
    return WeatherObservation(
        station="DEMO Montréal",
        coordinate=c,
        observed_at=now() - timedelta(hours=3),
        snow_depth_cm=8,
        snowfall_cm=3,
        mean_temp_c=-4,
        min_temp_c=-7,
        max_temp_c=1,
        rain_mm=0.5,
        source="Synthetic demonstration data",
    )


def raw_routes(req):
    a, b = req.origin, req.destination
    dx, dy = b.longitude - a.longitude, b.latitude - a.latitude
    length = max(math.hypot(dx, dy), 0.005)
    routes = []
    for i, offset in enumerate([0, 0.010, -0.012, 0.019]):
        coords = []
        for j in range(17):
            t = j / 16
            curve = math.sin(math.pi * t) * offset
            coords.append(
                Coordinate(
                    latitude=a.latitude + dy * t + dx / length * curve * 0.7,
                    longitude=a.longitude + dx * t - dy / length * curve,
                )
            )
        routes.append(
            {
                "coordinates": coords,
                "distance_m": [6400, 6100, 5600, 7200][i],
                "duration_seconds": [1080, 1200, 1260, 1560][i],
                "summary": [
                    "Demo via Côte-des-Neiges",
                    "Demo via Saint-Laurent",
                    "Demo via Sherbrooke",
                    "Demo via Parc",
                ][i],
            }
        )
    return routes


class DemoRouteSource:
    """Synthetic source chosen at startup; never a fallback for live failures."""

    mode: Literal["demo"] = "demo"
    sources = ["Synthetic demo dataset"]

    async def places(self, query):
        def normalized(text):
            return "".join(
                character
                for character in unicodedata.normalize("NFKD", text.lower())
                if not unicodedata.combining(character)
            )

        return [
            place
            for place in PLACES
            if normalized(query) in normalized(place.name + " " + place.address)
        ]

    async def fetch_routes(self, request):
        return RouteBatch(
            raw_routes(request),
            warnings=[
                "DEMO: every route, road name, snow value and loading status is synthetic. Geometry is illustrative, not navigable."
            ],
        )

    def home_weather(self, coordinate, observations):
        observation = weather(coordinate)
        return WeatherResponse(
            mode="demo",
            observation=observation,
            ice_risk=ice_risk(observation),
            current_temperature_c=-4,
            current_condition="Light snow",
            snowfall_since_6am_cm=3,
            warning="Synthetic demonstration weather.",
        )

    async def local_weather(self, coordinate):
        return self.home_weather(coordinate, [])

    async def removal_source(self):
        return {
            "mode": "demo",
            "provider": "synthetic",
            "fresh": False,
            "warning": "Demo uses synthetic data. Set APP_MODE=live to use the GitHub feed.",
        }

    def segment_conditions(self, coordinate, point, route_index, observations):
        i = route_index
        observation = weather(coordinate)
        observation.snow_depth_cm = [8, 6, 2, 5][i]
        observation.min_temp_c = [-7, -5, 1, -3][i]
        observation.max_temp_c = [1, -2, 3, -1][i]
        observation.rain_mm = [0.5, 0, 0, 0][i]
        status = ["planned", "snowy", "done", "in_progress"][i]
        updated = now() - timedelta(minutes=2)
        planned = now() + timedelta(hours=5) if status == "planned" else None
        names = [
            "Chemin de la Côte-des-Neiges",
            "Boulevard Saint-Laurent",
            "Rue Sherbrooke",
            "Avenue du Parc",
        ]
        details = {
            "street_name": names[i],
            "road_segment_id": f"demo-{i}",
            "match_distance_m": 0,
            "removal_status": status,
            "removal_updated_at": updated,
            "planned_at": planned,
            "street_sides": [
                StreetSide(
                    cote_rue_id=f"demo-side-{i}",
                    status=status,
                    updated_at=updated,
                    planned_start=planned,
                )
            ],
        }
        return SegmentConditions(observation, details)
