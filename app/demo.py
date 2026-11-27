from datetime import datetime, timezone, timedelta
import math
from .models import Coordinate, Place, WeatherObservation
from .geo import route_chunks

PLACES = [
    Place(id='udem', name='Université de Montréal', address='2900 boulevard Édouard-Montpetit', coordinate=Coordinate(latitude=45.5048,longitude=-73.6138)),
    Place(id='lasalle', name='LaSalle College', address='2000 rue Sainte-Catherine Ouest', coordinate=Coordinate(latitude=45.4919,longitude=-73.5812)),
    Place(id='mcgill', name='McGill University', address='845 rue Sherbrooke Ouest', coordinate=Coordinate(latitude=45.5048,longitude=-73.5772)),
    Place(id='oldport', name='Old Port of Montréal', address='Rue de la Commune', coordinate=Coordinate(latitude=45.5074,longitude=-73.5515)),
    Place(id='biodome', name='Montréal Biodôme', address='4777 avenue Pierre-De Coubertin', coordinate=Coordinate(latitude=45.5598,longitude=-73.5494)),
    Place(id='airport', name='Montréal-Trudeau Airport', address='Boulevard Roméo-Vachon', coordinate=Coordinate(latitude=45.4577,longitude=-73.7497)),
    Place(id='atwater', name='Atwater Market', address='138 avenue Atwater', coordinate=Coordinate(latitude=45.4793,longitude=-73.5764)),
    Place(id='home', name='Demo Home', address='Downtown Montréal (sample location)', coordinate=Coordinate(latitude=45.4906,longitude=-73.5814)),
]


def now():
    return datetime.now(timezone.utc)


def weather(c):
    return WeatherObservation(station='DEMO Montréal', coordinate=c, observed_at=now()-timedelta(hours=3), snow_depth_cm=8, snowfall_cm=3, mean_temp_c=-4, min_temp_c=-7, max_temp_c=1, rain_mm=0.5, source='Synthetic demonstration data')


def raw_routes(req):
    a,b=req.origin,req.destination
    dx,dy=b.longitude-a.longitude,b.latitude-a.latitude
    length=max(math.hypot(dx,dy),0.005)
    routes=[]
    for i,offset in enumerate([0,0.010,-0.012,0.019]):
        coords=[]
        for j in range(17):
            t=j/16
            curve=math.sin(math.pi*t)*offset
            coords.append(Coordinate(latitude=a.latitude+dy*t+dx/length*curve*.7, longitude=a.longitude+dx*t-dy/length*curve))
        distance=sum(d for _,d,_ in route_chunks(coords))
        routes.append({'coordinates':coords,'distance_m':[6400,6100,5600,7200][i],'duration_seconds':[1080,1200,1260,1560][i],'summary':['Demo via Côte-des-Neiges','Demo via Saint-Laurent','Demo via Sherbrooke','Demo via Parc'][i]})
    return routes
