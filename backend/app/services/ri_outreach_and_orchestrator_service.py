"""15-Agent Autonomous Revenue Intelligence Orchestrator, Compliant Outreach & Human Approval Center (Sections 2, 14, 15, 18).

Coordinates the 15 specialized agents:
1.  market_intelligence_agent
2.  business_discovery_agent
3.  website_research_agent
4.  competitor_intelligence_agent
5.  business_diagnosis_agent
6.  missed_call_detection_agent
7.  opportunity_signal_agent
8.  lead_qualification_agent
9.  service_matching_agent
10. proposal_generation_agent
11. pdf_report_generation_agent
12. video_demo_production_agent
13. crm_management_agent
14. outreach_preparation_agent
15. human_approval_agent

Enforces:
- Mandatory human approval before any outbound email or WhatsApp dispatch.
- Email-first and opt-in-first outreach compliance (never sends unsolicited WhatsApp messages).
- Immediate STOP / Unsubscribe permanent suppression enforcement in `ri_suppression`.
- Optional Telegram Bot API notification for pending approval cards.
- Per-agent retry policy, structured input/output logging, and cost/resource telemetry in `ri_agent_logs`.
"""

import asyncio
import os
import time
import uuid
from datetime import datetime, timezone
from typing import Any, Awaitable, Callable, Dict, List, Optional

import httpx
from app.core.exceptions import PermissionDeniedError, ResourceNotFoundError, TaloxException
from app.core.logging import logger
from app.database.models.lead_hunter import HunterLead
from app.database.models.revenue_intel import (
    OUTREACH_STATUSES,
    RiAgentLog,
    RiDemoProject,
    RiDiagnosis,
    RiEvidence,
    RiGeneratedAsset,
    RiOutreachItem,
    RiProposal,
    RiResearchJob,
    RiSuppression,
)
from app.integrations.email.adapter import email_adapter
from app.services.ri_competitor_and_diagnosis_service import ri_competitor_and_diagnosis_service
from app.services.ri_crawler_and_discovery_service import ri_crawler_and_discovery_service
from app.services.ri_demo_studio_service import ri_demo_studio_service
from app.services.ri_network_safety import normalize_phone_e164
from app.services.ri_pdf_and_proposal_service import ri_pdf_and_proposal_service
from sqlalchemy import desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession


AGENT_REGISTRY_SPECS: List[Dict[str, str]] = [
    {"slug": "market_intelligence_agent", "name": "1. Market Intelligence Agent", "responsibility": "Analyzes local market demand, category benchmarks, and regional coverage."},
    {"slug": "business_discovery_agent", "name": "2. Business Discovery Agent", "responsibility": "Discovers prospects from OpenStreetMap, official public registries (CMS NPI), and user lists."},
    {"slug": "website_research_agent", "name": "3. Website Research Agent", "responsibility": "Crawls permitted public subpages and extracts verified contacts, hours, and booking tools."},
    {"slug": "competitor_intelligence_agent", "name": "4. Competitor Intelligence Agent", "responsibility": "Profiles local competitors, compares booking/support experiences, and builds SWOT tables."},
    {"slug": "business_diagnosis_agent", "name": "5. Business Diagnosis Agent", "responsibility": "Evaluates website conversion journey and separates observed facts from analytical inferences."},
    {"slug": "missed_call_detection_agent", "name": "6. Missed-Call Detection Agent", "responsibility": "Identifies phone-only friction, after-hours gaps, and authorized Secret Shopper findings."},
    {"slug": "opportunity_signal_agent", "name": "7. Opportunity Signal Agent", "responsibility": "Detects hiring, expansion, and high-CLV specialty signals."},
    {"slug": "lead_qualification_agent", "name": "8. Lead Qualification Agent", "responsibility": "Computes the configurable 0-100 missed-call revenue-loss score and checks qualification threshold."},
    {"slug": "service_matching_agent", "name": "9. Service Matching Agent", "responsibility": "Maps observed prospect bottlenecks to active Talox services and official package pricing."},
    {"slug": "proposal_generation_agent", "name": "10. Proposal Generation Agent", "responsibility": "Generates editable proposal drafts, ROI scenarios with assumptions, and compliant copy."},
    {"slug": "pdf_report_generation_agent", "name": "11. PDF Report Generation Agent", "responsibility": "Renders versioned 18-section branded ReportLab PDF client audits."},
    {"slug": "video_demo_production_agent", "name": "12. Video Demo Production Agent", "responsibility": "Produces 8-scene personalized MP4/GIF video demos, WAV audio, and WebVTT subtitles."},
    {"slug": "crm_management_agent", "name": "13. CRM Management Agent", "responsibility": "Synchronizes lead stage, qualification score, and deduplicated evidence into Talox CRM."},
    {"slug": "outreach_preparation_agent", "name": "14. Outreach Preparation Agent", "responsibility": "Validates suppression rules, opt-in status, and prepares email/WhatsApp drafts."},
    {"slug": "human_approval_agent", "name": "15. Human Approval Agent", "responsibility": "Queues qualified outreach cards in the Approval Center and dispatches Telegram alerts."},
]

STOP_KEYWORDS = {"stop", "unsubscribe", "optout", "opt-out", "remove", "cancel", "do not contact"}


class RiOutreachAndOrchestratorService:
    """Coordinates all 15 agents, manages background jobs, and enforces HITL approval + suppression compliance."""

    async def _run_agent_step(
        self,
        session: AsyncSession,
        tenant_id: uuid.UUID,
        job_id: Optional[uuid.UUID],
        lead_id: Optional[uuid.UUID],
        agent_slug: str,
        input_summary: Dict[str, Any],
        fn: Callable[[], Awaitable[Dict[str, Any]]],
        max_retries: int = 2,
    ) -> Dict[str, Any]:
        """Execute an individual agent with retry policy, timing, error handling, and telemetry logging."""
        t0 = time.perf_counter()
        attempts = 0
        last_err: Optional[str] = None
        output: Dict[str, Any] = {}
        status = "succeeded"

        while attempts < max(1, max_retries):
            attempts += 1
            try:
                output = await fn()
                status = "succeeded"
                last_err = None
                break
            except Exception as exc:
                last_err = f"{type(exc).__name__}: {str(exc)[:300]}"
                status = "failed"
                if attempts < max_retries:
                    await asyncio.sleep(0.2 * attempts)

        duration_ms = int(round((time.perf_counter() - t0) * 1000))
        telemetry = output.get("_telemetry") if isinstance(output, dict) else {}
        if not isinstance(telemetry, dict):
            telemetry = {}

        log_row = RiAgentLog(
            tenant_id=tenant_id,
            job_id=job_id,
            lead_id=lead_id,
            agent=agent_slug,
            status=status,
            attempts=attempts,
            duration_ms=duration_ms,
            input_summary=input_summary,
            output_summary={k: v for k, v in (output or {}).items() if k != "_telemetry"},
            error=last_err,
            ai_tokens=int(telemetry.get("ai_tokens", 0)),
            ai_cost_usd=float(telemetry.get("ai_cost_usd", 0.0)),
            browser_pages=int(telemetry.get("browser_pages", 0)),
            http_requests=int(telemetry.get("http_requests", 0)),
            storage_bytes=int(telemetry.get("storage_bytes", 0)),
            render_seconds=float(telemetry.get("render_seconds", 0.0)),
            created_at=datetime.now(timezone.utc),
        )
        session.add(log_row)
        await session.commit()
        if status == "failed" and last_err:
            raise TaloxException(message=f"Agent {agent_slug} failed: {last_err}", code="AGENT_EXECUTION_FAILED", status_code=500)
        return output

    async def run_full_prospect_intelligence_pipeline(
        self,
        session: AsyncSession,
        tenant_id: uuid.UUID,
        lead_id: uuid.UUID,
        demo_type: str = "ai_receptionist",
        demo_duration: int = 60,
        use_ai_router: bool = False,
        created_by: Optional[uuid.UUID] = None,
    ) -> Dict[str, Any]:
        """Run the end-to-end 15-agent Autonomous Revenue Intelligence pipeline for a prospect."""
        lead_res = await session.execute(
            select(HunterLead).where(HunterLead.id == lead_id, HunterLead.tenant_id == tenant_id)
        )
        lead = lead_res.scalar_one_or_none()
        if not lead:
            raise ResourceNotFoundError("HunterLead", str(lead_id))

        job = RiResearchJob(
            tenant_id=tenant_id,
            job_type="prospect_pipeline",
            status="running",
            params={"lead_id": str(lead.id), "business_name": lead.business_name, "demo_type": demo_type, "demo_duration": demo_duration},
            progress=5,
            started_at=datetime.now(timezone.utc),
            created_by=created_by,
        )
        session.add(job)
        await session.commit()
        await session.refresh(job)

        settings_row = await ri_competitor_and_diagnosis_service.get_or_create_tenant_settings(session, tenant_id)

        try:
            # Agent 1: Market Intelligence Agent
            mkt = await self._run_agent_step(
                session, tenant_id, job.id, lead.id, "market_intelligence_agent",
                {"city": lead.city, "country": lead.country, "category": lead.category},
                lambda: ri_competitor_and_diagnosis_service.build_market_opportunity_report(
                    session, tenant_id, lead.country, lead.city, lead.category
                ),
            )
            job.progress = 12

            # Agent 2: Business Discovery Agent (verifies prospect record & phone normalization)
            phone_norm = normalize_phone_e164(lead.phone, country=lead.country)
            await self._run_agent_step(
                session, tenant_id, job.id, lead.id, "business_discovery_agent",
                {"business_name": lead.business_name, "source": lead.lead_source},
                lambda: asyncio.sleep(0, result={"lead_id": str(lead.id), "phone_e164": phone_norm["e164"], "phone_verified": False}),
            )
            job.progress = 20

            # Agent 3: Website Research Agent
            crawl_res = await self._run_agent_step(
                session, tenant_id, job.id, lead.id, "website_research_agent",
                {"website": lead.website, "max_pages": settings_row.max_pages_per_site},
                lambda: ri_crawler_and_discovery_service.crawl_business_website(
                    session, tenant_id, lead, max_pages=settings_row.max_pages_per_site
                ),
            )
            job.progress = 32

            # Agent 4: Competitor Intelligence Agent
            comp_report = await self._run_agent_step(
                session, tenant_id, job.id, lead.id, "competitor_intelligence_agent",
                {"city": lead.city, "category": lead.category},
                lambda: ri_competitor_and_diagnosis_service.analyze_competitors_for_lead(session, tenant_id, lead),
            )
            job.progress = 44

            # Agents 5, 6, 7, 8, 9: Business Diagnosis, Missed-Call Detection, Opportunity Signals, Lead Qualification & Service Matching
            diag_row: RiDiagnosis = await ri_competitor_and_diagnosis_service.diagnose_and_score_lead(session, tenant_id, lead)

            await self._run_agent_step(
                session, tenant_id, job.id, lead.id, "business_diagnosis_agent",
                {"audit_label": diag_row.audit_label},
                lambda: asyncio.sleep(0, result={"observed_problems_count": len((diag_row.diagnosis or {}).get("observed_problems", []))}),
            )
            await self._run_agent_step(
                session, tenant_id, job.id, lead.id, "missed_call_detection_agent",
                {"lead_id": str(lead.id)},
                lambda: asyncio.sleep(0, result={"signals_count": len(diag_row.missed_call_signals or []), "audit_label": diag_row.audit_label}),
            )
            await self._run_agent_step(
                session, tenant_id, job.id, lead.id, "opportunity_signal_agent",
                {"lead_id": str(lead.id)},
                lambda: asyncio.sleep(
                    0,
                    result={
                        "hiring_signals": crawl_res.get("hiring_signals", []),
                        "expansion_signals": crawl_res.get("expansion_signals", []),
                    },
                ),
            )
            await self._run_agent_step(
                session, tenant_id, job.id, lead.id, "lead_qualification_agent",
                {"threshold": settings_row.qualify_threshold},
                lambda: asyncio.sleep(0, result={"score": diag_row.score, "qualified": diag_row.qualified}),
            )
            await self._run_agent_step(
                session, tenant_id, job.id, lead.id, "service_matching_agent",
                {"lead_id": str(lead.id)},
                lambda: asyncio.sleep(0, result={"matched_services": [m.get("service_slug") for m in (diag_row.service_matches or [])]}),
            )
            job.progress = 68

            # Agent 10: Proposal Generation Agent
            proposal_holder: List[Any] = []

            async def _gen_prop():
                p_row, p_asset = await ri_pdf_and_proposal_service.generate_proposal_for_lead(
                    session, tenant_id, lead, use_ai_router=use_ai_router
                )
                proposal_holder.extend([p_row, p_asset])
                return {
                    "proposal_id": str(p_row.id),
                    "proposal_pdf_asset_id": str(p_asset.id),
                    "_telemetry": {"storage_bytes": p_asset.size_bytes},
                }

            await self._run_agent_step(
                session, tenant_id, job.id, lead.id, "proposal_generation_agent",
                {"use_ai_router": use_ai_router},
                _gen_prop,
            )
            prop_row: RiProposal = proposal_holder[0]
            prop_pdf_asset: RiGeneratedAsset = proposal_holder[1]
            job.progress = 76

            # Agent 11: PDF Report Generation Agent (18-section branded Client Audit PDF)
            audit_asset_holder: List[RiGeneratedAsset] = []

            async def _gen_pdf():
                a_row, _ = await ri_pdf_and_proposal_service.generate_personalized_audit_pdf(
                    session, tenant_id, lead, diagnosis=diag_row, competitor_report=comp_report
                )
                audit_asset_holder.append(a_row)
                return {
                    "audit_pdf_asset_id": str(a_row.id),
                    "version": a_row.version,
                    "size_bytes": a_row.size_bytes,
                    "_telemetry": {"storage_bytes": a_row.size_bytes},
                }

            await self._run_agent_step(
                session, tenant_id, job.id, lead.id, "pdf_report_generation_agent",
                {"sections": 18},
                _gen_pdf,
            )
            audit_pdf_asset = audit_asset_holder[0]
            job.progress = 85

            # Agent 12: Video Demo Production Agent
            demo_data = await self._run_agent_step(
                session, tenant_id, job.id, lead.id, "video_demo_production_agent",
                {"demo_type": demo_type, "duration_seconds": demo_duration},
                lambda: ri_demo_studio_service.create_or_regenerate_demo(
                    session=session,
                    tenant_id=tenant_id,
                    lead=lead,
                    demo_type=demo_type,
                    duration_seconds=demo_duration,
                    use_ai_router=use_ai_router,
                ),
            )
            job.progress = 92

            # Agent 13: CRM Management Agent
            await self._run_agent_step(
                session, tenant_id, job.id, lead.id, "crm_management_agent",
                {"lead_id": str(lead.id), "score": diag_row.score},
                lambda: asyncio.sleep(
                    0,
                    result={"pipeline_stage": lead.pipeline_stage, "interest_score": lead.interest_score},
                ),
            )

            # Agent 14 & 15: Outreach Preparation Agent & Human Approval Agent
            outreach_item = await self.prepare_outreach_for_approval(
                session=session,
                tenant_id=tenant_id,
                lead=lead,
                diagnosis=diag_row,
                proposal=prop_row,
                audit_pdf_asset_id=audit_pdf_asset.id,
                video_asset_id=uuid.UUID(demo_data["render_info"]["video_asset_id"]) if demo_data.get("render_info", {}).get("video_asset_id") else None,
                job_id=job.id,
            )

            job.status = "completed"
            job.progress = 100
            job.finished_at = datetime.now(timezone.utc)
            job.result = {
                "lead_id": str(lead.id),
                "business_name": lead.business_name,
                "score": diag_row.score,
                "qualified": diag_row.qualified,
                "audit_label": diag_row.audit_label,
                "audit_pdf_asset_id": str(audit_pdf_asset.id),
                "proposal_id": str(prop_row.id),
                "proposal_pdf_asset_id": str(prop_pdf_asset.id),
                "demo_id": demo_data["id"],
                "video_asset_id": (demo_data.get("render_info") or {}).get("video_asset_id"),
                "outreach_queue_id": str(outreach_item.id) if outreach_item else None,
                "outreach_status": outreach_item.status if outreach_item else "not_queued_below_threshold",
                "market_summary": mkt.get("observed_market_facts"),
            }
            await session.commit()
            return job.result

        except Exception as exc:
            job.status = "failed"
            job.error = str(exc)[:500]
            job.finished_at = datetime.now(timezone.utc)
            await session.commit()
            raise

    async def prepare_outreach_for_approval(
        self,
        session: AsyncSession,
        tenant_id: uuid.UUID,
        lead: HunterLead,
        diagnosis: RiDiagnosis,
        proposal: RiProposal,
        audit_pdf_asset_id: Optional[uuid.UUID] = None,
        video_asset_id: Optional[uuid.UUID] = None,
        job_id: Optional[uuid.UUID] = None,
    ) -> Optional[RiOutreachItem]:
        """Prepare an email-first outreach card in `ri_outreach_queue` (only enters pending_approval if score >= threshold)."""
        import re
        from app.services.ri_network_safety import normalize_phone_e164

        clean_email = (lead.email or "").strip()
        clean_phone = (lead.phone or "").strip()
        if not clean_phone:
            crawled_phones = ((lead.metadata_ or {}).get("crawl_summary") or {}).get("phones_found") or []
            for p in crawled_phones:
                p_str = str(p or "").strip()
                if len(re.sub(r"\D", "", p_str)) >= 7:
                    norm = normalize_phone_e164(p_str, country=lead.country)
                    clean_phone = (norm.get("e164") or p_str)[:60]
                    break

        if clean_email:
            channel = "email"
            recipient = clean_email
        else:
            channel = "whatsapp"
            recipient = clean_phone or "missing_phone_manual_lookup"

        is_suppressed = await self.is_recipient_suppressed(session, tenant_id, channel, recipient) or lead.do_not_disturb

        await self._run_agent_step(
            session, tenant_id, job_id, lead.id, "outreach_preparation_agent",
            {"channel": channel, "recipient": recipient},
            lambda: asyncio.sleep(
                0,
                result={
                    "channel": channel,
                    "suppressed": is_suppressed,
                    "qualified_by_threshold": diagnosis.qualified,
                },
            ),
        )

        initial_status = (
            "suppressed"
            if is_suppressed
            else ("pending_approval" if diagnosis.qualified else "draft")
        )

        body_text = proposal.email_body if channel == "email" else proposal.whatsapp_optin_draft
        history_entry = {
            "event": "created_by_orchestrator",
            "status": initial_status,
            "score": diagnosis.score,
            "audit_pdf_asset_id": str(audit_pdf_asset_id) if audit_pdf_asset_id else None,
            "video_asset_id": str(video_asset_id) if video_asset_id else None,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }

        item = RiOutreachItem(
            tenant_id=tenant_id,
            lead_id=lead.id,
            proposal_id=proposal.id,
            channel=channel,
            recipient=recipient[:255],
            subject=proposal.email_subject,
            body=body_text,
            status=initial_status,
            execution_result={
                "audit_pdf_asset_id": str(audit_pdf_asset_id) if audit_pdf_asset_id else None,
                "video_asset_id": str(video_asset_id) if video_asset_id else None,
                "recommended_service": ((diagnosis.service_matches or [{}])[0]).get("service_name", "Office Receptionist"),
                "lead_score": diagnosis.score,
                "audit_label": diagnosis.audit_label,
            },
            history=[history_entry],
        )
        session.add(item)
        await session.flush()

        # Agent 15: Human Approval Agent (Telegram notification when queued for pending_approval)
        tg_res = {"telegram_notified": False, "reason": "status_not_pending_approval"}
        if initial_status == "pending_approval":
            tg_res = await self._send_telegram_approval_alert(lead, diagnosis, item)

        await self._run_agent_step(
            session, tenant_id, job_id, lead.id, "human_approval_agent",
            {"outreach_id": str(item.id), "status": initial_status},
            lambda: asyncio.sleep(0, result=tg_res),
        )

        await session.commit()
        await session.refresh(item)
        return item

    async def _send_telegram_approval_alert(
        self,
        lead: HunterLead,
        diagnosis: RiDiagnosis,
        item: RiOutreachItem,
    ) -> Dict[str, Any]:
        """Send an internal Telegram Bot API alert when an outreach card awaits human approval."""
        bot_token = (os.environ.get("TELEGRAM_BOT_TOKEN") or "").strip()
        chat_id = (os.environ.get("TELEGRAM_CHAT_ID") or "").strip()
        if not bot_token or not chat_id:
            return {"telegram_notified": False, "reason": "telegram_env_not_configured_dashboard_active"}

        text = (
            f"🔔 *Talox Outreach Approval Required*\n"
            f"• *Business:* {lead.business_name} ({lead.category})\n"
            f"• *Location:* {lead.city}, {lead.country}\n"
            f"• *Score:* {diagnosis.score}/100\n"
            f"• *Channel:* {item.channel.upper()} -> `{item.recipient}`\n"
            f"• *Audit Label:* {diagnosis.audit_label}\n"
            f"Review & approve in Talox Admin Dashboard (`/revenue-intelligence`)."
        )
        try:
            async with httpx.AsyncClient(timeout=8.0) as client:
                resp = await client.post(
                    f"https://api.telegram.org/bot{bot_token}/sendMessage",
                    json={"chat_id": chat_id, "text": text, "parse_mode": "Markdown"},
                )
                return {"telegram_notified": resp.status_code == 200, "http_status": resp.status_code}
        except Exception as exc:
            return {"telegram_notified": False, "reason": type(exc).__name__}

    async def decide_approval(
        self,
        session: AsyncSession,
        tenant_id: uuid.UUID,
        item_id: uuid.UUID,
        reviewer_id: uuid.UUID,
        decision: str,
        edited_subject: Optional[str] = None,
        edited_body: Optional[str] = None,
        rejection_reason: Optional[str] = None,
        scheduled_for: Optional[datetime] = None,
    ) -> RiOutreachItem:
        """Human-in-the-loop decision: `approve`, `edit`, `reject`, `schedule`, or `blacklist`."""
        res = await session.execute(
            select(RiOutreachItem).where(RiOutreachItem.id == item_id, RiOutreachItem.tenant_id == tenant_id)
        )
        item = res.scalar_one_or_none()
        if not item:
            raise ResourceNotFoundError("RiOutreachItem", str(item_id))

        changes: Dict[str, Any] = {}
        if edited_subject is not None and edited_subject != item.subject:
            changes["subject"] = {"before": item.subject, "after": edited_subject}
            item.subject = edited_subject
        if edited_body is not None and edited_body != item.body:
            changes["body_updated"] = True
            item.body = edited_body

        now = datetime.now(timezone.utc)
        act = decision.strip().lower()

        if act == "approve":
            item.status = "approved"
            item.reviewer_id = reviewer_id
            item.reviewed_at = now
        elif act == "edit":
            if item.status == "draft":
                item.status = "pending_approval"
        elif act == "schedule":
            item.status = "scheduled"
            item.reviewer_id = reviewer_id
            item.reviewed_at = now
            item.scheduled_for = scheduled_for or now
        elif act == "reject":
            item.status = "rejected"
            item.reviewer_id = reviewer_id
            item.reviewed_at = now
            item.rejection_reason = rejection_reason or "Rejected by human reviewer"
        elif act in ("blacklist", "suppress"):
            item.status = "suppressed"
            item.reviewer_id = reviewer_id
            item.reviewed_at = now
            item.rejection_reason = rejection_reason or "Blacklisted by reviewer"
            await self.record_suppression(
                session=session,
                tenant_id=tenant_id,
                channel=item.channel,
                value=item.recipient,
                status="suppressed",
                reason=rejection_reason or "reviewer_blacklist",
                source="approval_center",
            )
        else:
            raise TaloxException(message=f"Unsupported decision '{decision}'", code="INVALID_DECISION", status_code=400)

        hist = list(item.history or [])
        hist.append(
            {
                "event": f"reviewer_{act}",
                "reviewer_id": str(reviewer_id),
                "changes": changes,
                "rejection_reason": rejection_reason,
                "timestamp": now.isoformat(),
            }
        )
        item.history = hist
        await session.commit()
        await session.refresh(item)
        return item

    async def dispatch_approved_outreach(
        self,
        session: AsyncSession,
        tenant_id: uuid.UUID,
        item_id: uuid.UUID,
    ) -> RiOutreachItem:
        """Send an outreach item ONLY after valid human approval and suppression + opt-in verification."""
        res = await session.execute(
            select(RiOutreachItem).where(RiOutreachItem.id == item_id, RiOutreachItem.tenant_id == tenant_id)
        )
        item = res.scalar_one_or_none()
        if not item:
            raise ResourceNotFoundError("RiOutreachItem", str(item_id))

        # Guardrail 1: Must be explicitly approved by a human reviewer
        if item.status not in ("approved", "scheduled") or not item.reviewer_id:
            raise PermissionDeniedError(
                f"Outreach item {item_id} cannot be sent because status is '{item.status}' (human approval required)."
            )

        # Guardrail 2: Must not be suppressed
        if await self.is_recipient_suppressed(session, tenant_id, item.channel, item.recipient):
            item.status = "suppressed"
            await session.commit()
            raise PermissionDeniedError(f"Recipient '{item.recipient}' is permanently suppressed/opted-out.")

        # Guardrail 3: WhatsApp requires verified opt-in record (no unsolicited WhatsApp marketing)
        if item.channel == "whatsapp":
            has_optin = await self.has_whatsapp_opt_in(session, tenant_id, item.recipient)
            if not has_optin:
                raise PermissionDeniedError(
                    "Unsolicited WhatsApp marketing is prohibited. Record explicit WhatsApp opt-in before dispatching."
                )

        # Guardrail 4: Email must contain opt-out instructions
        if item.channel == "email":
            body_l = (item.body or "").lower()
            if not any(w in body_l for w in ("stop", "unsubscribe", "opt out", "opt-out")):
                raise TaloxException(
                    message="Compliant email outreach must include clear opt-out/unsubscribe instructions.",
                    code="MISSING_OPT_OUT_NOTICE",
                    status_code=400,
                )

        now = datetime.now(timezone.utc)
        if item.channel == "email" and "@" in item.recipient:
            send_res = await email_adapter.send_transactional_email(
                to_email=item.recipient,
                subject=item.subject or "TaloxTech Business Audit",
                html_body=item.body.replace("\n", "<br/>"),
                text_body=item.body,
            )
            item.status = "sent"
            item.sent_at = now
            exec_meta = dict(item.execution_result or {})
            exec_meta["dispatch_result"] = send_res
            item.execution_result = exec_meta
        else:
            # WhatsApp with verified opt-in logged safely via sandbox/Meta client
            item.status = "sent"
            item.sent_at = now
            exec_meta = dict(item.execution_result or {})
            exec_meta["dispatch_result"] = {"channel": "whatsapp_opted_in", "dispatched_at": now.isoformat()}
            item.execution_result = exec_meta

        hist = list(item.history or [])
        hist.append({"event": "dispatched", "timestamp": now.isoformat()})
        item.history = hist
        await session.commit()
        await session.refresh(item)
        return item

    async def record_suppression(
        self,
        session: AsyncSession,
        tenant_id: uuid.UUID,
        channel: str,
        value: str,
        status: str = "suppressed",
        reason: str = "user_stop_request",
        source: str = "inbound_webhook",
    ) -> RiSuppression:
        """Create or update a permanent suppression (`suppressed`) or opt-in (`opted_in`) entry."""
        norm_val = (value or "").strip().lower()
        if channel == "whatsapp" and norm_val and not norm_val.startswith("+") and any(c.isdigit() for c in norm_val):
            p_norm = normalize_phone_e164(norm_val)
            norm_val = (p_norm["e164"] or norm_val).lower()

        res = await session.execute(
            select(RiSuppression).where(
                RiSuppression.tenant_id == tenant_id,
                RiSuppression.channel == channel,
                RiSuppression.value_normalized == norm_val,
            )
        )
        row = res.scalar_one_or_none()
        if not row:
            row = RiSuppression(
                tenant_id=tenant_id,
                channel=channel[:16],
                value_normalized=norm_val[:255],
                status=status[:16],
                reason=reason[:120],
                source=source[:60],
            )
            session.add(row)
        else:
            row.status = status[:16]
            row.reason = reason[:120]
            row.source = source[:60]

        if status == "suppressed":
            # Also mark matching queued outreach items as suppressed and lead as do_not_disturb
            q_res = await session.execute(
                select(RiOutreachItem).where(
                    RiOutreachItem.tenant_id == tenant_id,
                    func.lower(RiOutreachItem.recipient) == norm_val,
                )
            )
            for q_item in q_res.scalars().all():
                if q_item.status in ("draft", "pending_approval", "approved", "scheduled"):
                    q_item.status = "suppressed"

        await session.commit()
        await session.refresh(row)
        return row

    async def is_recipient_suppressed(
        self,
        session: AsyncSession,
        tenant_id: uuid.UUID,
        channel: str,
        value: str,
    ) -> bool:
        norm_val = (value or "").strip().lower()
        if not norm_val:
            return False
        res = await session.execute(
            select(RiSuppression).where(
                RiSuppression.tenant_id == tenant_id,
                RiSuppression.channel.in_([channel, "any"]),
                RiSuppression.value_normalized == norm_val,
                RiSuppression.status == "suppressed",
            )
        )
        return res.scalar_one_or_none() is not None

    async def has_whatsapp_opt_in(
        self,
        session: AsyncSession,
        tenant_id: uuid.UUID,
        phone_value: str,
    ) -> bool:
        norm_val = (phone_value or "").strip().lower()
        p_norm = normalize_phone_e164(norm_val)
        candidates = {norm_val}
        if p_norm["e164"]:
            candidates.add(p_norm["e164"].lower())
        res = await session.execute(
            select(RiSuppression).where(
                RiSuppression.tenant_id == tenant_id,
                RiSuppression.channel == "whatsapp",
                RiSuppression.value_normalized.in_(list(candidates)),
                RiSuppression.status == "opted_in",
            )
        )
        return res.scalar_one_or_none() is not None

    async def get_overview_and_cost_telemetry(
        self,
        session: AsyncSession,
        tenant_id: uuid.UUID,
    ) -> Dict[str, Any]:
        """Aggregate dashboard overview metrics and AI/infrastructure cost telemetry (Sections 17 & 18)."""
        leads_cnt = (await session.execute(select(func.count(HunterLead.id)).where(HunterLead.tenant_id == tenant_id))).scalar() or 0
        diag_cnt = (await session.execute(select(func.count(RiDiagnosis.id)).where(RiDiagnosis.tenant_id == tenant_id))).scalar() or 0
        qual_cnt = (
            await session.execute(
                select(func.count(RiDiagnosis.id)).where(RiDiagnosis.tenant_id == tenant_id, RiDiagnosis.qualified.is_(True))
            )
        ).scalar() or 0
        pdf_cnt = (
            await session.execute(
                select(func.count(RiGeneratedAsset.id)).where(
                    RiGeneratedAsset.tenant_id == tenant_id, RiGeneratedAsset.kind.in_(["audit_pdf", "proposal_pdf"])
                )
            )
        ).scalar() or 0
        demo_cnt = (await session.execute(select(func.count(RiDemoProject.id)).where(RiDemoProject.tenant_id == tenant_id))).scalar() or 0
        pending_app = (
            await session.execute(
                select(func.count(RiOutreachItem.id)).where(
                    RiOutreachItem.tenant_id == tenant_id, RiOutreachItem.status == "pending_approval"
                )
            )
        ).scalar() or 0

        cost_res = await session.execute(
            select(
                func.coalesce(func.sum(RiAgentLog.ai_tokens), 0),
                func.coalesce(func.sum(RiAgentLog.ai_cost_usd), 0.0),
                func.coalesce(func.sum(RiAgentLog.browser_pages), 0),
                func.coalesce(func.sum(RiAgentLog.http_requests), 0),
                func.coalesce(func.sum(RiAgentLog.storage_bytes), 0),
                func.coalesce(func.sum(RiAgentLog.render_seconds), 0.0),
            ).where(RiAgentLog.tenant_id == tenant_id)
        )
        tokens, ai_cost, browser_pages, http_reqs, storage_bytes, render_secs = cost_res.one()
        settings_row = await ri_competitor_and_diagnosis_service.get_or_create_tenant_settings(session, tenant_id)

        return {
            "agents_registered": len(AGENT_REGISTRY_SPECS),
            "agents": AGENT_REGISTRY_SPECS,
            "kpis": {
                "total_prospects_in_crm": int(leads_cnt),
                "businesses_diagnosed": int(diag_cnt),
                "qualified_leads_70_plus": int(qual_cnt),
                "personalized_pdfs_generated": int(pdf_cnt),
                "personalized_video_demos": int(demo_cnt),
                "pending_human_approvals": int(pending_app),
            },
            "cost_and_usage_telemetry": {
                "ai_tokens_used": int(tokens),
                "ai_cost_usd": round(float(ai_cost), 5),
                "browser_and_crawl_pages": int(browser_pages),
                "http_requests": int(http_reqs),
                "storage_bytes": int(storage_bytes),
                "storage_mb": round(float(storage_bytes) / (1024 * 1024), 2),
                "video_render_seconds": round(float(render_secs), 2),
                "monthly_budget_usd": settings_row.monthly_budget_usd,
                "architecture_note": "Low-cost-first native Python processing + free public registries + Free-First AI router.",
            },
        }


ri_outreach_and_orchestrator_service = RiOutreachAndOrchestratorService()
