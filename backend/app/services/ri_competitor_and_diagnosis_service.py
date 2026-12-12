"""Competitor Intelligence, Business Website Diagnosis, Missed-Call Vulnerability & Revenue-Loss Scoring Engine.

Implements:
- Section 5 & 12: Competitor Intelligence Engine & Market Opportunity Reports (SWOT, comparison tables, market gaps, zero fabricated pricing/revenue).
- Section 6: Evidence-Based Business Website Audit & Diagnosis Engine (separates observed facts from inferred opportunities).
- Section 7: Missed-Call Lead Identification & Secret Shopper Audit workflow (never auto-calls real prospects; labels untested prospects as "Public Website and Booking Journey Audit — Not a Verified Call Test.").
- Section 8: Configurable 0-100 Missed-Call Revenue Loss Scoring (CLV 30%, Call Dependency 25%, Verified Pain Evidence 25%, Practice Size Fit 10%, Channel Reachability 10%; default 70+ qualification threshold).
- Section 9: Transparent Low/Medium/High Revenue-Loss Scenario Calculator with explicit assumption labels.
"""

import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from app.database.models.lead_hunter import HunterLead
from app.database.models.revenue_intel import (
    RiCompetitorProfile,
    RiDiagnosis,
    RiEvidence,
    RiSecretShopperTest,
    RiTenantSettings,
)
from app.database.models.service import Service
from app.services.ri_crawler_and_discovery_service import ri_crawler_and_discovery_service
from app.services.ri_network_safety import normalize_phone_e164
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession


UNTESTED_AUDIT_LABEL = "Public Website and Booking Journey Audit — Not a Verified Call Test."
VERIFIED_CALL_AUDIT_LABEL = "Authorized Secret Shopper Call Audit & Public Website Diagnosis."

DEFAULT_SCORE_WEIGHTS: Dict[str, float] = {
    "customer_lifetime_value": 0.30,
    "inbound_call_dependency": 0.25,
    "verified_pain_evidence": 0.25,
    "practice_size_fit": 0.10,
    "channel_reachability": 0.10,
}

# Configurable industry benchmark Customer Lifetime Value (USD) — labeled as assumptions
DEFAULT_INDUSTRY_CLV_BENCHMARKS: Dict[str, Dict[str, Any]] = {
    "Personal Injury Law": {"tier_score": 98, "assumed_customer_value_usd": 4500.0, "assumed_daily_calls": 18},
    "Cosmetic Surgery": {"tier_score": 95, "assumed_customer_value_usd": 3800.0, "assumed_daily_calls": 22},
    "Fertility Center": {"tier_score": 95, "assumed_customer_value_usd": 4200.0, "assumed_daily_calls": 25},
    "Dental Implants": {"tier_score": 92, "assumed_customer_value_usd": 2800.0, "assumed_daily_calls": 25},
    "Orthopedics": {"tier_score": 88, "assumed_customer_value_usd": 2200.0, "assumed_daily_calls": 28},
    "Family Law": {"tier_score": 86, "assumed_customer_value_usd": 2500.0, "assumed_daily_calls": 16},
    "Law Firm": {"tier_score": 84, "assumed_customer_value_usd": 2000.0, "assumed_daily_calls": 16},
    "Dermatology Clinic": {"tier_score": 82, "assumed_customer_value_usd": 850.0, "assumed_daily_calls": 30},
    "Dental Clinic": {"tier_score": 80, "assumed_customer_value_usd": 950.0, "assumed_daily_calls": 28},
    "Medical Clinic": {"tier_score": 76, "assumed_customer_value_usd": 600.0, "assumed_daily_calls": 35},
    "Real Estate Agency": {"tier_score": 78, "assumed_customer_value_usd": 3000.0, "assumed_daily_calls": 20},
    "Accounting & CPA": {"tier_score": 74, "assumed_customer_value_usd": 1500.0, "assumed_daily_calls": 14},
}

MISSED_CALL_REVIEW_KEYWORDS: Tuple[str, ...] = (
    "no one answered",
    "nobody answered",
    "straight to voicemail",
    "went to voicemail",
    "hard to reach",
    "never called back",
    "didn't call back",
    "receptionist rude",
    "front desk rude",
    "phone always busy",
    "line busy",
    "unable to book by phone",
    "Wait on hold",
)


class RiCompetitorAndDiagnosisService:
    """Delivers Competitor Intelligence, Business Diagnosis, Missed-Call Detection, Scoring & Service Matching."""

    async def get_or_create_tenant_settings(self, session: AsyncSession, tenant_id: uuid.UUID) -> RiTenantSettings:
        res = await session.execute(select(RiTenantSettings).where(RiTenantSettings.tenant_id == tenant_id))
        row = res.scalar_one_or_none()
        if row:
            return row
        row = RiTenantSettings(
            tenant_id=tenant_id,
            qualify_threshold=70,
            score_weights=DEFAULT_SCORE_WEIGHTS,
            industry_value_estimates=DEFAULT_INDUSTRY_CLV_BENCHMARKS,
            monthly_budget_usd=20.0,
            max_pages_per_site=6,
            sender_identity={
                "company_name": "TaloxTech AI Automation",
                "sender_name": "TaloxTech Client Advisory",
                "reply_to_email": "advisory@teloxtech.stream",
                "mailing_address": "TaloxTech Stream, Office 402, Tech Avenue",
                "opt_out_notice": "Reply STOP or click Unsubscribe at any time to opt out of future messages.",
            },
        )
        try:
            async with session.begin_nested():
                session.add(row)
                await session.flush()
            await session.commit()
            await session.refresh(row)
            return row
        except IntegrityError:
            retry_res = await session.execute(
                select(RiTenantSettings).where(RiTenantSettings.tenant_id == tenant_id)
            )
            existing = retry_res.scalar_one_or_none()
            if existing:
                return existing
            raise

    async def analyze_competitors_for_lead(
        self,
        session: AsyncSession,
        tenant_id: uuid.UUID,
        lead: HunterLead,
        max_competitors: int = 5,
    ) -> Dict[str, Any]:
        """Identify and analyze real competitors in the prospect's city & category. Zero fabricated data."""
        # 1. Look for peer leads in same city & category
        stmt = (
            select(HunterLead)
            .where(
                HunterLead.tenant_id == tenant_id,
                HunterLead.city == lead.city,
                HunterLead.id != lead.id,
            )
            .limit(max_competitors * 2)
        )
        res = await session.execute(stmt)
        peers = list(res.scalars().all())

        # 2. If fewer than 3 peers in DB, query live OSM in the same city/category
        raw_peers: List[Dict[str, Any]] = []
        for p in peers[:max_competitors]:
            p_crawl = (p.metadata_ or {}).get("crawl_summary") or {}
            raw_peers.append(
                {
                    "name": p.business_name,
                    "website": p.website,
                    "phone": p.phone,
                    "services": p_crawl.get("services_extracted") or ([p.services] if p.services else []),
                    "pricing_public": p.pricing_info or (", ".join(p_crawl.get("pricing_mentions", [])) or None),
                    "booking_systems": p_crawl.get("booking_systems") or [],
                    "support_channels": p_crawl.get("support_channels") or [],
                    "working_hours": p.working_hours,
                    "expansion_signals": p_crawl.get("expansion_signals") or [],
                    "hiring_signals": p_crawl.get("hiring_signals") or [],
                    "source": p.lead_source,
                }
            )

        if len(raw_peers) == 0:
            osm_extra = await ri_crawler_and_discovery_service._discover_from_osm(
                category=lead.category,
                specialty=lead.category,
                city=lead.city,
                country=lead.country,
                neighborhood=None,
                keywords=None,
                max_results=max_competitors + 2,
            )
            seen_n = {lead.business_name.lower()} | {r["name"].lower() for r in raw_peers}
            for item in osm_extra:
                nm = str(item.get("name") or "").strip()
                if not nm or nm.lower() in seen_n:
                    continue
                seen_n.add(nm.lower())
                raw_peers.append(
                    {
                        "name": nm,
                        "website": item.get("website"),
                        "phone": item.get("phone"),
                        "services": [],
                        "pricing_public": None,
                        "booking_systems": [],
                        "support_channels": [],
                        "working_hours": item.get("opening_hours"),
                        "expansion_signals": [],
                        "hiring_signals": [],
                        "source": item.get("source", "openstreetmap_live"),
                    }
                )
                if len(raw_peers) >= max_competitors:
                    break

        lead_crawl = (lead.metadata_ or {}).get("crawl_summary") or {}
        lead_has_booking = bool(lead_crawl.get("booking_systems"))
        lead_has_chat = bool(lead_crawl.get("support_channels"))
        lead_has_wa = bool(lead_crawl.get("has_whatsapp_link"))

        comparison_table: List[Dict[str, Any]] = []
        saved_profiles: List[Dict[str, Any]] = []
        competitors_with_online_booking = 0
        competitors_with_instant_chat = 0
        competitors_with_public_pricing = 0

        for comp in raw_peers[:max_competitors]:
            name_key = comp["name"].strip().lower()[:255]
            has_bk = len(comp["booking_systems"]) > 0
            has_ch = len(comp["support_channels"]) > 0
            has_pr = bool(comp["pricing_public"])
            if has_bk:
                competitors_with_online_booking += 1
            if has_ch:
                competitors_with_instant_chat += 1
            if has_pr:
                competitors_with_public_pricing += 1

            positioning = (
                "Digitally enabled practice with online scheduling"
                if has_bk
                else ("Established local practice with public web presence" if comp["website"] else "Directory-listed local practice (no website observed)")
            )
            opp_score = 75
            if has_bk and not lead_has_booking:
                opp_score += 12
            if not has_bk:
                opp_score += 8

            profile_payload = {
                "name": comp["name"],
                "website": comp["website"],
                "phone": comp["phone"],
                "services_observed": comp["services"][:8],
                "public_pricing": comp["pricing_public"] or "Not publicly published",
                "market_positioning": positioning,
                "booking_experience": ", ".join(comp["booking_systems"]) if has_bk else "Phone / manual enquiry only",
                "support_channels": comp["support_channels"] if has_ch else ["Telephone"],
                "working_hours": comp["working_hours"] or "Not listed on public profile",
                "expansion_signals": comp["expansion_signals"],
                "hiring_signals": comp["hiring_signals"],
                "technology_observations": (
                    comp["booking_systems"] + comp["support_channels"]
                    if (has_bk or has_ch)
                    else ["Standard static web or directory presence"]
                ),
            }

            existing_res = await session.execute(
                select(RiCompetitorProfile).where(
                    RiCompetitorProfile.tenant_id == tenant_id,
                    RiCompetitorProfile.lead_id == lead.id,
                    RiCompetitorProfile.name_key == name_key,
                )
            )
            row = existing_res.scalar_one_or_none()
            if not row:
                row = RiCompetitorProfile(
                    tenant_id=tenant_id,
                    lead_id=lead.id,
                    name=comp["name"][:255],
                    name_key=name_key,
                    website=comp["website"],
                    source=comp["source"][:40],
                    profile=profile_payload,
                    opportunity_score=min(100, opp_score),
                )
                session.add(row)
            else:
                row.profile = profile_payload
                row.opportunity_score = min(100, opp_score)

            comparison_table.append(
                {
                    "business_name": comp["name"],
                    "website": comp["website"] or "None listed",
                    "online_booking": profile_payload["booking_experience"],
                    "support_channels": ", ".join(profile_payload["support_channels"]),
                    "public_pricing": profile_payload["public_pricing"],
                    "working_hours": profile_payload["working_hours"],
                    "opportunity_score": min(100, opp_score),
                }
            )
            saved_profiles.append(profile_payload)

        await session.commit()

        # Evidence-based SWOT analysis for the prospect relative to local competitors
        strengths: List[str] = []
        weaknesses: List[str] = []
        opportunities: List[str] = []
        threats: List[str] = []

        if lead.website:
            strengths.append(f"Active public website ({lead.website}) indexed in {lead.city}.")
        else:
            weaknesses.append("No dedicated public website observed in directory records.")

        if lead.phone:
            strengths.append(f"Direct public telephone contact ({lead.phone}) published for inbound callers.")
        else:
            weaknesses.append("No direct telephone line visible on primary listing.")

        if lead_has_booking:
            strengths.append(f"Uses online booking tool ({', '.join(lead_crawl.get('booking_systems', []))}).")
        else:
            weaknesses.append("No self-service 24/7 appointment booking widget detected on crawled pages.")

        if not lead_has_wa:
            weaknesses.append("No instant WhatsApp concierge link detected for mobile enquiries.")

        opportunities.append(
            f"Deploy Talox 24/7 AI Receptionist & WhatsApp Concierge to capture after-hours callers in {lead.city}."
        )
        if competitors_with_online_booking == 0:
            opportunities.append(
                f"First-mover advantage: {len(saved_profiles)} analyzed local competitors also rely on manual phone intake."
            )
        else:
            threats.append(
                f"{competitors_with_online_booking} of {len(saved_profiles)} local competitors already offer online scheduling."
            )
        if competitors_with_instant_chat > 0 and not lead_has_chat:
            threats.append("Competitors with live chat widgets can capture impatient web visitors faster.")
        else:
            opportunities.append("Outpace local competitors by responding to web, phone, and WhatsApp enquiries in under 5 seconds.")

        market_gaps = [
            f"After-hours & weekend telephone answer rate gap across {lead.category} practices in {lead.city}.",
            "Lack of instant WhatsApp appointment triage and automated no-show reminders.",
            "Limited public fee/consultation transparency requiring prospective clients to call during office hours.",
        ]

        return {
            "lead_id": str(lead.id),
            "prospect_name": lead.business_name,
            "city": lead.city,
            "country": lead.country,
            "category": lead.category,
            "competitors_evaluated": len(saved_profiles),
            "competitor_profiles": saved_profiles,
            "comparison_table": comparison_table,
            "swot_analysis": {
                "strengths_observed": strengths,
                "weaknesses_observed": weaknesses,
                "opportunities_inferred": opportunities,
                "threats_inferred": threats,
            },
            "market_gaps": market_gaps,
            "talox_differentiation_strategy": (
                f"Equip {lead.business_name} with Talox Office Receptionist (24/7 AI Voice) + WhatsApp Business Concierge "
                f"and Cal.com instant booking so callers never hit voicemail while competitors miss evening/weekend leads."
            ),
            "data_integrity_note": "All competitor metrics reflect publicly observable website/directory facts; unpublished pricing and private revenue are never fabricated.",
        }

    def calculate_revenue_loss_scenarios(
        self,
        category: str,
        estimated_inbound_calls_per_day: Optional[int] = None,
        estimated_unanswered_call_pct: float = 0.22,
        estimated_conversion_rate_pct: float = 0.25,
        estimated_average_customer_value_usd: Optional[float] = None,
        working_days_per_month: int = 24,
        industry_benchmarks: Optional[Dict[str, Dict[str, Any]]] = None,
    ) -> Dict[str, Any]:
        """Transparent Low / Medium / High Revenue-Loss Scenario Calculator (Section 9)."""
        bench_map = industry_benchmarks or DEFAULT_INDUSTRY_CLV_BENCHMARKS
        bench = bench_map.get(category) or next(
            (v for k, v in bench_map.items() if k.lower() in (category or "").lower()),
            {"tier_score": 75, "assumed_customer_value_usd": 750.0, "assumed_daily_calls": 20},
        )

        daily_calls = int(estimated_inbound_calls_per_day or bench["assumed_daily_calls"])
        avg_val = float(estimated_average_customer_value_usd or bench["assumed_customer_value_usd"])
        days = max(1, min(31, int(working_days_per_month)))
        monthly_calls = daily_calls * days

        def _build_tier(label: str, unans_pct: float, conv_pct: float) -> Dict[str, Any]:
            missed_enquiries = round(monthly_calls * unans_pct, 1)
            lost_opportunities = round(missed_enquiries * conv_pct, 1)
            revenue_opportunity = round(lost_opportunities * avg_val, 2)
            return {
                "scenario": label,
                "assumed_unanswered_pct": round(unans_pct * 100, 1),
                "assumed_conversion_pct": round(conv_pct * 100, 1),
                "potential_missed_enquiries_per_month": missed_enquiries,
                "potential_lost_customers_per_month": lost_opportunities,
                "potential_monthly_revenue_opportunity_usd": revenue_opportunity,
                "potential_annual_revenue_opportunity_usd": round(revenue_opportunity * 12, 2),
            }

        med_unans = max(0.05, min(0.80, float(estimated_unanswered_call_pct)))
        med_conv = max(0.05, min(0.80, float(estimated_conversion_rate_pct)))

        return {
            "is_assumption_model": True,
            "disclaimer": (
                "All scenario figures below are transparent mathematical illustrations based on configurable industry "
                "assumptions. They are NOT claimed to be the prospect's actual historical lost revenue."
            ),
            "inputs_and_assumptions": {
                "category_benchmark_used": category,
                "estimated_inbound_calls_per_day": {"value": daily_calls, "status": "Assumption (configurable)"},
                "working_days_per_month": {"value": days, "status": "Assumption (configurable)"},
                "total_estimated_monthly_calls": {"value": monthly_calls, "status": "Calculated"},
                "estimated_average_customer_value_usd": {"value": avg_val, "status": "Assumption (industry benchmark)"},
            },
            "formulas": {
                "potential_missed_enquiries": "Inbound calls/month × estimated unanswered %",
                "potential_lost_opportunities": "Potential missed enquiries × estimated enquiry-to-customer conversion %",
                "potential_revenue_opportunity": "Potential lost opportunities × estimated average customer value",
            },
            "scenarios": {
                "low_conservative": _build_tier("Low (Conservative)", max(0.08, round(med_unans * 0.6, 2)), max(0.10, round(med_conv * 0.75, 2))),
                "medium_baseline": _build_tier("Medium (Baseline)", med_unans, med_conv),
                "high_peak_demand": _build_tier("High (Peak / After-Hours Surge)", min(0.45, round(med_unans * 1.4, 2)), min(0.45, round(med_conv * 1.2, 2))),
            },
        }

    async def diagnose_and_score_lead(
        self,
        session: AsyncSession,
        tenant_id: uuid.UUID,
        lead: HunterLead,
    ) -> RiDiagnosis:
        """Run full Business Website Diagnosis, Missed-Call Vulnerability Detection, Service Matching & 0-100 Scoring."""
        settings_row = await self.get_or_create_tenant_settings(session, tenant_id)
        weights = {**DEFAULT_SCORE_WEIGHTS, **(settings_row.score_weights or {})}
        benchmarks = {**DEFAULT_INDUSTRY_CLV_BENCHMARKS, **(settings_row.industry_value_estimates or {})}

        meta = dict(lead.metadata_ or {})
        crawl = meta.get("crawl_summary") or {}
        if lead.website and not crawl:
            crawl = await ri_crawler_and_discovery_service.crawl_business_website(
                session=session, tenant_id=tenant_id, lead=lead, max_pages=settings_row.max_pages_per_site
            )

        # Check for authorized Secret Shopper test calls
        shopper_res = await session.execute(
            select(RiSecretShopperTest)
            .where(RiSecretShopperTest.tenant_id == tenant_id, RiSecretShopperTest.lead_id == lead.id)
            .order_by(RiSecretShopperTest.performed_at.desc())
        )
        shopper_tests = list(shopper_res.scalars().all())
        has_verified_call_test = len(shopper_tests) > 0
        audit_label = VERIFIED_CALL_AUDIT_LABEL if has_verified_call_test else UNTESTED_AUDIT_LABEL

        phone_info = normalize_phone_e164(lead.phone, country=lead.country)
        booking_systems: List[str] = list(crawl.get("booking_systems") or [])
        support_channels: List[str] = list(crawl.get("support_channels") or [])
        has_online_booking = len(booking_systems) > 0
        has_whatsapp = bool(crawl.get("has_whatsapp_link"))
        hours_str = (lead.working_hours or "; ".join(crawl.get("hours_extracted") or [])).strip()

        # Detect Missed-Call Vulnerability Signals (Section 7B)
        signals: List[Dict[str, Any]] = []
        observed_problems: List[Dict[str, Any]] = []
        evidence_urls: List[str] = [u for u in [lead.website, meta.get("discovery_evidence_url")] if u]

        # 1. Phone-first booking / absence of self-service calendar
        if not has_online_booking:
            booking_detail = (
                "Crawled website pages do not expose a self-service calendar (Calendly, Cal.com, Zocdoc, NexHealth, etc.); visitors are funneled to telephone or manual inquiry."
                if lead.website
                else "No public website listed in official directory/registry — prospective clients rely solely on telephone intake."
            )
            signals.append(
                {
                    "code": "phone_only_booking_friction",
                    "severity": "high",
                    "kind": "observation",
                    "title": "No Self-Service Online Booking Widget Detected" if lead.website else "Telephone-Only Intake (No Public Website Listed)",
                    "detail": booking_detail,
                    "evidence_url": lead.website or "directory_listing",
                }
            )
            observed_problems.append(
                {
                    "area": "Booking Journey",
                    "observation": "Prospective clients cannot self-book an appointment slot online 24/7.",
                    "impact_inference": "High probability of booking drop-off outside office hours.",
                }
            )

        # 2. Business hours / after-hours coverage
        hours_lower = hours_str.lower()
        covers_24_7 = "24/7" in hours_lower or "24 hours" in hours_lower or "00:00-24:00" in hours_lower
        if not covers_24_7:
            signals.append(
                {
                    "code": "no_24_7_after_hours_intake",
                    "severity": "medium",
                    "kind": "observation",
                    "title": "Limited After-Hours & Weekend Reception Coverage",
                    "detail": (
                        f"Published operating hours ({hours_str or 'Not visibly published on homepage'}) do not indicate "
                        "24/7 live telephone intake."
                    ),
                    "evidence_url": lead.website or "directory_listing",
                }
            )
            observed_problems.append(
                {
                    "area": "After-Hours Availability",
                    "observation": "No visible 24/7 live intake or automated evening/weekend triage mechanism.",
                    "impact_inference": "Evening and weekend callers may reach voicemail or call a competitor.",
                }
            )

        # 3. Missing instant support / WhatsApp concierge
        if not has_whatsapp and len(support_channels) <= 1:
            signals.append(
                {
                    "code": "limited_instant_messaging_channels",
                    "severity": "medium",
                    "kind": "observation",
                    "title": "No Instant WhatsApp or Live AI Concierge Detected",
                    "detail": "Website lacks an instant WhatsApp Business concierge or automated chat triage channel.",
                    "evidence_url": lead.website or "directory_listing",
                }
            )
            observed_problems.append(
                {
                    "area": "Customer Support Channels",
                    "observation": "No instant WhatsApp or live messaging widget detected.",
                    "impact_inference": "Mobile visitors preferring instant messaging have no immediate automated response.",
                }
            )

        # 4. Permitted review keyword evidence (only if real review text was observed)
        review_snippets: List[str] = list(meta.get("permitted_review_snippets") or [])
        matched_review_complaints: List[str] = []
        for snip in review_snippets:
            sl = snip.lower()
            for kw in MISSED_CALL_REVIEW_KEYWORDS:
                if kw in sl:
                    matched_review_complaints.append(f"Keyword '{kw}' in review: \"{snip[:160]}\"")
                    break
        if matched_review_complaints:
            signals.append(
                {
                    "code": "public_review_unanswered_call_complaint",
                    "severity": "high",
                    "kind": "fact",
                    "title": "Public Review Mentions Call / Reception Friction",
                    "detail": matched_review_complaints[0],
                    "evidence_url": meta.get("discovery_evidence_url"),
                }
            )

        # 5. Authorized Secret Shopper test findings
        failed_shopper_calls = [t for t in shopper_tests if t.outcome in ("no_answer", "voicemail", "busy", "dropped")]
        if failed_shopper_calls:
            latest_fail = failed_shopper_calls[0]
            signals.append(
                {
                    "code": "authorized_test_call_unanswered",
                    "severity": "critical",
                    "kind": "fact",
                    "title": f"Authorized Test Call Result: {latest_fail.outcome.upper()}",
                    "detail": f"Authorized test on {latest_fail.tested_number_e164} ({latest_fail.scenario}) resulted in {latest_fail.outcome}.",
                    "evidence_url": "authorized_secret_shopper_log",
                }
            )

        # --- Section 8: Configurable 0-100 Missed-Call Revenue Loss Scoring ---
        bench = benchmarks.get(lead.category) or next(
            (v for k, v in benchmarks.items() if k.lower() in (lead.category or "").lower()),
            {"tier_score": 75, "assumed_customer_value_usd": 750.0, "assumed_daily_calls": 20},
        )

        # Component 1: Customer Lifetime Value (0-100 sub-score, weight 30%)
        clv_subscore = int(bench["tier_score"])

        # Component 2: Inbound Call Dependency (0-100 sub-score, weight 25%)
        call_dep_subscore = 45
        if lead.phone:
            call_dep_subscore += 20
        if not has_online_booking:
            call_dep_subscore += 25
        if len(crawl.get("services_extracted") or []) >= 3 or (lead.services and "," in lead.services):
            call_dep_subscore += 10
        call_dep_subscore = min(100, call_dep_subscore)

        # Component 3: Verified Pain Evidence (0-100 sub-score, weight 25%)
        # Note: Lack of evidence is NEVER treated as proof of missed calls.
        pain_subscore = 0
        pain_notes: List[str] = []
        if not has_online_booking:
            pain_subscore += 35
            pain_notes.append("Observed absence of self-service online booking calendar (+35)")
        if not covers_24_7:
            pain_subscore += 25
            pain_notes.append("Observed lack of 24/7 after-hours intake coverage (+25)")
        if not has_whatsapp:
            pain_subscore += 15
            pain_notes.append("Observed absence of instant WhatsApp triage channel (+15)")
        if matched_review_complaints:
            pain_subscore += 25
            pain_notes.append("Documented public review mentioning phone/reception friction (+25)")
        if failed_shopper_calls:
            pain_subscore += 35
            pain_notes.append("Verified authorized Secret Shopper unanswered test call (+35)")
        if not lead.website:
            pain_subscore += 20
            pain_notes.append("No public website observed; 100% phone/walk-in dependent (+20)")
        pain_subscore = min(100, pain_subscore)

        # Component 4: Practice Size Fit (0-100 sub-score, weight 10%)
        size_subscore = 55
        if lead.website:
            size_subscore += 15
        if len(crawl.get("pages_crawled") or []) >= 3:
            size_subscore += 15
        if crawl.get("hiring_signals") or crawl.get("expansion_signals"):
            size_subscore += 15
        size_subscore = min(100, size_subscore)

        # Component 5: Channel Reachability (0-100 sub-score, weight 10%)
        reach_subscore = 20
        if phone_info["e164"]:
            reach_subscore += 35
        if lead.email:
            reach_subscore += 30
        if lead.website or crawl.get("has_contact_form"):
            reach_subscore += 15
        reach_subscore = min(100, reach_subscore)

        total_score = int(
            round(
                clv_subscore * weights["customer_lifetime_value"]
                + call_dep_subscore * weights["inbound_call_dependency"]
                + pain_subscore * weights["verified_pain_evidence"]
                + size_subscore * weights["practice_size_fit"]
                + reach_subscore * weights["channel_reachability"]
            )
        )
        total_score = max(0, min(100, total_score))
        qualified = total_score >= int(settings_row.qualify_threshold)

        score_breakdown = {
            "total_score": total_score,
            "qualify_threshold": int(settings_row.qualify_threshold),
            "qualified_for_outreach_queue": qualified,
            "components": {
                "customer_lifetime_value": {
                    "weight": weights["customer_lifetime_value"],
                    "subscore": clv_subscore,
                    "weighted_points": round(clv_subscore * weights["customer_lifetime_value"], 1),
                    "explanation": f"Category '{lead.category}' benchmark CLV tier ({bench['assumed_customer_value_usd']} USD assumed value).",
                },
                "inbound_call_dependency": {
                    "weight": weights["inbound_call_dependency"],
                    "subscore": call_dep_subscore,
                    "weighted_points": round(call_dep_subscore * weights["inbound_call_dependency"], 1),
                    "explanation": "Evaluates reliance on telephone enquiries vs. self-service online booking.",
                },
                "verified_pain_evidence": {
                    "weight": weights["verified_pain_evidence"],
                    "subscore": pain_subscore,
                    "weighted_points": round(pain_subscore * weights["verified_pain_evidence"], 1),
                    "explanation": "; ".join(pain_notes) if pain_notes else "No direct pain evidence observed (lack of evidence is not treated as missed calls).",
                },
                "practice_size_fit": {
                    "weight": weights["practice_size_fit"],
                    "subscore": size_subscore,
                    "weighted_points": round(size_subscore * weights["practice_size_fit"], 1),
                    "explanation": "Based on observable web footprint, subpages, and hiring/expansion signals.",
                },
                "channel_reachability": {
                    "weight": weights["channel_reachability"],
                    "subscore": reach_subscore,
                    "weighted_points": round(reach_subscore * weights["channel_reachability"], 1),
                    "explanation": f"Phone E.164={bool(phone_info['e164'])}, Public Email={bool(lead.email)}, Website={bool(lead.website)}.",
                },
            },
        }

        # Match to dynamic Talox Service Catalog (Section 11)
        service_matches = await self.match_talox_services(
            session=session,
            lead=lead,
            signals=signals,
            has_online_booking=has_online_booking,
            has_whatsapp=has_whatsapp,
        )

        # Calculate transparent revenue scenarios
        revenue_scenarios = self.calculate_revenue_loss_scenarios(
            category=lead.category,
            industry_benchmarks=benchmarks,
        )

        diagnosis_report = {
            "audit_label": audit_label,
            "business_overview": {
                "business_name": lead.business_name,
                "specialty_or_category": lead.category,
                "city": lead.city,
                "country": lead.country,
                "website": lead.website,
                "public_email": lead.email,
                "public_phone_e164": phone_info["e164"],
                "phone_verified": False,
                "phone_verification_note": phone_info["verification_note"],
                "operating_hours_observed": hours_str or "Not visibly listed",
                "booking_systems_observed": booking_systems,
                "support_channels_observed": support_channels,
            },
            "observed_problems": observed_problems,
            "evidence_urls": evidence_urls,
            "customer_journey_weaknesses": [p["observation"] for p in observed_problems],
            "potential_operational_losses": [p["impact_inference"] for p in observed_problems],
            "recommended_improvements": [
                "Activate 24/7 AI Voice Receptionist (Retell AI + Telnyx TeXML) for instant call answering and triage.",
                "Embed automated Cal.com appointment scheduling synced with WhatsApp Business confirmation reminders.",
                "Deploy multi-channel lead capture so web, phone, and WhatsApp enquiries land in one unified CRM.",
            ],
            "confidence_and_limitations": {
                "audit_classification": audit_label,
                "has_verified_secret_shopper_call": has_verified_call_test,
                "limitations": [
                    "Findings are derived from publicly accessible web pages and official registries.",
                    "Inferred operational impacts are analytical estimates, not confirmed internal failures.",
                    "Phone numbers are E.164 normalized but not claimed as carrier-verified unless tested on an authorized line.",
                ],
            },
        }

        website_audit_summary = {
            "has_website": bool(lead.website),
            "pages_crawled_count": len(crawl.get("pages_crawled") or []),
            "has_online_booking": has_online_booking,
            "has_contact_form": bool(crawl.get("has_contact_form")),
            "has_whatsapp_link": has_whatsapp,
            "broken_links_count": int(crawl.get("broken_links_count") or 0),
            "hours_visible": bool(hours_str),
            "services_listed_count": len(crawl.get("services_extracted") or []),
            "robots_status": crawl.get("robots_status", "not_crawled"),
        }

        existing_diag = await session.execute(
            select(RiDiagnosis).where(RiDiagnosis.tenant_id == tenant_id, RiDiagnosis.lead_id == lead.id)
        )
        diag_row = existing_diag.scalar_one_or_none()
        if not diag_row:
            diag_row = RiDiagnosis(
                tenant_id=tenant_id,
                lead_id=lead.id,
                audit_label=audit_label,
                website_audit=website_audit_summary,
                diagnosis=diagnosis_report,
                missed_call_signals=signals,
                score=total_score,
                score_breakdown=score_breakdown,
                qualified=qualified,
                service_matches=service_matches,
                revenue_scenarios=revenue_scenarios,
            )
            session.add(diag_row)
        else:
            diag_row.audit_label = audit_label
            diag_row.website_audit = website_audit_summary
            diag_row.diagnosis = diagnosis_report
            diag_row.missed_call_signals = signals
            diag_row.score = total_score
            diag_row.score_breakdown = score_breakdown
            diag_row.qualified = qualified
            diag_row.service_matches = service_matches
            diag_row.revenue_scenarios = revenue_scenarios

        # Sync score and pain points onto HunterLead CRM row
        lead.interest_score = total_score
        lead.pain_points = [s["title"] for s in signals]
        if qualified and lead.pipeline_stage == "new_lead":
            lead.pipeline_stage = "qualified"

        await session.commit()
        await session.refresh(diag_row)
        return diag_row

    async def match_talox_services(
        self,
        session: AsyncSession,
        lead: HunterLead,
        signals: List[Dict[str, Any]],
        has_online_booking: bool,
        has_whatsapp: bool,
    ) -> List[Dict[str, Any]]:
        """Dynamically match prospect needs against the active Talox `public.services` catalog (Section 11)."""
        svc_res = await session.execute(select(Service).where(Service.active.is_(True)).order_by(Service.slug))
        active_services = {s.slug: s for s in svc_res.scalars().all()}

        # Fallback canonical definitions if running in an empty test SQLite DB before service seeding
        fallback_catalog = {
            "office-receptionist": {
                "name": "Office Receptionist (AI Voice Agent)",
                "packages": [{"plan_name": "starter", "price": 149.0}, {"plan_name": "growth", "price": 299.0}],
            },
            "whatsapp-business-concierge": {
                "name": "WhatsApp Business Concierge & Webhook Sync",
                "packages": [{"plan_name": "starter", "price": 129.0}, {"plan_name": "growth", "price": 279.0}],
            },
            "lead-crm-qualification": {
                "name": "Lead CRM & AI Qualification Engine",
                "packages": [{"plan_name": "starter", "price": 149.0}, {"plan_name": "growth", "price": 299.0}],
            },
            "ai-marketing-growth": {
                "name": "AI Marketing & Growth Automation",
                "packages": [{"plan_name": "starter", "price": 149.0}, {"plan_name": "growth", "price": 349.0}],
            },
        }

        def _get_service_meta(slug: str) -> Dict[str, Any]:
            if slug in active_services:
                s = active_services[slug]
                cfg = s.configuration_schema or {}
                pkgs = cfg.get("packages") or [{"plan_name": "starter", "price": 149.0}]
                return {"slug": s.slug, "name": s.name, "packages": pkgs}
            fb = fallback_catalog.get(slug, {"name": slug.replace("-", " ").title(), "packages": [{"plan_name": "starter", "price": 149.0}]})
            return {"slug": slug, "name": fb["name"], "packages": fb["packages"]}

        matches: List[Dict[str, Any]] = []

        # 1. Office Receptionist (AI Voice Agent) — primary match for phone-dependent / after-hours practices
        rec_meta = _get_service_meta("office-receptionist")
        rec_pkg = rec_meta["packages"][0]
        matches.append(
            {
                "service_slug": rec_meta["slug"],
                "service_name": rec_meta["name"],
                "observed_business_need": "24/7 inbound call answering, after-hours intake, and automated appointment booking.",
                "supporting_evidence": [s["title"] for s in signals] or ["High-value phone-dependent specialty practice."],
                "expected_workflow": (
                    "Caller dials practice -> AI Receptionist answers in <1s -> qualifies enquiry -> books slot in Cal.com "
                    "or transfers urgent calls to on-duty human staff."
                ),
                "required_integrations": ["Telnyx TeXML Voice Line", "Retell AI Voice Agent", "Cal.com Calendar"],
                "implementation_limitations": "Requires call-forwarding from practice landline and approved FAQ knowledge base.",
                "suggested_package": {
                    "plan_name": rec_pkg.get("plan_name", "starter"),
                    "monthly_price_usd": float(rec_pkg.get("price", 149.0)),
                },
            }
        )

        # 2. WhatsApp Business Concierge
        if not has_whatsapp or not has_online_booking:
            wa_meta = _get_service_meta("whatsapp-business-concierge")
            wa_pkg = wa_meta["packages"][0]
            matches.append(
                {
                    "service_slug": wa_meta["slug"],
                    "service_name": wa_meta["name"],
                    "observed_business_need": "Instant mobile patient/client messaging triage and automated appointment reminders.",
                    "supporting_evidence": ["No direct WhatsApp concierge widget or self-service booking detected."],
                    "expected_workflow": (
                        "Missed-call or web visitor receives opt-in WhatsApp message -> AI answers FAQs -> confirms booking & sends reminder."
                    ),
                    "required_integrations": ["Meta WhatsApp Cloud API", "Cal.com / Google Calendar"],
                    "implementation_limitations": "Outbound templates require Meta WABA approval and explicit user opt-in.",
                    "suggested_package": {
                        "plan_name": wa_pkg.get("plan_name", "starter"),
                        "monthly_price_usd": float(wa_pkg.get("price", 129.0)),
                    },
                }
            )

        # 3. Lead CRM & AI Qualification
        crm_meta = _get_service_meta("lead-crm-qualification")
        crm_pkg = crm_meta["packages"][0]
        matches.append(
            {
                "service_slug": crm_meta["slug"],
                "service_name": crm_meta["name"],
                "observed_business_need": "Centralized pipeline tracking for phone, web form, and WhatsApp enquiries.",
                "supporting_evidence": [f"Practice operates in competitive {lead.city} {lead.category} market."],
                "expected_workflow": "All inbound enquiries are scored 0-100, deduplicated, and queued for staff follow-up.",
                "required_integrations": ["Talox Native CRM", "Email / Calendar OAuth"],
                "implementation_limitations": "Staff must review high-priority handovers during clinical/office hours.",
                "suggested_package": {
                    "plan_name": crm_pkg.get("plan_name", "starter"),
                    "monthly_price_usd": float(crm_pkg.get("price", 149.0)),
                },
            }
        )

        return matches

    async def record_secret_shopper_test(
        self,
        session: AsyncSession,
        tenant_id: uuid.UUID,
        lead_id: uuid.UUID,
        tested_number: str,
        authorization_basis: str,
        authorized_by: Optional[uuid.UUID],
        scenario: str,
        outcome: str,
        after_hours: bool = False,
        rings_before_answer: Optional[int] = None,
        response_seconds: Optional[float] = None,
        human_handoff_ok: Optional[bool] = None,
        recording_consent: bool = False,
        notes: str = "",
    ) -> RiSecretShopperTest:
        """Record an authorized Secret Shopper test call (never auto-dials unrelated prospects)."""
        allowed_bases = {"tenant_owned_number", "written_client_authorization", "sandbox_test_line"}
        if authorization_basis not in allowed_bases:
            raise ValueError(
                f"authorization_basis must be one of {sorted(allowed_bases)} — unauthorized prospect calling is strictly prohibited."
            )
        norm = normalize_phone_e164(tested_number)
        row = RiSecretShopperTest(
            tenant_id=tenant_id,
            lead_id=lead_id,
            tested_number_e164=norm["e164"] or tested_number[:32],
            authorization_basis=authorization_basis,
            authorized_by=authorized_by,
            scenario=scenario[:80],
            performed_at=datetime.now(timezone.utc),
            after_hours=after_hours,
            outcome=outcome[:40],
            rings_before_answer=rings_before_answer,
            response_seconds=response_seconds,
            human_handoff_ok=human_handoff_ok,
            recording_consent=recording_consent,
            notes=notes,
        )
        session.add(row)
        await session.commit()
        await session.refresh(row)
        return row

    async def build_market_opportunity_report(
        self,
        session: AsyncSession,
        tenant_id: uuid.UUID,
        country: Optional[str] = None,
        city: Optional[str] = None,
        category: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Generate a market-level report separating observed facts from inferred opportunities (Section 12)."""
        stmt = select(HunterLead).where(HunterLead.tenant_id == tenant_id)
        if country:
            stmt = stmt.where(HunterLead.country == country)
        if city:
            stmt = stmt.where(HunterLead.city == city)
        if category:
            stmt = stmt.where(HunterLead.category == category)
        res = await session.execute(stmt.limit(300))
        leads = list(res.scalars().all())

        total = len(leads)
        with_website = sum(1 for l in leads if l.website)
        with_phone = sum(1 for l in leads if l.phone)
        with_email = sum(1 for l in leads if l.email)
        with_online_booking = 0
        with_whatsapp = 0
        with_public_pricing = 0
        qualified_70_plus = sum(1 for l in leads if (l.interest_score or 0) >= 70)

        for l in leads:
            cs = (l.metadata_ or {}).get("crawl_summary") or {}
            if cs.get("booking_systems"):
                with_online_booking += 1
            if cs.get("has_whatsapp_link"):
                with_whatsapp += 1
            if l.pricing_info or cs.get("pricing_mentions"):
                with_public_pricing += 1

        return {
            "filters": {"country": country, "city": city, "category": category},
            "observed_market_facts": {
                "total_businesses_analyzed": total,
                "businesses_with_public_website": with_website,
                "businesses_with_public_phone": with_phone,
                "businesses_with_public_email": with_email,
                "businesses_with_self_service_online_booking": with_online_booking,
                "businesses_with_whatsapp_concierge": with_whatsapp,
                "businesses_with_public_pricing": with_public_pricing,
                "qualified_opportunities_score_70_plus": qualified_70_plus,
            },
            "inferred_market_opportunities": [
                f"{max(0, total - with_online_booking)} of {total} analyzed businesses lack self-service online booking calendars.",
                f"{max(0, total - with_whatsapp)} of {total} analyzed businesses have no instant WhatsApp concierge link.",
                "High suitability for Talox Office Receptionist (24/7 AI Voice) + WhatsApp Business Concierge packages.",
            ],
            "generated_at": datetime.now(timezone.utc).isoformat(),
        }


ri_competitor_and_diagnosis_service = RiCompetitorAndDiagnosisService()
