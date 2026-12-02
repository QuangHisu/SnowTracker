"""Prepare public street geometry, not user trip data. Run once before live mode."""

import asyncio
import json

import httpx

from app.config import Settings


async def download():
    settings = Settings()
    async with httpx.AsyncClient(timeout=120, follow_redirects=True) as client:
        url = settings.geobase_url
        if not url:
            response = await client.get(
                "https://donnees.montreal.ca/api/3/action/package_show",
                params={"id": "geobase-double-statique"},
            )
            response.raise_for_status()
            payload = response.json()
            if not payload.get("success"):
                raise ValueError(
                    "City metadata could not be retrieved. Set GEOBASE_URL to the current seasonal GeoJSON download URL."
                )
            resources = [
                r
                for r in payload["result"]["resources"]
                if r.get("format", "").upper() in ("JSON", "GEOJSON")
            ]
            # Do not silently choose an arbitrary winter when several resources are published.
            if len(resources) != 1:
                raise ValueError(
                    "Select the current winter GeoJSON from the seasonal Géobase double dataset and set GEOBASE_URL in .env."
                )
            print("Published geometry:", resources[0].get("name", "Unspecified season"))
            print(
                "Verify this season matches your Planif-Neige data before relying on the matches."
            )
            url = resources[0]["url"]
        response = await client.get(url)
        response.raise_for_status()
        geo = response.json()
        if geo.get("type") != "FeatureCollection" or not geo.get("features"):
            raise ValueError("Expected a nonempty GeoJSON FeatureCollection in WGS84.")
        for feature in geo["features"]:
            props = feature["properties"]
            if props.get("COTE_RUE_ID") is None or props.get("ID_TRC") is None:
                raise ValueError("Geometry must include COTE_RUE_ID and ID_TRC.")
            feature["properties"] = {
                key: props.get(key) for key in ("COTE_RUE_ID", "ID_TRC", "TYPE_F", "NOM_VOIE")
            }
            geometry = feature["geometry"]
            if geometry["type"] not in ("LineString", "MultiLineString"):
                raise ValueError("Expected street-side lines.")
            lines = (
                [geometry["coordinates"]]
                if geometry["type"] == "LineString"
                else geometry["coordinates"]
            )
            if any(
                not (-75 < point[0] < -72 and 44 < point[1] < 47)
                for line in lines
                for point in line
            ):
                raise ValueError(
                    "Expected Montréal WGS84 longitude/latitude, not projected metre coordinates."
                )
        settings.geobase_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = settings.geobase_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(geo, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        tmp.replace(settings.geobase_path)
        print(
            f"Prepared {len(geo['features'])} street sides. Restart the server to load the geometry."
        )


if __name__ == "__main__":
    try:
        asyncio.run(download())
    except (httpx.HTTPError, ValueError, KeyError):
        # Do not print signed URLs or credentials from transport exceptions.
        raise SystemExit(
            "Geometry download failed. Check connectivity and GEOBASE_URL; use the current seasonal WGS84 GeoJSON."
        ) from None
