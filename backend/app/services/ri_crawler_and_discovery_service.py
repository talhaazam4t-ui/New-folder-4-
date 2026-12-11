"""Native Client Discovery Engine & Multi-Page Business Research Crawler.

Capabilities:
1. Multi-Source Native Discovery:
   - OpenStreetMap (Overpass API + Nominatim fallback) across global + Pakistan cities and healthcare/legal/B2B categories.
   - CMS NPI Official US Federal Public Registry API (`https://npiregistry.cms.hhs.gov/api/?version=2.1`) for US dental, dermatology, plastic surgery, fertility, orthopedic, and medical practices.
   - User-provided business lists and URLs.
   - Never invents synthetic businesses or fake contacts.
2. Multi-Page Native Web Crawler:
   - Crawls Homepage, About, Services, Contact, Pricing, Booking, Careers, Locations, Blog, Announcements.
   - Uses HTTPX + BeautifulSoup with optional Playwright headless rendering for JS pages.
   - Enforces SSRF protection, hop-by-hop redirect validation, robots.txt compliance, domain scoping, crawl depth, page limits, rate limiting, and deduplication.
3. Structured Evidence Ledger:
   - Keeps verified facts (`kind="fact"`), extracted observations (`kind="observation"`), and AI inferences (`kind="inference"`) strictly separated in `ri_evidence`.
"""

import asyncio
import re
import urllib.parse
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Set, Tuple

import httpx
from app.core.logging import logger
from app.database.models.lead_hunter import HunterLead
from app.database.models.revenue_intel import RiEvidence
from app.services.ri_network_safety import (
    USER_AGENT,
    check_domain_mx_records,
    check_robots_txt_permission,
    hash_evidence_value,
    normalize_phone_e164,
    safe_fetch_url,
    validate_safe_public_url,
)
from bs4 import BeautifulSoup
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession


EXTENDED_CITY_COORDS: Dict[str, Tuple[float, float]] = {
    # North America
    "New York": (40.7128, -74.0060),
    "Los Angeles": (34.0522, -118.2437),
    "Houston": (29.7604, -95.3698),
    "Miami": (25.7617, -80.1918),
    "Chicago": (41.8781, -87.6298),
    "Dallas": (32.7767, -96.7970),
    "Atlanta": (33.7490, -84.3880),
    "Toronto": (43.6532, -79.3832),
    "Vancouver": (49.2827, -123.1207),
    # UK & Europe
    "London": (51.5074, -0.1278),
    "Manchester": (53.4808, -2.2426),
    "Birmingham": (52.4862, -1.8904),
    "Dublin": (53.3498, -6.2603),
    "Berlin": (52.5200, 13.4050),
    # GCC
    "Dubai": (25.2048, 55.2708),
    "Abu Dhabi": (24.4539, 54.3773),
    "Riyadh": (24.7136, 46.6753),
    # APAC
    "Sydney": (-33.8688, 151.2093),
    "Melbourne": (-37.8136, 144.9631),
    "Singapore": (1.3521, 103.8198),
    # Pakistan
    "Karachi": (24.8607, 67.0011),
    "Lahore": (31.5204, 74.3587),
    "Islamabad": (33.6844, 73.0479),
    "Rawalpindi": (33.5651, 73.0169),
    "Faisalabad": (31.4504, 73.1350),
}

EXTENDED_CATEGORY_OSM_TAGS: Dict[str, List[Tuple[str, str]]] = {
    "Dental Clinic": [("amenity", "dentist"), ("healthcare", "dentist")],
    "Dental Implants": [("amenity", "dentist"), ("healthcare", "dentist")],
    "Medical Clinic": [("amenity", "clinic"), ("healthcare", "clinic"), ("amenity", "doctors")],
    "Dermatology Clinic": [("healthcare:speciality", "dermatology"), ("amenity", "clinic"), ("amenity", "doctors")],
    "Cosmetic Surgery": [("healthcare:speciality", "plastic_surgery"), ("amenity", "clinic")],
    "Fertility Center": [("healthcare:speciality", "gynaecology"), ("amenity", "clinic")],
    "Orthopedics": [("healthcare:speciality", "orthopaedics"), ("amenity", "clinic"), ("healthcare", "physiotherapist")],
    "Law Firm": [("office", "lawyer"), ("office", "notary")],
    "Personal Injury Law": [("office", "lawyer")],
    "Family Law": [("office", "lawyer")],
    "Accounting & CPA": [("office", "accountant"), ("office", "tax_advisor")],
    "Real Estate Agency": [("office", "estate_agent")],
    "Veterinary Clinic": [("amenity", "veterinary")],
}

CMS_NPI_TAXONOMY_DESCRIPTIONS: Dict[str, str] = {
    "Dental Clinic": "Dentist",
    "Dental Implants": "Dentist",
    "Dermatology Clinic": "Dermatology",
    "Cosmetic Surgery": "Plastic Surgery",
    "Fertility Center": "Obstetrics & Gynecology",
    "Orthopedics": "Orthopaedic Surgery",
    "Medical Clinic": "Internal Medicine",
}

COUNTRY_TIMEZONE_MAP: Dict[str, str] = {
    "UAE": "Asia/Dubai",
    "UNITED ARAB EMIRATES": "Asia/Dubai",
    "AE": "Asia/Dubai",
    "PAKISTAN": "Asia/Karachi",
    "PK": "Asia/Karachi",
    "SAUDI ARABIA": "Asia/Riyadh",
    "SA": "Asia/Riyadh",
    "UK": "Europe/London",
    "UNITED KINGDOM": "Europe/London",
    "GB": "Europe/London",
    "IRELAND": "Europe/Dublin",
    "GERMANY": "Europe/Berlin",
    "SINGAPORE": "Asia/Singapore",
    "AUSTRALIA": "Australia/Sydney",
    "CANADA": "America/Toronto",
    "USA": "America/New_York",
    "UNITED STATES": "America/New_York",
    "US": "America/New_York",
}


def _resolve_timezone(country: str, city: str) -> str:
    c_key = (country or "").strip().upper()
    if c_key in COUNTRY_TIMEZONE_MAP:
        return COUNTRY_TIMEZONE_MAP[c_key]
    city_l = (city or "").strip().lower()
    if city_l in ("dubai", "abu dhabi"):
        return "Asia/Dubai"
    if city_l in ("karachi", "lahore", "islamabad", "rawalpindi", "faisalabad"):
        return "Asia/Karachi"
    if city_l in ("london", "manchester", "birmingham"):
        return "Europe/London"
    return "UTC"


US_CITY_STATES: Dict[str, str] = {
    "New York": "NY",
    "Los Angeles": "CA",
    "Houston": "TX",
    "Dallas": "TX",
    "Miami": "FL",
    "Chicago": "IL",
    "Atlanta": "GA",
}

PAGE_SECTION_KEYWORDS: Dict[str, Tuple[str, ...]] = {
    "about": ("about", "our-story", "who-we-are", "team", "doctors", "attorneys", "partners"),
    "services": ("service", "treatment", "practice-area", "specialt", "procedure", "solutions"),
    "contact": ("contact", "get-in-touch", "reach-us", "enquiry", "inquiry"),
    "pricing": ("pricing", "price", "fee", "cost", "insurance", "packages", "plans"),
    "booking": ("book", "appointment", "schedule", "consultation", "reserve"),
    "careers": ("career", "jobs", "hiring", "join-us", "vacanc"),
    "locations": ("location", "branch", "clinic", "office", "find-us"),
    "blog": ("blog", "news", "insights", "articles"),
    "announcements": ("press", "announcement", "media", "updates"),
}

BOOKING_PROVIDERS: Dict[str, str] = {
    "calendly.com": "Calendly",
    "cal.com": "Cal.com",
    "zocdoc.com": "Zocdoc",
    "doctolib.": "Doctolib",
    "acuityscheduling.com": "Acuity Scheduling",
    "Jane.app": "JaneApp",
    "janeapp.com": "JaneApp",
    "nexhealth.com": "NexHealth",
    "localmed.com": "LocalMed",
    "SimplePractice": "SimplePractice",
    "mindbodyonline.com": "Mindbody",
    "setmore.com": "Setmore",
    "square.site": "Square Appointments",
    "fresha.com": "Fresha",
    "hotdoc.com.au": "HotDoc",
    "healthengine.com.au": "HealthEngine",
    "marham.pk": "Marham",
    "oladoc.com": "Oladoc",
}

CHAT_SUPPORT_WIDGETS: Dict[str, str] = {
    "intercom": "Intercom",
    "tidio": "Tidio",
    "tawk.to": "Tawk.to",
    "crisp.chat": "Crisp",
    "zendesk": "Zendesk",
    "drift.com": "Drift",
    "livechatinc": "LiveChat",
    "hubspot": "HubSpot Chat",
    "freshchat": "Freshchat",
    "podium.com": "Podium",
    "birdeye.com": "Birdeye",
    "weave": "Weave",
}

EMAIL_REGEX = re.compile(r"[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,12}")
PHONE_REGEX = re.compile(r"(?:(?:\+|00)\d{1,3}[\s.\-]?)?(?:\(?\d{2,4}\)?[\s.\-]?\d{3,4}[\s.\-]?\d{3,5})")
HOURS_REGEX = re.compile(
    r"(?:mon|tue|wed|thu|fri|sat|sun)[a-z,\s\-–to]*(?:\d{1,2}(?::\d{2})?\s*(?:am|pm)?\s*[\-–to]+\s*\d{1,2}(?::\d{2})?\s*(?:am|pm)?)",
    re.IGNORECASE,
)


class RiCrawlerAndDiscoveryService:
    """Native multi-source prospect discovery and multi-page website research engine."""

    async def discover_businesses(
        self,
        session: AsyncSession,
        tenant_id: uuid.UUID,
        country: str,
        city: str,
        category: str,
        specialty: Optional[str] = None,
        neighborhood: Optional[str] = None,
        keywords: Optional[str] = None,
        require_website: bool = False,
        require_phone: bool = False,
        max_results: int = 15,
        user_supplied_items: Optional[List[Dict[str, Any]]] = None,
        crawl_websites: bool = True,
        max_pages_per_site: int = 4,
    ) -> Dict[str, Any]:
        """Discover real businesses from permitted native sources, deduplicate, and optionally crawl websites."""
        raw_candidates: List[Dict[str, Any]] = []
        source_breakdown: Dict[str, int] = {}

        # 1. User-supplied items / URLs (always first priority when provided)
        if user_supplied_items:
            for item in user_supplied_items:
                name = str(item.get("business_name") or item.get("name") or "").strip()
                website = str(item.get("website") or item.get("url") or "").strip()
                if not name and website:
                    parsed = urllib.parse.urlsplit(website if "://" in website else f"https://{website}")
                    name = (parsed.hostname or website).replace("www.", "").split(".")[0].title()
                if not name:
                    continue
                raw_candidates.append(
                    {
                        "external_ref": f"user_{hash_evidence_value(name + website)[:16]}",
                        "name": name,
                        "address": item.get("address") or f"{neighborhood + ', ' if neighborhood else ''}{city}, {country}",
                        "phone": item.get("phone"),
                        "email": item.get("email"),
                        "website": website or None,
                        "opening_hours": item.get("working_hours"),
                        "source": "user_provided",
                        "evidence_url": website or "user_supplied_import",
                    }
                )
            source_breakdown["user_provided"] = len(raw_candidates)

        # 2. OpenStreetMap Overpass + Nominatim (when no user-supplied batch was provided)
        if not user_supplied_items and len(raw_candidates) < max_results:
            osm_rows = await self._discover_from_osm(
                category=category,
                specialty=specialty,
                city=city,
                country=country,
                neighborhood=neighborhood,
                keywords=keywords,
                max_results=max_results * 2,
            )
            raw_candidates.extend(osm_rows)
            source_breakdown["openstreetmap_live"] = len(osm_rows)

        # 3. Official US Federal CMS NPI Registry API (for US healthcare/dental/dermatology/fertility/orthopedics)
        is_us = country.strip().upper() in ("USA", "US", "UNITED STATES")
        is_health = any(
            k in (category + " " + (specialty or "")).lower()
            for k in ("dental", "dentist", "clinic", "medical", "dermatol", "cosmetic", "plastic", "fertility", "orthop", "doctor", "health")
        )
        if not user_supplied_items and is_us and is_health and len(raw_candidates) < max_results * 2:
            npi_rows = await self._discover_from_cms_npi(
                category=category,
                specialty=specialty,
                city=city,
                max_results=max_results,
            )
            raw_candidates.extend(npi_rows)
            source_breakdown["cms_npi_registry_live"] = len(npi_rows)

        # Deduplicate against existing tenant leads and within batch
        existing_res = await session.execute(
            select(HunterLead.business_name, HunterLead.website, HunterLead.phone).where(HunterLead.tenant_id == tenant_id)
        )
        seen_names: Set[str] = set()
        seen_domains: Set[str] = set()
        for b_name, b_web, _ in existing_res.all():
            if b_name:
                seen_names.add(b_name.strip().lower())
            if b_web:
                dom = self._extract_domain(b_web)
                if dom:
                    seen_domains.add(dom)

        ingested_leads: List[HunterLead] = []
        skipped_filters = 0

        for cand in raw_candidates:
            if len(ingested_leads) >= max_results:
                break
            c_name = str(cand.get("name") or "").strip()
            if not c_name or c_name.lower() in seen_names:
                continue
            c_web = cand.get("website")
            c_dom = self._extract_domain(c_web) if c_web else None
            if c_dom and c_dom in seen_domains:
                continue

            phone_info = normalize_phone_e164(cand.get("phone"), country=country)
            if require_website and not c_web:
                skipped_filters += 1
                continue
            if require_phone and not (phone_info["e164"] or cand.get("phone")):
                skipped_filters += 1
                continue

            seen_names.add(c_name.lower())
            if c_dom:
                seen_domains.add(c_dom)

            lead = HunterLead(
                tenant_id=tenant_id,
                google_place_id=cand.get("external_ref"),
                business_name=c_name[:255],
                owner_name=cand.get("owner_name"),
                owner_title=cand.get("owner_title"),
                country=country,
                city=city,
                timezone=_resolve_timezone(country, city),
                category=specialty or category,
                address=str(cand.get("address") or f"{city}, {country}")[:500],
                phone=phone_info["e164"] or (str(cand.get("phone"))[:60] if cand.get("phone") else None),
                email=cand.get("email"),
                email_verified=False,
                website=c_web,
                working_hours=cand.get("opening_hours"),
                lead_source=cand.get("source", "openstreetmap_live"),
                status="new",
                pipeline_stage="new_lead",
                metadata_={
                    "neighborhood": neighborhood,
                    "specialty": specialty or category,
                    "phone_normalization": phone_info,
                    "discovery_evidence_url": cand.get("evidence_url"),
                    "discovered_at": datetime.now(timezone.utc).isoformat(),
                },
            )
            session.add(lead)
            await session.flush()

            # Record initial discovery fact evidence
            await self.record_evidence(
                session=session,
                tenant_id=tenant_id,
                lead_id=lead.id,
                kind="fact",
                field="business_identity",
                value=f"{c_name} ({lead.address})",
                evidence_url=cand.get("evidence_url"),
                source_type=cand.get("source", "public_directory"),
                method="api_or_registry_lookup",
                confidence=0.95,
            )
            if lead.phone:
                await self.record_evidence(
                    session=session,
                    tenant_id=tenant_id,
                    lead_id=lead.id,
                    kind="fact",
                    field="public_phone",
                    value=f"{lead.phone} (format_valid={phone_info['format_valid']}, verified=False)",
                    evidence_url=cand.get("evidence_url"),
                    source_type=cand.get("source", "public_directory"),
                    method="e164_normalization",
                    confidence=0.85,
                )

            ingested_leads.append(lead)

        await session.commit()

        # Optional multi-page crawl for discovered leads that have a website
        crawled_count = 0
        if crawl_websites:
            for lead in ingested_leads:
                if lead.website:
                    await self.crawl_business_website(
                        session=session,
                        tenant_id=tenant_id,
                        lead=lead,
                        max_pages=max_pages_per_site,
                    )
                    crawled_count += 1

        return {
            "discovered_count": len(ingested_leads),
            "crawled_websites_count": crawled_count,
            "raw_candidates_evaluated": len(raw_candidates),
            "skipped_by_filters": skipped_filters,
            "source_breakdown": source_breakdown,
            "lead_ids": [str(l.id) for l in ingested_leads],
        }

    async def _discover_from_osm(
        self,
        category: str,
        specialty: Optional[str],
        city: str,
        country: str,
        neighborhood: Optional[str],
        keywords: Optional[str],
        max_results: int = 20,
    ) -> List[Dict[str, Any]]:
        """Query OpenStreetMap Overpass API with Nominatim fallback."""
        coords = EXTENDED_CITY_COORDS.get(city.strip(), (40.7128, -74.0060))
        tags = EXTENDED_CATEGORY_OSM_TAGS.get(
            category.strip(),
            [("amenity", "clinic"), ("amenity", "dentist"), ("office", "lawyer"), ("office", "company")],
        )
        lat, lon = coords
        clauses = "\n".join(f'  nwr["{k}"="{v}"]["name"](around:15000,{lat},{lon});' for k, v in tags)
        ql = f"[out:json][timeout:7];\n(\n{clauses}\n);\nout center tags {min(80, max_results * 3)};"

        results: List[Dict[str, Any]] = []
        headers = {"User-Agent": USER_AGENT}
        overpass_urls = (
            "https://overpass-api.de/api/interpreter",
            "https://overpass.kumi.systems/api/interpreter",
        )

        async with httpx.AsyncClient(timeout=9.0) as client:
            for endpoint in overpass_urls:
                try:
                    resp = await client.post(endpoint, data={"data": ql}, headers=headers)
                    if resp.status_code != 200:
                        continue
                    elements = list((resp.json() or {}).get("elements") or [])
                    seen = set()
                    for el in elements:
                        el_tags = el.get("tags") or {}
                        name = str(el_tags.get("name") or "").strip()
                        if not name or name.lower() in seen:
                            continue
                        seen.add(name.lower())
                        osm_type = el.get("type", "node")
                        osm_id = el.get("id", len(results))
                        website = el_tags.get("website") or el_tags.get("contact:website") or el_tags.get("url")
                        if website and not str(website).startswith(("http://", "https://")):
                            website = f"https://{website}"
                        phone = el_tags.get("phone") or el_tags.get("contact:phone")
                        email = el_tags.get("email") or el_tags.get("contact:email")
                        addr_parts = [
                            el_tags.get("addr:housenumber"),
                            el_tags.get("addr:street"),
                            el_tags.get("addr:suburb") or neighborhood,
                            el_tags.get("addr:city") or city,
                            country,
                        ]
                        address = ", ".join(str(p).strip() for p in addr_parts if p and str(p).strip())
                        results.append(
                            {
                                "external_ref": f"osm_{osm_type}_{osm_id}",
                                "name": name,
                                "address": address or f"{city}, {country}",
                                "phone": phone,
                                "email": email,
                                "website": website,
                                "opening_hours": el_tags.get("opening_hours"),
                                "source": "openstreetmap_live",
                                "evidence_url": f"https://www.openstreetmap.org/{osm_type}/{osm_id}",
                            }
                        )
                    if results:
                        break
                except Exception as exc:
                    logger.debug("OSM Overpass query failed", endpoint=endpoint, error=str(exc))

            # Nominatim backup / supplement
            if len(results) < max_results:
                q_terms = [
                    f"{specialty or category} {neighborhood or ''} {city} {country}".strip(),
                    f"{category} {city}",
                ]
                if keywords:
                    q_terms.insert(0, f"{keywords} {city} {country}")
                seen_names = {r["name"].lower() for r in results}
                for q in q_terms:
                    try:
                        nom = await client.get(
                            "https://nominatim.openstreetmap.org/search",
                            params={"q": q, "format": "jsonv2", "addressdetails": 1, "extratags": 1, "limit": 25},
                            headers=headers,
                        )
                        if nom.status_code != 200:
                            continue
                        for item in nom.json() or []:
                            ext = item.get("extratags") or {}
                            disp = str(item.get("display_name") or "")
                            name = str(item.get("name") or disp.split(",")[0]).strip()
                            if not name or name.lower() in seen_names or name.lower() == city.lower():
                                continue
                            seen_names.add(name.lower())
                            website = ext.get("website") or ext.get("contact:website") or ext.get("url")
                            if website and not str(website).startswith(("http://", "https://")):
                                website = f"https://{website}"
                            osm_type = item.get("osm_type", "node")
                            osm_id = item.get("osm_id", len(results))
                            results.append(
                                {
                                    "external_ref": f"nom_{osm_type}_{osm_id}",
                                    "name": name,
                                    "address": disp[:400] or f"{city}, {country}",
                                    "phone": ext.get("phone") or ext.get("contact:phone"),
                                    "email": ext.get("email") or ext.get("contact:email"),
                                    "website": website,
                                    "opening_hours": ext.get("opening_hours"),
                                    "source": "openstreetmap_nominatim",
                                    "evidence_url": f"https://www.openstreetmap.org/{osm_type}/{osm_id}",
                                }
                            )
                    except Exception as exc:
                        logger.debug("Nominatim query failed", query=q, error=str(exc))

        return results[:max_results]

    async def _discover_from_cms_npi(
        self,
        category: str,
        specialty: Optional[str],
        city: str,
        max_results: int = 15,
    ) -> List[Dict[str, Any]]:
        """Query the official US Federal CMS NPPES NPI Registry public API (organizational providers)."""
        tax_desc = CMS_NPI_TAXONOMY_DESCRIPTIONS.get(category, specialty or "Clinic")
        state = US_CITY_STATES.get(city.strip(), "")
        params: Dict[str, Any] = {
            "version": "2.1",
            "enumeration_type": "NPI-2",  # Organizations / clinics
            "taxonomy_description": tax_desc,
            "city": city.strip(),
            "limit": min(40, max_results * 2),
        }
        if state:
            params["state"] = state

        out: List[Dict[str, Any]] = []
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                resp = await client.get(
                    "https://npiregistry.cms.hhs.gov/api/",
                    params=params,
                    headers={"User-Agent": USER_AGENT},
                )
                if resp.status_code != 200:
                    return []
                data = resp.json() or {}
                for row in data.get("results") or []:
                    npi = str(row.get("number") or "")
                    basic = row.get("basic") or {}
                    org_name = str(basic.get("organization_name") or basic.get("name") or "").strip()
                    if not org_name:
                        continue
                    addrs = row.get("addresses") or []
                    loc = next((a for a in addrs if a.get("address_purpose") == "LOCATION"), addrs[0] if addrs else {})
                    phone = loc.get("telephone_number")
                    addr_str = ", ".join(
                        p
                        for p in [loc.get("address_1"), loc.get("city") or city, loc.get("state"), loc.get("postal_code"), "USA"]
                        if p
                    )
                    auth_first = basic.get("authorized_official_first_name") or ""
                    auth_last = basic.get("authorized_official_last_name") or ""
                    owner_name = f"{auth_first} {auth_last}".strip() or None
                    owner_title = basic.get("authorized_official_title_or_position")
                    out.append(
                        {
                            "external_ref": f"npi_{npi}",
                            "name": org_name.title(),
                            "owner_name": owner_name.title() if owner_name else None,
                            "owner_title": owner_title,
                            "address": addr_str,
                            "phone": phone,
                            "email": None,
                            "website": None,
                            "opening_hours": None,
                            "source": "cms_npi_registry",
                            "evidence_url": f"https://npiregistry.cms.hhs.gov/provider-view/{npi}",
                        }
                    )
        except Exception as exc:
            logger.debug("CMS NPI registry lookup failed", city=city, error=str(exc))
        return out[:max_results]

    async def crawl_business_website(
        self,
        session: AsyncSession,
        tenant_id: uuid.UUID,
        lead: HunterLead,
        max_pages: int = 6,
        force_refresh: bool = False,
    ) -> Dict[str, Any]:
        """Crawl a business website across key subpages with SSRF, cache, sitemap & robots.txt compliance."""
        if not lead.website:
            return {"crawled": False, "reason": "no_website"}

        # 24-hour domain crawl cache to avoid repeatedly hitting the same site
        if not force_refresh:
            existing_summary = (lead.metadata_ or {}).get("crawl_summary")
            if isinstance(existing_summary, dict) and existing_summary.get("crawled_at"):
                try:
                    crawled_dt = datetime.fromisoformat(str(existing_summary["crawled_at"]))
                    if crawled_dt.tzinfo is None:
                        crawled_dt = crawled_dt.replace(tzinfo=timezone.utc)
                    if datetime.now(timezone.utc) - crawled_dt < timedelta(hours=24):
                        return {"crawled": True, "cached": True, **existing_summary}
                except Exception:
                    pass

        safe_home, err = validate_safe_public_url(lead.website, resolve_dns=True)
        if err or not safe_home:
            return {"crawled": False, "reason": f"ssrf_blocked:{err}"}

        robots = await check_robots_txt_permission(safe_home)
        if not robots["allowed"]:
            return {"crawled": False, "reason": robots["status"]}

        base_host = (urllib.parse.urlsplit(safe_home).hostname or "").lower()
        visited: Set[str] = set()
        queue: List[Tuple[str, str]] = [(safe_home, "homepage")]
        sitemap_urls = await self._discover_sitemap_subpages(safe_home, base_host, max_pages=max_pages)
        for sub_url, sec_name in sitemap_urls:
            if all(q_url != sub_url for q_url, _ in queue):
                queue.append((sub_url, sec_name))

        pages_crawled: List[Dict[str, Any]] = []
        emails_found: Set[str] = set()
        phones_found: Set[str] = set()
        social_links: Dict[str, str] = {}
        services_found: Set[str] = set()
        booking_systems: Set[str] = set()
        support_channels: Set[str] = set()
        hours_snippets: List[str] = []
        hiring_signals: List[str] = []
        expansion_signals: List[str] = []
        pricing_mentions: List[str] = []
        contact_page_url: Optional[str] = None
        booking_link_url: Optional[str] = None
        broken_links_count = 0
        has_contact_form = False
        has_whatsapp_link = False

        while queue and len(pages_crawled) < max(1, min(max_pages, 10)):
            target_url, section_type = queue.pop(0)
            if target_url in visited:
                continue
            visited.add(target_url)

            fetch_res = await safe_fetch_url(target_url, timeout_seconds=10.0)
            if not fetch_res["ok"]:
                if fetch_res["status_code"] >= 400:
                    broken_links_count += 1
                continue

            html = fetch_res["html"]
            final_url = fetch_res["url"]
            soup = BeautifulSoup(html, "html.parser")
            text_blob = soup.get_text(" ", strip=True)
            lower_html = html.lower()

            pages_crawled.append({"url": final_url, "section": section_type, "title": (soup.title.string.strip() if soup.title and soup.title.string else "")})

            # Emails
            for m in EMAIL_REGEX.findall(html):
                el = m.lower()
                if not el.endswith((".png", ".jpg", ".svg", ".webp", ".gif", ".css", ".js")) and "example." not in el and "sentry." not in el:
                    emails_found.add(el)

            # Mailto & tel links
            for a_tag in soup.find_all("a", href=True):
                href = str(a_tag.get("href") or "").strip()
                href_lower = href.lower()
                if href_lower.startswith("mailto:"):
                    addr = href[7:].split("?")[0].strip().lower()
                    if "@" in addr:
                        emails_found.add(addr)
                elif href_lower.startswith("tel:"):
                    raw_tel = urllib.parse.unquote(href[4:]).split("?")[0].strip()
                    if len(re.sub(r"\D", "", raw_tel)) >= 7:
                        phones_found.add(raw_tel)
                elif any(w in href_lower for w in ("wa.me/", "api.whatsapp.com", "whatsapp://")):
                    has_whatsapp_link = True
                    support_channels.add("WhatsApp")

                # Social profiles
                for soc_dom, soc_name in (
                    ("facebook.com/", "facebook"),
                    ("instagram.com/", "instagram"),
                    ("linkedin.com/", "linkedin"),
                    ("twitter.com/", "twitter"),
                    ("x.com/", "twitter"),
                    ("youtube.com/", "youtube"),
                    ("tiktok.com/", "tiktok"),
                ):
                    if soc_dom in href_lower and soc_name not in social_links:
                        social_links[soc_name] = href[:300]

                # Booking providers
                for bk_marker, bk_name in BOOKING_PROVIDERS.items():
                    if bk_marker.lower() in href_lower:
                        booking_systems.add(bk_name)
                        booking_link_url = booking_link_url or href[:400]

                # Discover internal subpages from homepage
                if len(pages_crawled) == 1 and len(queue) < max_pages * 2:
                    joined = urllib.parse.urljoin(final_url, href)
                    p_split = urllib.parse.urlsplit(joined)
                    if (p_split.hostname or "").lower() == base_host and p_split.scheme in ("http", "https"):
                        clean_sub = urllib.parse.urlunsplit((p_split.scheme, p_split.netloc, p_split.path, "", ""))
                        path_l = p_split.path.lower()
                        for sec_name, kw_tuple in PAGE_SECTION_KEYWORDS.items():
                            if any(kw in path_l for kw in kw_tuple) and clean_sub not in visited:
                                if sec_name == "contact" and not contact_page_url:
                                    contact_page_url = clean_sub
                                if sec_name == "booking" and not booking_link_url:
                                    booking_link_url = clean_sub
                                queue.append((clean_sub, sec_name))
                                break

            # Chat / support widgets
            for marker, widget_name in CHAT_SUPPORT_WIDGETS.items():
                if marker in lower_html:
                    support_channels.add(widget_name)

            for bk_marker, bk_name in BOOKING_PROVIDERS.items():
                if bk_marker.lower() in lower_html:
                    booking_systems.add(bk_name)

            if soup.find("form"):
                has_contact_form = True
                support_channels.add("Web Contact Form")

            # Business hours
            for hm in HOURS_REGEX.findall(text_blob):
                clean_h = hm.strip()[:120]
                if clean_h and clean_h not in hours_snippets:
                    hours_snippets.append(clean_h)

            # Services from headings/lists on homepage or services page
            if section_type in ("homepage", "services"):
                for h_tag in soup.find_all(["h2", "h3"]):
                    ht = h_tag.get_text(" ", strip=True)
                    if 4 <= len(ht) <= 65 and not any(skip in ht.lower() for skip in ("cookie", "privacy", "copyright", "menu", "navigation")):
                        services_found.add(ht)

            # Pricing mentions
            if section_type == "pricing" or "price" in lower_html or "fee" in lower_html:
                for pm in re.findall(r"(?:[\$£€]|USD|GBP|AED|PKR|CAD|AUD)\s?\d[\d,]*(?:\.\d{2})?", text_blob):
                    if pm not in pricing_mentions:
                        pricing_mentions.append(pm)

            # Hiring & expansion signals
            if section_type == "careers" or any(k in text_blob.lower() for k in ("we are hiring", "open positions", "join our team", "career opportunities")):
                hiring_signals.append(f"Hiring signal observed on {final_url}")
            if any(k in text_blob.lower() for k in ("new location", "now open in", "expanding to", "second branch", "new clinic")):
                expansion_signals.append(f"Expansion announcement observed on {final_url}")

            await asyncio.sleep(0.15)  # Polite per-domain pacing

        # Update lead fields and record separated Evidence rows
        best_email = sorted(emails_found)[0] if emails_found else lead.email
        if best_email and not lead.email:
            lead.email = best_email[:255]
        valid_phones = [p for p in sorted(phones_found) if len(re.sub(r"\D", "", p)) >= 7]
        if valid_phones and not (lead.phone or "").strip():
            norm_p = normalize_phone_e164(valid_phones[0], country=lead.country)
            lead.phone = norm_p["e164"] or valid_phones[0][:60]
        if services_found:
            lead.services = ", ".join(list(services_found)[:12])[:1000]
        if hours_snippets and not lead.working_hours:
            lead.working_hours = "; ".join(hours_snippets[:3])[:500]
        if pricing_mentions:
            lead.pricing_info = ", ".join(pricing_mentions[:8])[:500]

        # Free DNS-over-HTTPS MX sanity check on best public email (never claims SMTP mailbox verification)
        mx_info = await check_domain_mx_records(best_email) if best_email else {
            "mx_status": "unchecked",
            "mx_hosts": [],
            "verified": False,
        }

        crawl_summary = {
            "pages_crawled": pages_crawled,
            "emails_found": sorted(emails_found)[:5],
            "email_mx_status": mx_info.get("mx_status", "unchecked"),
            "email_mx_hosts": mx_info.get("mx_hosts", []),
            "phones_found": sorted(phones_found)[:5],
            "contact_page_url": contact_page_url,
            "booking_link_url": booking_link_url,
            "booking_systems": sorted(booking_systems),
            "support_channels": sorted(support_channels),
            "social_profiles": social_links,
            "services_extracted": list(services_found)[:15],
            "hours_extracted": hours_snippets[:4],
            "pricing_mentions": pricing_mentions[:8],
            "hiring_signals": hiring_signals[:4],
            "expansion_signals": expansion_signals[:4],
            "has_contact_form": has_contact_form,
            "has_whatsapp_link": has_whatsapp_link,
            "sitemap_urls_discovered": len(sitemap_urls),
            "broken_links_count": broken_links_count,
            "robots_status": robots["status"],
            "crawled_at": datetime.now(timezone.utc).isoformat(),
        }

        meta = dict(lead.metadata_ or {})
        meta["crawl_summary"] = crawl_summary
        lead.metadata_ = meta

        # Persist verifiable Evidence records
        if best_email:
            await self.record_evidence(
                session, tenant_id, lead.id, "fact", "public_email", best_email,
                contact_page_url or safe_home, "company_website", "html_mailto_extraction", 0.9,
            )
            if mx_info.get("mx_status") in ("mx_valid", "no_mx_record"):
                await self.record_evidence(
                    session, tenant_id, lead.id, "fact", "email_mx_status",
                    f"{mx_info['mx_status']} ({', '.join(mx_info.get('mx_hosts') or []) or 'no MX hosts'})",
                    contact_page_url or safe_home, "dns_mx_lookup", "dns_over_https_mx", 0.95,
                )
        if booking_systems:
            await self.record_evidence(
                session, tenant_id, lead.id, "observation", "booking_system", ", ".join(sorted(booking_systems)),
                booking_link_url or safe_home, "company_website", "dom_signature_detection", 0.9,
            )
        else:
            await self.record_evidence(
                session, tenant_id, lead.id, "observation", "booking_system_absence",
                "No self-service online booking calendar widget detected on crawled pages",
                safe_home, "company_website", "dom_signature_detection", 0.75,
            )
        if support_channels:
            await self.record_evidence(
                session, tenant_id, lead.id, "observation", "support_channels", ", ".join(sorted(support_channels)),
                safe_home, "company_website", "dom_signature_detection", 0.85,
            )
        if hiring_signals:
            await self.record_evidence(
                session, tenant_id, lead.id, "observation", "hiring_signal", hiring_signals[0],
                safe_home, "company_website", "keyword_extraction", 0.8,
            )

        await session.commit()
        return {"crawled": True, **crawl_summary}

    async def record_evidence(
        self,
        session: AsyncSession,
        tenant_id: uuid.UUID,
        lead_id: uuid.UUID,
        kind: str,
        field: str,
        value: str,
        evidence_url: Optional[str],
        source_type: str,
        method: str,
        confidence: float = 0.8,
    ) -> Optional[RiEvidence]:
        """Insert a deduplicated evidence row (`fact`, `observation`, or `inference`)."""
        clean_val = (value or "").strip()
        if not clean_val:
            return None
        v_hash = hash_evidence_value(clean_val)
        existing = await session.execute(
            select(RiEvidence).where(
                RiEvidence.tenant_id == tenant_id,
                RiEvidence.lead_id == lead_id,
                RiEvidence.field == field,
                RiEvidence.value_hash == v_hash,
            )
        )
        row = existing.scalar_one_or_none()
        if row:
            return row
        row = RiEvidence(
            tenant_id=tenant_id,
            lead_id=lead_id,
            kind=kind,
            field=field,
            value=clean_val,
            value_hash=v_hash,
            evidence_url=evidence_url[:1000] if evidence_url else None,
            source_type=source_type[:40],
            method=method[:40],
            confidence=round(float(confidence), 2),
            extracted_at=datetime.now(timezone.utc),
        )
        session.add(row)
        await session.flush()
        return row

    async def _discover_sitemap_subpages(
        self,
        safe_home: str,
        base_host: str,
        max_pages: int = 6,
    ) -> List[Tuple[str, str]]:
        """Fetch `/sitemap.xml` safely (same-host, SSRF-checked) to discover contact/pricing/booking/service pages."""
        discovered: List[Tuple[str, str]] = []
        try:
            parsed = urllib.parse.urlsplit(safe_home)
            sitemap_url = urllib.parse.urlunsplit((parsed.scheme, parsed.netloc, "/sitemap.xml", "", ""))
            res = await safe_fetch_url(sitemap_url, timeout_seconds=5.0)
            if not res.get("ok") or not res.get("html"):
                return discovered
            locs = re.findall(r"<loc>\s*(https?://[^<\s]+)\s*</loc>", res["html"], flags=re.IGNORECASE)
            priority_sections = ("contact", "booking", "pricing", "services", "about")
            for loc in locs[:250]:
                u_split = urllib.parse.urlsplit(loc.strip())
                if (u_split.hostname or "").lower() != base_host or u_split.scheme not in ("http", "https"):
                    continue
                clean_u = urllib.parse.urlunsplit((u_split.scheme, u_split.netloc, u_split.path, "", ""))
                path_l = u_split.path.lower()
                for sec_name in priority_sections:
                    kw_tuple = PAGE_SECTION_KEYWORDS.get(sec_name, ())
                    if any(kw in path_l for kw in kw_tuple) and all(d[0] != clean_u for d in discovered):
                        discovered.append((clean_u, sec_name))
                        break
                if len(discovered) >= max_pages:
                    break
        except Exception:
            return discovered
        return discovered

    @staticmethod
    def _extract_domain(url: Optional[str]) -> Optional[str]:
        if not url:
            return None
        candidate = url if "://" in url else f"https://{url}"
        try:
            host = (urllib.parse.urlsplit(candidate).hostname or "").lower()
            return host[4:] if host.startswith("www.") else (host or None)
        except Exception:
            return None


ri_crawler_and_discovery_service = RiCrawlerAndDiscoveryService()
