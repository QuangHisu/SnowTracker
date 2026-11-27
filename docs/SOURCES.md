# Official references

GitHub source reviewed November 26, 2026. The original Google/GeoMet/geometry references below were reviewed November 9, 2026. Google still requires credentials and live acceptance testing.

## Google

- Routes API alternative routes (default plus up to three alternatives): https://developers.google.com/maps/documentation/routes/alternative-routes
- `computeRoutes`, route legs, step geometry and navigation instructions: https://developers.google.com/maps/documentation/routes/reference/rest/v2/TopLevel/computeRoutes
- Geocoding requests: https://developers.google.com/maps/documentation/geocoding/requests-geocoding
- Routes display/attribution requirements: https://developers.google.com/maps/documentation/routes/policies

Keep Google Maps attribution and use an appropriate Google map when displaying live Google routes. API keys remain on the backend.

## Ville de Montréal

- Planif-Neige dataset: https://donnees.montreal.ca/dataset/deneigement
- Official dataset mirrored on Données Québec: https://www.donneesquebec.ca/recherche/dataset/vmtl-deneigement
- Production SOAP endpoint: https://servicesenligne2.ville.montreal.qc.ca/api/infoneige/InfoneigeWebService
- API specification (status codes, SOAP request, five-minute interval): https://donnees.montreal.ca/fr/dataset/1060866e-1a19-4ded-8273-0e01fec3df6f/resource/34fbca5a-eea6-4fba-9745-188049334fea/download/planifneigeapispecificationsrev19octobre2015.pdf
- Seasonal street-side dataset: https://donnees.montreal.ca/dataset/geobase-double-statique
- Dataset metadata API: https://donnees.montreal.ca/api/3/action/package_show?id=geobase-double-statique
- Official municipal metadata through ARTM (explains seasonal snapshot and street-side identifiers): https://donnees.artm.quebec/catalogue/dataset/geobase-double-statique
- City explanation of snow-loading information: https://montreal.ca/services/carte-des-operations-de-deneigement

This build reads the public GitHub JSON mirror; it does not call the token-protected municipal status endpoint. The SOAP specification is retained as a reference for the original data semantics. Geometry attribution: © Ville de Montréal, Géobase double, Creative Commons Attribution 4.0 International, https://creativecommons.org/licenses/by/4.0/. The downloader reduces properties to street-side ID, road-segment ID, street name/type and geometry. No municipal geometry is bundled in this archive; download the appropriate seasonal copy before live street matching.

## Environment and Climate Change Canada

- MSC GeoMet overview: https://eccc-msc.github.io/open-data/msc-geomet/readme_en/
- OGC API documentation: https://eccc-msc.github.io/open-data/msc-geomet/ogc_api_en/
- Daily station collection: https://api.weather.gc.ca/collections/climate-daily?f=json
- Collection schema: https://api.weather.gc.ca/collections/climate-daily/schema?f=html
- Daily observations: https://api.weather.gc.ca/collections/climate-daily/items?f=json
- Climate glossary / measurement definitions: https://climate.weather.gc.ca/glossary_e.html
- Open Government Licence – Canada: https://open.canada.ca/en/open-government-licence-canada

Contains information from ECCC's public MSC GeoMet services; no government endorsement is implied. Station snow on ground is not a street-pavement measurement. The current-condition/since-6-am prototype widgets are not backed by the daily collection.

## Development and testing

- FastAPI first steps: https://fastapi.tiangolo.com/tutorial/first-steps/
- Thunder Client getting started / collection formats: https://docs.thunderclient.com/get-started
- Thunder Client settings and new-request action: https://docs.thunderclient.com/features/common

## Active snow-removal source

- Repository: https://github.com/ludodefgh/planif-neige-public-api
- Feed: https://raw.githubusercontent.com/ludodefgh/planif-neige-public-api/main/data/planif-neige.json
- Metadata: https://github.com/ludodefgh/planif-neige-public-api/blob/main/data/planif-neige-metadata.json
- Publisher: https://github.com/ludodefgh/planif-neige-public-api/blob/main/scripts/fetch_planif_neige.py
- Workflow: https://github.com/ludodefgh/planif-neige-public-api/blob/main/.github/workflows/fetch-data.yml

On November 26, 2026 the feed reported generated_at=2026-05-07T13:19:05.718805
with planifications=[]. Metadata reported zero records and no active operation.
The scheduled workflow trigger was commented out. These observations describe
source availability at inspection time, not guaranteed future availability.

This is an unofficial community mirror of municipal data. Original municipal
attribution remains in API responses. The adapter was implemented against the
published JSON contract; no repository code is bundled.
