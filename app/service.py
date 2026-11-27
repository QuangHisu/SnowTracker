import asyncio
from datetime import timedelta
from uuid import uuid4
import httpx
from . import demo
from .config import Settings
from .geo import inside, route_chunks, unproject, meters
from .models import (Coordinate, Segment, RoutesResponse, WeatherResponse, RouteStep,
                     StreetSide)
from .providers import GoogleProvider, WeatherProvider, RemovalProvider, ProviderError
from .data_analysis import ice_risk, exposure, analyze_route, compare, validate_route
from pydantic import ValidationError


class RouteService:
    def __init__(self, settings: Settings, client: httpx.AsyncClient):
        self.s = settings
        self.google = GoogleProvider(settings, client)
        self.weather = WeatherProvider(settings, client)
        self.removal = RemovalProvider(settings, client) if settings.app_mode == 'live' else None

    async def places(self, query):
        if self.s.app_mode == 'live':
            return await self.google.places(query)
        import unicodedata
        def norm(text):
            return ''.join(c for c in unicodedata.normalize('NFKD', text.lower()) if not unicodedata.combining(c))
        return [p for p in demo.PLACES if norm(query) in norm(p.name + ' ' + p.address)]

    async def resolve(self, value):
        if isinstance(value, Coordinate):
            return value
        places = await self.places(value)
        if len(places) != 1:
            raise ValueError('Address not found or ambiguous. Use GET /api/v1/places and submit the selected latitude/longitude. Demo mode accepts fixture place names only.')
        return places[0].coordinate

    async def safe_observations(self):
        try:
            return await self.weather.observations(), None
        except (httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError):
            return [], 'MSC GeoMet observations are unavailable; weather values remain null.'

    def weather_response(self, coordinate, observations, warning=None):
        if self.s.app_mode == 'demo':
            return WeatherResponse(mode='demo', observation=demo.weather(coordinate),
                                   current_temperature_c=-4, current_condition='Light snow',
                                   snowfall_since_6am_cm=3, warning='Synthetic demonstration weather.')
        observation = WeatherProvider.nearest(coordinate, observations)
        return WeatherResponse(mode='live', observation=observation, warning=warning or (
            'Daily station data; current conditions and snowfall since 6 am are unavailable from this adapter.'
            if observation else 'No recent usable daily snow observation within 40 km.'))

    async def local_weather(self, coordinate):
        if not inside(coordinate):
            raise ValueError('Choose a location in the supported Montréal island area.')
        observations, warning = ([], None) if self.s.app_mode == 'demo' else await self.safe_observations()
        return self.weather_response(coordinate, observations, warning)

    async def routes(self, req):
        origin, destination = await asyncio.gather(self.resolve(req.origin), self.resolve(req.destination))
        if not inside(origin) or not inside(destination):
            raise ValueError('Only the simplified Montréal island service area is supported.')
        if meters(origin, destination) < 100:
            raise ValueError('Choose a destination at least 100 metres from the start.')
        name = req.destination if isinstance(req.destination, str) else req.destination_name
        resolved = req.model_copy(update={'origin': origin, 'destination': destination})
        warnings = []
        if self.s.app_mode == 'demo':
            raw, observations = demo.raw_routes(resolved), []
            warnings.append('DEMO: every route, road name, snow value and loading status is synthetic. Geometry is illustrative, not navigable.')
        else:
            raw, weather_result, removal_warning = await asyncio.gather(
                self.google.routes(resolved), self.safe_observations(), self.removal.refresh())
            observations, weather_warning = weather_result
            warnings.extend(w for w in [weather_warning, removal_warning, self.removal.geometry_warning] if w)
            if self.removal.tree is None:
                warnings.append('Seasonal Géobase double is missing. Run python -m app.prepare_data for street matching.')
            warnings.extend([
                'Station snow depth is not snow on pavement. snow_on_road_cm is null.',
                'Planif-Neige describes snow loading, not lane plowing or verified driving conditions.',
                'Street matching uses approximate geometry within 30 m; ambiguous matches are unknown.',
                'Ice risk and exposure scores are experimental estimates, not measured road ice or safety ratings.'
            ])
        raw = raw[:4]
        if len(raw) < 4:
            warnings.append(f'Only {len(raw)} distinct supported route(s) were returned by Google; four are not guaranteed.')
        routes = []
        for i, row in enumerate(raw):
            route_id = chr(65 + i)
            if not validate_route({'id': route_id, 'distance_m': row.get('distance_m'),
                            'duration_seconds': row.get('duration_seconds'), 'segments': []}):
                raise ProviderError('Routing provider returned invalid distance or duration.')
            segments, steps = [], []
            raw_steps = row.get('steps') or [{
                'coordinates': row['coordinates'], 'distance_m': row['distance_m'],
                'static_duration_seconds': row['duration_seconds'],
                'instruction': row['summary'], 'maneuver': None}]
            for step_index, raw_step in enumerate(raw_steps):
                step_id = f'{route_id}-step-{step_index + 1}'
                step = provider_model(RouteStep, id=step_id, **raw_step)
                chunks = list(route_chunks(step.coordinates, step=40)) if any(meters(step.coordinates[0], c) > 1 for c in step.coordinates[1:]) else []
                geometry_length = sum(length for _, length, _ in chunks)
                for coords, length, point in chunks:
                    coordinate = unproject((point.x, point.y))
                    if self.s.app_mode == 'demo':
                        weather = demo.weather(coordinate)
                        weather.snow_depth_cm = [8, 6, 2, 5][i]
                        weather.min_temp_c = [-7, -5, 1, -3][i]
                        weather.max_temp_c = [1, -2, 3, -1][i]
                        weather.rain_mm = [.5, 0, 0, 0][i]
                        status = ['planned', 'snowy', 'done', 'in_progress'][i]
                        updated = demo.now() - timedelta(minutes=2)
                        planned = demo.now() + timedelta(hours=5) if status == 'planned' else None
                        street_name = ['Chemin de la Côte-des-Neiges', 'Boulevard Saint-Laurent', 'Rue Sherbrooke', 'Avenue du Parc'][i]
                        details = {'street_name': street_name, 'road_segment_id': f'demo-{i}',
                                   'match_distance_m': 0, 'removal_status': status,
                                   'removal_updated_at': updated, 'planned_at': planned,
                                   'street_sides': [provider_model(StreetSide, cote_rue_id=f'demo-side-{i}', status=status,
                                                              updated_at=updated, planned_start=planned)]}
                    else:
                        weather = WeatherProvider.nearest(coordinate, observations)
                        details = self.removal.details(point)
                        # Retain original side records, but don't treat old loading as current clearance.
                        if (details['removal_status'] in ('done', 'clear_between') and weather
                                and (weather.snowfall_cm or 0) > 0 and details['removal_updated_at']
                                and weather.observed_at > details['removal_updated_at']):
                            details['removal_status'] = 'unknown'
                    risk = ice_risk(weather)
                    depth = weather.snow_depth_cm if weather else None
                    status = details['removal_status']
                    condition = ('Ice risk (estimated)' if risk == 'High' else
                                 'Loading done' if status == 'done' else
                                 'Snow present nearby' if depth is not None and depth > 0 else 'Unknown')
                    color = {'Ice risk (estimated)': '#E67E22', 'Loading done': '#2EAD72',
                             'Snow present nearby': '#5599DD', 'Unknown': '#808080'}[condition]
                    segment = provider_model(Segment,
                        id=f'{route_id}-segment-{len(segments) + 1}', step_id=step_id, coordinates=coords,
                        distance_m=length / geometry_length * step.distance_m if geometry_length else 0,
                        station=weather.station if weather else None,
                        station_distance_km=round(meters(coordinate, weather.coordinate) / 1000, 1) if weather else None,
                        weather_observed_at=weather.observed_at if weather else None,
                        station_snow_depth_cm=depth, recent_snowfall_cm=weather.snowfall_cm if weather else None,
                        exposure_index=exposure(depth, status, risk), ice_risk=risk,
                        display_condition=condition, color=color, **details)
                    segments.append(segment)
                    step.segment_ids.append(segment.id)
                    if segment.street_name and segment.street_name not in step.street_names:
                        step.street_names.append(segment.street_name)
                steps.append(step)
            route = analyze_route(row, segments, i, steps)
            routes.append(route)
        if len(routes) > 1 and all(r.snow_score is not None for r in routes):
            min(routes, key=lambda r: (r.snow_score, r.duration_seconds)).recommended = True
        else:
            warnings.append('No comparative recommendation: fewer than two routes or insufficient evidence.')
        return RoutesResponse(
            request_id=str(uuid4()), mode=self.s.app_mode, generated_at=demo.now(), origin=origin,
            destination=destination, destination_name=name, returned_route_count=len(routes), routes=routes,
            comparisons=compare(routes), home_weather=self.weather_response(origin, observations), warnings=warnings,
            sources=['Synthetic demo dataset'] if self.s.app_mode == 'demo' else
                    ['Google Maps', 'ECCC MSC GeoMet: climate-daily', 'Planif-Neige via github.com/ludodefgh/planif-neige-public-api', '© Ville de Montréal: Planif-Neige and seasonal Géobase double (CC BY 4.0)'])


def provider_model(model, **values):
    try:
        return model(**values)
    except ValidationError as exc:
        raise ProviderError('Provider route data failed validation before analysis.') from exc
