"""Async REST client for self-hosted gosom/google-maps-scraper (MIT) running on 127.0.0.1:8088."""

from __future__ import annotations

import asyncio
import csv
import io
import os
import re
import sys
from typing import Any, Dict, List, Optional

import httpx
import phonenumbers

from app.voice_os.services.outbound_playbooks import get_niche_pitch_hook

# gosom/google-maps-scraper includes full JSON reviews in CSV cells (>128KB),
# so raise Python's csv field size limit safely.
csv.field_size_limit(min(sys.maxsize, 10 * 1024 * 1024))

DEFAULT_GMAPS_SCRAPER_URL = os.getenv("GMAPS_SCRAPER_URL", "http://127.0.0.1:8088").rstrip("/")


def normalize_phone_e164(raw_phone: str, default_region: str = "US") -> Optional[str]:
    """Normalize any local/international phone string into strict E.164 (+14155550199)."""
    cleaned = (raw_phone or "").strip()
    if not cleaned:
        return None
    region = (default_region or "US").strip().upper()[:2]
    try:
        parsed = phonenumbers.parse(cleaned, region)
        if phonenumbers.is_valid_number(parsed):
            return phonenumbers.format_number(parsed, phonenumbers.PhoneNumberFormat.E164)
    except Exception:
        pass
    digits = re.sub(r"\D+", "", cleaned)
    if len(digits) == 10 and region in ("US", "CA"):
        return f"+1{digits}"
    if len(digits) == 11 and digits.startswith("1") and region in ("US", "CA"):
        return f"+{digits}"
    return None


def parse_gmaps_csv_rows(
    csv_text: str,
    *,
    niche: str,
    city: str,
    default_region: str = "US",
    max_results: int = 25,
) -> List[Dict[str, Any]]:
    """Parse gosom/google-maps-scraper CSV output into normalized Voice OS lead dicts."""
    if not csv_text or not csv_text.strip():
        return []
    reader = csv.DictReader(io.StringIO(csv_text))
    niche_hook = get_niche_pitch_hook(niche)
    results: List[Dict[str, Any]] = []
    seen_phones: set[str] = set()

    for row in reader:
        if len(results) >= max_results:
            break
        title = (row.get("title") or row.get("name") or "").strip()
        raw_phone = (row.get("phone") or "").strip()
        phone_e164 = normalize_phone_e164(raw_phone, default_region=default_region)
        if not title or not phone_e164 or phone_e164 in seen_phones:
            continue
        seen_phones.add(phone_e164)

        website = (row.get("website") or "").strip() or None
        raw_emails = (row.get("emails") or row.get("email") or "").strip()
        primary_email: Optional[str] = None
        if raw_emails:
            for part in re.split(r"[,;\s]+", raw_emails):
                candidate = part.strip().strip("[]'\"")
                if "@" in candidate and "." in candidate:
                    primary_email = candidate.lower()
                    break

        category = (row.get("category") or niche or "Local Business").strip()
        address = (row.get("address") or city or "").strip()
        review_rating = (row.get("review_rating") or row.get("rating") or "").strip()
        review_count = (row.get("review_count") or row.get("reviews") or "").strip()

        summary_parts = [
            f"Google Maps verified ({category} in {city}).",
        ]
        if review_rating:
            summary_parts.append(f"Rating: {review_rating}/5 ({review_count or '0'} reviews).")
        if address:
            summary_parts.append(f"Address: {address}.")
        summary_parts.append(f"OPENING HOOK: {niche_hook.get('opening_hook')}")
        summary_parts.append(f"ROI ANCHOR: {niche_hook.get('roi_anchor')}")

        results.append(
            {
                "business_name": title[:160],
                "phone_e164": phone_e164,
                "email": primary_email,
                "website": website,
                "category": category[:100],
                "city": city[:100],
                "address": address[:240],
                "review_rating": review_rating,
                "review_count": review_count,
                "website_summary": " ".join(summary_parts)[:1000],
                "niche_hook": niche_hook.get("niche"),
            }
        )
    return results


class GmapsScraperClient:
    """Async client for gosom/google-maps-scraper Web/REST API."""

    def __init__(self, base_url: Optional[str] = None) -> None:
        self.base_url = (base_url or os.getenv("GMAPS_SCRAPER_URL") or DEFAULT_GMAPS_SCRAPER_URL).rstrip("/")

    async def check_health(self) -> Dict[str, Any]:
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                resp = await client.get(f"{self.base_url}/api/v1/jobs")
            return {"reachable": resp.status_code == 200, "status_code": resp.status_code, "url": self.base_url}
        except Exception as exc:
            return {"reachable": False, "error": str(exc)[:180], "url": self.base_url}

    async def discover_businesses(
        self,
        *,
        niche: str,
        city: str,
        country_code: str = "US",
        depth: int = 1,
        extract_emails: bool = True,
        max_results: int = 20,
        max_time_sec: int = 75,
    ) -> Dict[str, Any]:
        query = f"{niche.strip()} in {city.strip()}"
        payload = {
            "name": f"{niche.strip()} {city.strip()}"[:80],
            "keywords": [query],
            "lang": "en",
            "depth": max(1, min(int(depth), 3)),
            "email": bool(extract_emails),
            "max_time": max(30, min(int(max_time_sec), 300)),
        }

        async with httpx.AsyncClient(timeout=20.0) as client:
            create_resp = await client.post(f"{self.base_url}/api/v1/jobs", json=payload)
            if create_resp.status_code not in (200, 201):
                raise RuntimeError(f"gmaps-scraper create job failed ({create_resp.status_code}): {create_resp.text[:240]}")
            job_data = create_resp.json()
            job_id = str(job_data.get("id") or job_data.get("ID") or "").strip()
            if not job_id:
                raise RuntimeError("gmaps-scraper did not return a job id")

            status_val = "pending"
            leads: List[Dict[str, Any]] = []
            # gosom writes its CSV only once the job reaches 'ok' (often 65-95s with email=true),
            # so give poll_budget enough headroom past max_time to harvest all discovered leads.
            poll_budget = min(float(payload["max_time"]) + 40.0, 125.0)
            deadline = asyncio.get_running_loop().time() + poll_budget
            while asyncio.get_running_loop().time() < deadline:
                poll_resp = await client.get(f"{self.base_url}/api/v1/jobs/{job_id}")
                if poll_resp.status_code == 200:
                    info = poll_resp.json()
                    status_val = str(info.get("Status") or info.get("status") or "").lower()
                    if status_val in ("ok", "failed"):
                        break
                # Check incremental CSV while working so we can return early once max_results are ready
                if status_val == "working":
                    partial_resp = await client.get(f"{self.base_url}/api/v1/jobs/{job_id}/download")
                    if partial_resp.status_code == 200 and partial_resp.text.strip():
                        leads = parse_gmaps_csv_rows(
                            partial_resp.text,
                            niche=niche,
                            city=city,
                            default_region=country_code,
                            max_results=max_results,
                        )
                        if len(leads) >= max_results:
                            break
                await asyncio.sleep(3.0)

            if status_val == "failed":
                raise RuntimeError(f"gmaps-scraper job {job_id} failed")

            if len(leads) < max_results:
                dl_resp = await client.get(f"{self.base_url}/api/v1/jobs/{job_id}/download")
                if dl_resp.status_code == 200 and dl_resp.text.strip():
                    leads = parse_gmaps_csv_rows(
                        dl_resp.text,
                        niche=niche,
                        city=city,
                        default_region=country_code,
                        max_results=max_results,
                    )

        return {"job_id": job_id, "query": query, "status": status_val, "leads": leads}


gmaps_scraper_client = GmapsScraperClient()
