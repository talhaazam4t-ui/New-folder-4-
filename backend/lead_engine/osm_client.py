"""Free OpenStreetMap Nominatim Geocoder & Overpass API Lead Extractor."""

import asyncio
import json
import logging
from typing import Any, Dict, List, Optional, Tuple

import httpx

from app.voice_os.core.config import get_voice_os_settings
from app.voice_os.core.redis_client import VoiceOsRedisClient, voice_os_redis

logger = logging.getLogger("voice_os.osm_client")

OVERPASS_ENDPOINTS = (
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
)


class OsmClient:
    """Queries free OSM Nominatim and Overpass API mirrors with backoff and Redis caching."""

    def __init__(self, redis_client: Optional[VoiceOsRedisClient] = None) -> None:
        self.redis = redis_client or voice_os_redis

    async def geocode_location(
        self,
        location_query: str,
        *,
        http_client: Optional[httpx.AsyncClient] = None,
    ) -> Tuple[float, float, str]:
        """Resolve city/region query into (lat, lon, country_code) via Nominatim with 24h Redis cache."""
        cache_key = f"osm:geocode:{location_query.strip().lower()}"
        rds = await self.redis._get_client()
        if rds is not None:
            try:
                cached = await rds.get(cache_key)
                if cached:
                    parsed = json.loads(cached)
                    return float(parsed["lat"]), float(parsed["lon"]), str(parsed.get("country_code", "US"))
            except Exception:
                pass

        cfg = get_voice_os_settings()
        headers = {"User-Agent": cfg.osm_user_agent}
        params = {"q": location_query, "format": "jsonv2", "limit": "1", "addressdetails": "1"}
        if http_client is not None:
            resp = await http_client.get("https://nominatim.openstreetmap.org/search", headers=headers, params=params)
        else:
            async with httpx.AsyncClient(timeout=15.0) as client:
                resp = await client.get("https://nominatim.openstreetmap.org/search", headers=headers, params=params)
        resp.raise_for_status()
        results = resp.json()
        if not results:
            raise ValueError(f"Could not geocode location: {location_query}")

        hit = results[0]
        lat = float(hit["lat"])
        lon = float(hit["lon"])
        country_code = str(((hit.get("address") or {}).get("country_code") or "US")).upper()

        if rds is not None:
            try:
                await rds.setex(cache_key, 86400, json.dumps({"lat": lat, "lon": lon, "country_code": country_code}))
            except Exception:
                pass
        return lat, lon, country_code

    def build_overpass_ql(
        self,
        *,
        lat: float,
        lon: float,
        radius_meters: int,
        osm_tags: List[Dict[str, str]],
        max_results: int,
    ) -> str:
        """Build a valid Overpass QL query around (lat, lon) with 25s timeout."""
        clauses: List[str] = []
        for tag in osm_tags:
            k = tag["key"]
            v = tag["value"]
            clauses.append(f'  node["{k}"="{v}"](around:{radius_meters},{lat},{lon});')
            clauses.append(f'  way["{k}"="{v}"](around:{radius_meters},{lat},{lon});')
        union_block = "\n".join(clauses)
        return f"[out:json][timeout:25];\n(\n{union_block}\n);\nout center {max_results};"

    def parse_overpass_elements(
        self,
        elements: List[Dict[str, Any]],
        *,
        country_code: str = "US",
        category: str = "",
    ) -> List[Dict[str, Any]]:
        """Extract clean candidate business dicts from raw Overpass elements."""
        parsed: List[Dict[str, Any]] = []
        for elem in elements:
            tags = elem.get("tags") or {}
            name = str(tags.get("name") or "").strip()
            if not name:
                continue
            street = " ".join(filter(None, [tags.get("addr:housenumber"), tags.get("addr:street")])).strip()
            city = str(tags.get("addr:city") or tags.get("addr:town") or "").strip() or None
            state_or_country = str(tags.get("addr:state") or tags.get("addr:country") or country_code).strip()
            raw_phone = str(tags.get("phone") or tags.get("contact:phone") or "").strip() or None
            website = str(tags.get("website") or tags.get("contact:website") or "").strip() or None
            email = str(tags.get("email") or tags.get("contact:email") or "").strip() or None
            parsed.append(
                {
                    "osm_id": f"{elem.get('type', 'node')}:{elem.get('id')}",
                    "business_name": name,
                    "category": category or str(tags.get("craft") or tags.get("amenity") or tags.get("shop") or "business"),
                    "raw_phone": raw_phone,
                    "website_url": website,
                    "email": email,
                    "address": street or None,
                    "city": city,
                    "state_or_country": state_or_country,
                    "country_code": country_code,
                }
            )
        return parsed

    async def search_businesses(
        self,
        *,
        location_query: str,
        osm_tags: List[Dict[str, str]],
        radius_meters: int = 5000,
        max_results: int = 50,
        category: str = "",
        http_client: Optional[httpx.AsyncClient] = None,
    ) -> List[Dict[str, Any]]:
        """Run Nominatim + Overpass discovery with mirror fallback and exponential backoff."""
        lat, lon, country_code = await self.geocode_location(location_query, http_client=http_client)
        ql = self.build_overpass_ql(
            lat=lat,
            lon=lon,
            radius_meters=radius_meters,
            osm_tags=osm_tags,
            max_results=max_results,
        )
        cfg = get_voice_os_settings()
        headers = {"User-Agent": cfg.osm_user_agent}
        last_err: Optional[Exception] = None

        for attempt in range(3):
            endpoint = OVERPASS_ENDPOINTS[attempt % len(OVERPASS_ENDPOINTS)]
            try:
                if http_client is not None:
                    resp = await http_client.post(endpoint, headers=headers, data={"data": ql})
                else:
                    async with httpx.AsyncClient(timeout=30.0) as client:
                        resp = await client.post(endpoint, headers=headers, data={"data": ql})
                if resp.status_code in (429, 502, 503, 504):
                    raise httpx.HTTPStatusError("Transient Overpass limit", request=resp.request, response=resp)
                resp.raise_for_status()
                elements = (resp.json() or {}).get("elements") or []
                return self.parse_overpass_elements(elements, country_code=country_code, category=category)
            except Exception as exc:
                last_err = exc
                await asyncio.sleep(min(4.0, 0.5 * (2 ** attempt)))

        raise RuntimeError(f"Overpass API failed across mirrors: {last_err}")


osm_client = OsmClient()
