"""Async OSM + Website Enrichment Discovery Worker (never auto-dials discovered leads)."""

import asyncio
import json
import logging
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from app.voice_os.core.redis_client import voice_os_redis
from app.voice_os.core.supabase_client import SupabaseRestClient, get_service_supabase_client
from lead_engine.osm_client import OsmClient, osm_client
from lead_engine.osm_taxonomy import resolve_osm_tags
from lead_engine.web_enricher import enrich_business_website, normalize_phone_e164

logger = logging.getLogger("voice_os.discovery_worker")


class DiscoveryWorker:
    """Consumes queue:lead_discovery, runs OSM + ethical enricher, and saves status='new' leads."""

    QUEUE_KEY = "queue:lead_discovery"
    PROCESSING_KEY = "queue:lead_discovery:processing"
    DLQ_KEY = "queue:lead_discovery:dlq"

    async def _is_on_dnc(self, db: SupabaseRestClient, tenant_id: str, phone_e164: str) -> bool:
        try:
            res = await db.rpc("vos_is_phone_on_dnc", {"p_tenant_id": tenant_id, "p_phone_e164": phone_e164})
            if isinstance(res, bool):
                return res
        except Exception:
            pass
        rows = await db.select("vos_dnc_registry", filters={"phone_e164": phone_e164}, limit=20)
        return any(r.get("tenant_id") in (None, tenant_id) for r in rows)

    async def process_job(
        self,
        job_payload: Dict[str, Any],
        *,
        service_db: Optional[SupabaseRestClient] = None,
        osm: Optional[OsmClient] = None,
    ) -> Dict[str, Any]:
        """Execute one queued discovery job cleanly."""
        db = service_db or get_service_supabase_client()
        osm_svc = osm or osm_client

        job_id = str(job_payload.get("job_id") or "").strip()
        job = await db.select_one("vos_lead_discovery_jobs", filters={"id": job_id})
        if not job:
            return {"processed": False, "reason": "job_not_found"}

        tenant_id = str(job["tenant_id"])
        tenant_cfg = await db.select_one("vos_tenant_configs", filters={"tenant_id": tenant_id})
        if not tenant_cfg or not bool(tenant_cfg.get("lead_gen_enabled")) or tenant_cfg.get("status") != "active":
            await db.update(
                "vos_lead_discovery_jobs",
                {"status": "failed", "error_message": "Enterprise tier required for lead discovery"},
                filters={"id": job_id},
            )
            return {"processed": False, "reason": "enterprise_tier_required"}

        await db.update(
            "vos_lead_discovery_jobs",
            {"status": "running", "started_at": datetime.now(timezone.utc).isoformat()},
            filters={"id": job_id},
        )

        try:
            osm_tags = list(job.get("osm_tags") or resolve_osm_tags(str(job["niche_keyword"])))
            raw_candidates = await osm_svc.search_businesses(
                location_query=str(job["location_query"]),
                osm_tags=osm_tags,
                radius_meters=int(job.get("radius_meters") or 5000),
                max_results=int(job.get("max_results") or 50),
                category=str(job["niche_keyword"]),
            )

            sem = asyncio.Semaphore(5)

            async def _enrich_one(cand: Dict[str, Any]) -> Dict[str, Any]:
                out = dict(cand)
                region = str(cand.get("country_code") or "US")
                phone = normalize_phone_e164(cand.get("raw_phone"), region)
                email = cand.get("email")
                summary = None
                if bool(job.get("enrich_websites", True)) and cand.get("website_url"):
                    async with sem:
                        web = await enrich_business_website(str(cand["website_url"]), default_region=region)
                        phone = phone or web.get("phone_e164")
                        email = email or web.get("email")
                        summary = web.get("website_summary")
                out["phone_e164"] = phone
                out["email"] = email
                out["website_summary"] = summary
                return out

            enriched = await asyncio.gather(*(_enrich_one(c) for c in raw_candidates))

            existing_leads = await db.select(
                "vos_leads",
                columns="phone_e164",
                filters={"tenant_id": tenant_id},
                limit=5000,
            )
            existing_phones = {str(r["phone_e164"]) for r in existing_leads if r.get("phone_e164")}

            found_count = len(enriched)
            with_phone = 0
            duplicates_skipped = 0

            for item in enriched:
                phone = item.get("phone_e164")
                if not phone:
                    continue
                with_phone += 1
                if phone in existing_phones or await self._is_on_dnc(db, tenant_id, phone):
                    duplicates_skipped += 1
                    continue

                existing_phones.add(phone)
                await db.insert(
                    "vos_leads",
                    {
                        "tenant_id": tenant_id,
                        "campaign_id": job.get("campaign_id"),
                        "business_name": item["business_name"],
                        "phone_e164": phone,
                        "website_url": item.get("website_url"),
                        "email": item.get("email"),
                        "website_summary": item.get("website_summary"),
                        "address": item.get("address"),
                        "city": item.get("city"),
                        "state_or_country": item.get("state_or_country"),
                        "category": item.get("category"),
                        "source": "osm_overpass",
                        "status": "new",  # Strict Human Approval Gate: NEVER auto-queue!
                        "dnc_flag": False,
                    },
                )

            await db.update(
                "vos_lead_discovery_jobs",
                {
                    "status": "completed",
                    "leads_found_count": found_count,
                    "leads_with_phone_count": with_phone,
                    "duplicates_skipped_count": duplicates_skipped,
                    "completed_at": datetime.now(timezone.utc).isoformat(),
                },
                filters={"id": job_id},
            )
            return {
                "processed": True,
                "leads_found": found_count,
                "leads_with_phone": with_phone,
                "duplicates_skipped": duplicates_skipped,
            }
        except Exception as exc:
            await db.update(
                "vos_lead_discovery_jobs",
                {"status": "failed", "error_message": str(exc), "completed_at": datetime.now(timezone.utc).isoformat()},
                filters={"id": job_id},
            )
            return {"processed": False, "reason": "discovery_failed", "error": str(exc)}

    async def run_forever(self, poll_timeout: int = 5) -> None:
        """Consume queue:lead_discovery using reliable Redis BLMOVE."""
        while True:
            client = await voice_os_redis._get_client()
            if client is None:
                await asyncio.sleep(poll_timeout)
                continue
            raw = None
            try:
                raw = await client.blmove(self.QUEUE_KEY, self.PROCESSING_KEY, timeout=poll_timeout, src="LEFT", dest="RIGHT")
                if not raw:
                    continue
                await self.process_job(json.loads(raw))
                await client.lrem(self.PROCESSING_KEY, 1, raw)
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                logger.error("DiscoveryWorker error", extra={"error": str(exc)})
                if raw:
                    await client.lrem(self.PROCESSING_KEY, 1, raw)
                    await client.rpush(self.DLQ_KEY, raw)
                await asyncio.sleep(2)


discovery_worker = DiscoveryWorker()
