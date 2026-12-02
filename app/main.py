from contextlib import asynccontextmanager
import hmac
from typing import Annotated
from fastapi import FastAPI, Depends, HTTPException, Header, Query
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
import httpx
from .config import Settings
from .models import Coordinate, RouteRequest, RoutesResponse, WeatherResponse, Place
from .providers import ProviderError
from .service import RouteService


def create_app(settings:Settings|None=None):
    s=settings or Settings()
    @asynccontextmanager
    async def lifespan(app):
        async with httpx.AsyncClient(timeout=s.request_timeout_seconds,follow_redirects=True) as client:
            app.state.service=RouteService(s,client)
            yield
    app=FastAPI(title='SnowTracker Server',version='1.0.0',lifespan=lifespan,description='Montréal winter route comparison. Demo mode is synthetic; live estimates are not pavement measurements.')
    app.add_middleware(CORSMiddleware, allow_origins=s.cors_origins, allow_methods=['GET','POST'], allow_headers=['Content-Type','Authorization'])
    @app.middleware('http')
    async def no_store(request, call_next):
        response = await call_next(request)
        response.headers['Cache-Control'] = 'no-store'
        return response
    def authorize(authorization:Annotated[str|None,Header()]=None):
        if s.api_token and not hmac.compare_digest(authorization or '',f'Bearer {s.api_token}'):
            raise HTTPException(401,'Invalid or missing app access token.')
    @app.exception_handler(ProviderError)
    async def provider_error(request,exc):
        return JSONResponse(status_code=503,content={'detail':str(exc)})
    @app.exception_handler(httpx.HTTPError)
    async def upstream_error(request,exc):
        # Never return upstream URLs: they can contain API keys.
        return JSONResponse(status_code=502,content={'detail':'An upstream service is unavailable. Check credentials, API access and connectivity.'})
    @app.get('/health')
    def health():
        return {'status':'ok','mode':s.app_mode,'version':'1.0.0'}
    @app.get('/api/v1/config',dependencies=[Depends(authorize)])
    def config():
        return {'mode':s.app_mode,'requires_google_map':s.app_mode=='live','service_area':'Montréal island (simplified service polygon)','score_description':'snow_score: 0–100 exposure index, lower is preferable. ice_condition_score: 0–100 mean ice-condition score, higher is preferable. Unknown data is not scored; recommendations require adequate coverage.'}
    @app.get('/api/v1/places',response_model=list[Place],dependencies=[Depends(authorize)])
    async def places(q:Annotated[str,Query(min_length=2,max_length=300)]):
        if len(q.strip()) < 2: raise HTTPException(422, 'Enter at least two non-space characters.')
        return await app.state.service.places(q.strip())
    @app.get('/api/v1/snow-removal/source', dependencies=[Depends(authorize)])
    async def snow_removal_source():
        provider = app.state.service.removal
        if provider is None:
            return {'mode': 'demo', 'provider': 'synthetic', 'fresh': False,
                    'warning': 'Demo uses synthetic data. Set APP_MODE=live to use the GitHub feed.'}
        await provider.refresh()
        return provider.source_status()
    @app.get('/api/v1/weather',response_model=WeatherResponse,dependencies=[Depends(authorize)])
    async def weather(latitude:Annotated[float,Query(ge=-90,le=90)],longitude:Annotated[float,Query(ge=-180,le=180)]):
        try:return await app.state.service.local_weather(Coordinate(latitude=latitude,longitude=longitude))
        except ValueError as e:raise HTTPException(422,str(e))
    @app.post('/api/v1/routes',response_model=RoutesResponse,dependencies=[Depends(authorize)])
    async def routes(req:RouteRequest):
        try:return await app.state.service.routes(req)
        except ValueError as e:raise HTTPException(422,str(e))
    return app


app=create_app()
