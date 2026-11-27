import asyncio
import json
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo
import httpx
from shapely.geometry import shape
from shapely.affinity import scale
from shapely.strtree import STRtree
from .config import Settings
from .models import Coordinate, Place, WeatherObservation, StreetSide
from .geo import X, Y, meters, decode_polyline, inside
from .demo import now


class ProviderError(Exception):
    pass


def parse_time(value):
    if not value or str(value).lower() in ('null','none'):
        return None
    try:
        dt=datetime.fromisoformat(str(value).replace('Z','+00:00'))
        return dt.replace(tzinfo=ZoneInfo('America/Montreal')) if dt.tzinfo is None else dt
    except ValueError:
        return None


def parse_github_snapshot(payload):
    """Parse the repository's complete rolling seven-day snapshot, not SOAP deltas.

    The publisher uses datetime.now() on a GitHub-hosted Ubuntu runner (UTC)
    for generated_at. City row timestamps without offsets are Montréal time.
    """
    if not isinstance(payload, dict) or not isinstance(payload.get('planifications'), list):
        raise ProviderError('GitHub feed has an invalid planifications array.')
    value = payload.get('generated_at')
    if not isinstance(value, str):
        raise ProviderError('GitHub feed is missing its generation timestamp.')
    try:
        generated = datetime.fromisoformat(value.replace('Z', '+00:00'))
    except ValueError as exc:
        raise ProviderError('GitHub feed has an invalid generation timestamp.') from exc
    if generated.tzinfo is None:
        generated = generated.replace(tzinfo=timezone.utc)
    if generated > now() + timedelta(minutes=5):
        raise ProviderError('GitHub feed generation timestamp is in the future.')
    rows, blocked, rejected = {}, set(), 0
    for item in payload['planifications']:
        side = None
        try:
            if not isinstance(item, dict):
                raise ValueError()
            raw_id = item.get('cote_rue_id')
            if type(raw_id) is int and raw_id > 0:
                side = str(raw_id)
            elif isinstance(raw_id, str) and raw_id.isascii() and raw_id.isdigit() and int(raw_id) > 0:
                side = str(int(raw_id))
            else:
                raise ValueError()
            code = item.get('etat_deneig')
            if type(code) is not int:
                raise ValueError()
            updated = parse_time(item.get('date_maj'))
            if not isinstance(item.get('date_maj'), str) or updated is None:
                raise ValueError()
            # Replanning dates replace the original schedule for status 3.
            start_key, end_key = (('date_deb_replanif', 'date_fin_replanif') if code == 3
                                  else ('date_deb_planif', 'date_fin_planif'))
            dates = {}
            for key in (start_key, end_key):
                value = item.get(key)
                dates[key] = parse_time(value)
                if value is not None and (not isinstance(value, str) or dates[key] is None):
                    raise ValueError()
            row = dict(status=code, updated_at=updated, planned_at=dates[start_key],
                       planned_end=dates[end_key])
            previous = rows.get(side)
            if previous and updated == previous['updated_at'] and row != previous:
                raise ValueError()
            if previous is None or updated > previous['updated_at']:
                rows[side] = row
        except (ValueError, TypeError, OverflowError):
            rejected += 1
            if side is not None:
                blocked.add(side)
    # A malformed duplicate must not leave a misleading older record usable.
    for side in blocked:
        rows.pop(side, None)
    return generated, rows, rejected


class GoogleProvider:
    def __init__(self, settings: Settings, client: httpx.AsyncClient):
        self.s=settings
        self.client=client

    async def places(self, query: str):
        key=self.s.google_geocoding_api_key or self.s.google_routes_api_key
        if not key:
            raise ProviderError('Configure GOOGLE_GEOCODING_API_KEY for live address search.')
        r=await self.client.get('https://maps.googleapis.com/maps/api/geocode/json',params={'address':query,'components':'country:CA','bounds':'45.39,-73.98|45.71,-73.47','key':key,'language':'en'})
        r.raise_for_status()
        try:
            data=r.json()
            if not isinstance(data,dict):raise ValueError()
        except ValueError:
            raise ProviderError('Google address search returned unreadable data.')
        if data.get('status')=='ZERO_RESULTS': return []
        if data.get('status')!='OK': raise ProviderError('Google address search failed. Check Geocoding API access and key restrictions.')
        result=[]
        try:
            for p in data.get('results',[])[:8]:
                c=Coordinate(latitude=p['geometry']['location']['lat'],longitude=p['geometry']['location']['lng'])
                if inside(c):
                    result.append(Place(id=p['place_id'],name=p['formatted_address'].split(',')[0],address=p['formatted_address'],coordinate=c))
        except (KeyError,TypeError,ValueError):
            raise ProviderError('Google address search returned an unsupported result.')
        return result

    async def routes(self, req):
        if not self.s.google_routes_api_key:
            raise ProviderError('Configure GOOGLE_ROUTES_API_KEY for live routing.')
        waypoint=lambda c:{'location':{'latLng':c.model_dump()}}
        r=await self.client.post('https://routes.googleapis.com/directions/v2:computeRoutes',headers={'X-Goog-Api-Key':self.s.google_routes_api_key,'X-Goog-FieldMask':'routes.duration,routes.distanceMeters,routes.polyline.encodedPolyline,routes.description,routes.legs.steps.distanceMeters,routes.legs.steps.staticDuration,routes.legs.steps.polyline.encodedPolyline,routes.legs.steps.navigationInstruction'},json={'origin':waypoint(req.origin),'destination':waypoint(req.destination),'travelMode':'DRIVE','routingPreference':'TRAFFIC_AWARE','computeAlternativeRoutes':True,'polylineQuality':'HIGH_QUALITY','languageCode':'en-CA','units':'METRIC'})
        r.raise_for_status()
        routes=[]
        seen=set()
        try:
            for row in r.json().get('routes',[]):
                coords=decode_polyline(row['polyline']['encodedPolyline'])
                # Exclude routes that leave the supported island area, including bridge detours.
                encoded = row['polyline']['encodedPolyline']
                if all(inside(c) for c in coords) and encoded not in seen:
                    steps=[]
                    for leg in row.get('legs', []):
                        for step in leg.get('steps', []):
                            step_coords=decode_polyline(step['polyline']['encodedPolyline'])
                            instruction=step.get('navigationInstruction', {})
                            steps.append({'coordinates':step_coords, 'distance_m':step.get('distanceMeters', 0),
                                          'static_duration_seconds':float(step.get('staticDuration', '0s').rstrip('s')),
                                          'instruction':instruction.get('instructions', ''), 'maneuver':instruction.get('maneuver')})
                    routes.append({'coordinates':coords,'duration_seconds':round(float(row['duration'].rstrip('s'))),'distance_m':row['distanceMeters'],'summary':row.get('description') or 'Montréal route', 'steps':steps})
                    seen.add(encoded)
                    if len(routes) == 4: break
        except (KeyError,TypeError,ValueError,AttributeError):
            raise ProviderError('Google returned unreadable route geometry or travel times.')
        if not routes: raise ProviderError('No driving route entirely within the supported Montréal island area was returned.')
        return routes


class WeatherProvider:
    def __init__(self,s:Settings,client:httpx.AsyncClient):
        self.s,self.client=s,client
        self.cached=[]
        self.cached_at=None
        self.lock=asyncio.Lock()

    async def observations(self):
        async with self.lock:
            if self.cached_at is not None and time.monotonic()-self.cached_at<600:
                return self.cached
            start=now()-timedelta(hours=self.s.weather_max_age_hours+24)
            params={'f':'json','bbox':'-74.1,45.2,-73.2,45.95','datetime':start.strftime('%Y-%m-%dT00:00:00Z')+'/'+now().strftime('%Y-%m-%dT%H:%M:%SZ'),'limit':1000,'sortby':'-LOCAL_DATE'}
            observations=[]
            for offset in range(0,5000,1000):
                r=await self.client.get(self.s.weather_base_url+'/collections/climate-daily/items',params={**params,'offset':offset})
                r.raise_for_status()
                data=r.json()
                rows=data.get('features',[])
                for f in rows:
                    p=f['properties']; c=f.get('geometry',{}).get('coordinates')
                    dt=parse_time(p.get('LOCAL_DATE'))
                    if not c or not dt or dt>now() or now()-dt>timedelta(hours=self.s.weather_max_age_hours): continue
                    def number(k):
                        v=p.get(k)
                        if v is None or p.get(k+'_FLAG') in ('M','E','T'): return None
                        try:
                            value=float(v)
                            return value if -100<value<1000 and (k not in ('SNOW_ON_GROUND','TOTAL_SNOW','TOTAL_RAIN') or value>=0) else None
                        except (ValueError,TypeError): return None
                    depth=number('SNOW_ON_GROUND')
                    if depth is not None and depth<0: depth=None
                    # Daily station values, not street-level sensors or a current forecast.
                    observations.append(WeatherObservation(station=p.get('STATION_NAME','Unknown station'),coordinate=Coordinate(longitude=c[0],latitude=c[1]),observed_at=dt,snow_depth_cm=depth,snowfall_cm=number('TOTAL_SNOW'),mean_temp_c=number('MEAN_TEMPERATURE'),min_temp_c=number('MIN_TEMPERATURE'),max_temp_c=number('MAX_TEMPERATURE'),rain_mm=number('TOTAL_RAIN'),source='ECCC MSC GeoMet · daily climate station'))
                if len(rows)<1000: break
            self.cached=observations
            self.cached_at=time.monotonic()
            return observations

    @staticmethod
    def nearest(c, observations):
        # Use latest usable record per station, then nearest station <=40 km.
        stations={}
        for o in observations:
            if o.snow_depth_cm is None: continue
            key=(o.station,o.coordinate.latitude,o.coordinate.longitude)
            if key not in stations or o.observed_at>stations[key].observed_at: stations[key]=o
        candidates=[o for o in stations.values() if meters(c,o.coordinate)<=40000]
        return min(candidates,key=lambda o:meters(c,o.coordinate)) if candidates else None


STATUS={0:'snowy',1:'done',2:'planned',3:'rescheduled',4:'pending',5:'in_progress',10:'clear_between'}
PRIORITY={'done':0,'clear_between':1,'in_progress':2,'snowy':3,'planned':3,'rescheduled':3,'pending':3,'unknown':4}


class RemovalProvider:
    """Read the public GitHub JSON feed; cache status records in RAM."""
    def __init__(self,s:Settings,client:httpx.AsyncClient):
        self.s,self.client=s,client
        self.lock=asyncio.Lock()
        self.state={'rows':{}, 'last_attempt':None, 'fetched_at':None,
                    'generated_at':None, 'rejected_rows':0}
        self.last_warning = None
        self.tree=None
        self.features=[]
        self.groups={}
        self.geometry_warning=None
        if s.geobase_path.exists():
            try:
                data=json.loads(s.geobase_path.read_text(encoding='utf-8'))
                for f in data['features']:
                    p=f['properties']
                    if p.get('COTE_RUE_ID') is None: continue
                    g=shape(f['geometry'])
                    if g.is_empty or g.geom_type not in ('LineString','MultiLineString'): continue
                    geom=scale(g,xfact=X,yfact=Y,origin=(0,0))
                    name=' '.join(str(p[k]) for k in ('TYPE_F','NOM_VOIE') if p.get(k)) or None
                    self.features.append((str(p['COTE_RUE_ID']),str(p.get('ID_TRC',p['COTE_RUE_ID'])),geom,name))
                self.tree=STRtree([f[2] for f in self.features]) if self.features else None
                for side,group,g,name in self.features:self.groups.setdefault(group,[]).append(side)
            except (ValueError,KeyError,TypeError,OSError):
                self.features=[]
                self.tree=None
                self.geometry_warning='Municipal geometry is invalid; run python -m app.prepare_data.'

    async def refresh(self):
        async with self.lock:
            last = self.state['last_attempt']
            if last is not None and time.monotonic() - last < self.s.github_refresh_seconds:
                return self.warning()
            self.state['last_attempt'] = time.monotonic()
            try:
                response = await self.client.get(self.s.github_planif_url,
                                                headers={'Accept': 'application/json'})
                response.raise_for_status()
                generated, rows, rejected = parse_github_snapshot(response.json())
                previous = self.state['generated_at']
                if previous is not None and generated < previous:
                    raise ProviderError('GitHub returned an older snapshot.')
                # Full snapshot replacement: vanished IDs and empty feeds erase old rows.
                self.state.update(rows=rows, generated_at=generated, fetched_at=now(),
                                  rejected_rows=rejected)
                self.last_warning = None
            except (httpx.HTTPError, ValueError, TypeError, ProviderError):
                self.last_warning = ('GitHub snow-removal feed is unavailable or invalid; '
                                     'only a still-fresh cached snapshot can be used.')
            return self.warning()

    @property
    def fresh(self):
        generated, fetched = self.state['generated_at'], self.state['fetched_at']
        limit = timedelta(minutes=self.s.planif_max_age_minutes)
        return bool(generated and fetched
                    and timedelta(minutes=-5) <= now() - generated <= limit
                    and timedelta(0) <= now() - fetched <= limit)

    def warning(self):
        messages = [self.last_warning] if self.last_warning else []
        if not self.fresh:
            messages.append('GitHub snow-removal snapshot is unavailable or stale; loading statuses are unknown.')
        if self.state['generated_at'] is not None and not self.state['rows']:
            messages.append('GitHub snapshot contains no usable snow-removal records; empty does not mean cleared.')
        if self.state['rejected_rows']:
            messages.append(f"Rejected {self.state['rejected_rows']} malformed GitHub snow-removal record(s).")
        return ' '.join(messages) or None

    def source_status(self):
        return {'mode': 'live', 'provider': 'github', 'url': self.s.github_planif_url,
                'generated_at': self.state['generated_at'], 'fetched_at': self.state['fetched_at'],
                'record_count': len(self.state['rows']), 'rejected_rows': self.state['rejected_rows'],
                'fresh': self.fresh, 'refresh_interval_seconds': self.s.github_refresh_seconds,
                'warning': self.warning()}

    def details(self,point):
        result={'street_name':None,'road_segment_id':None,'street_sides':[], 'match_distance_m':None,
                'removal_status':'unknown','removal_updated_at':None,'planned_at':None}
        if self.tree is None:return result
        nearest=int(self.tree.nearest(point))
        _,group,geom,name=self.features[nearest]
        distance=geom.distance(point)
        if distance>30:return result
        # Reject ambiguous parallel/crossing streets instead of assigning another road's status.
        for index in self.tree.query(point.buffer(distance+3)):
            _,other_group,other_geom,_=self.features[int(index)]
            if other_group!=group and other_geom.distance(point)<=distance+3:return result
        sides=[]
        for side in self.groups[group]:
            row=self.state['rows'].get(side)
            updated=parse_time(row.get('updated_at')) if row else None
            usable=self.fresh and updated and timedelta(0)<=now()-updated<=timedelta(days=7)
            status=STATUS.get(row['status'],'unknown') if usable else 'unknown'
            planned=status in ('planned','rescheduled')
            sides.append(StreetSide(cote_rue_id=side, raw_status_code=row['status'] if row else None,
                                   status=status, updated_at=updated,
                                   planned_start=parse_time(row.get('planned_at')) if planned else None,
                                   planned_end=parse_time(row.get('planned_end')) if planned else None))
        worst=max(sides,key=lambda side:PRIORITY[side.status]) if sides else None
        result.update(street_name=name,road_segment_id=group,street_sides=sides,match_distance_m=round(distance,1),
                      removal_status=worst.status if worst else 'unknown',
                      removal_updated_at=worst.updated_at if worst else None,
                      planned_at=worst.planned_start if worst else None)
        return result

    def match(self,point):
        d=self.details(point)
        return d['removal_status'],d['removal_updated_at'],d['planned_at']
