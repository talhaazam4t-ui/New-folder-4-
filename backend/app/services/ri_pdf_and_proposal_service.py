"""Personalized Client 18-Section PDF Audit Generator & Proposal Studio (Sections 9 & 13).

Features:
1. Branded Multi-Section ReportLab PDF Audit Generator covering all 18 required sections:
   1. Business name and branding
   2. Business overview
   3. Public website audit
   4. Business contact and booking journey
   5. Identified operational weaknesses
   6. Missed-call vulnerability evidence
   7. Public review observations where permitted
   8. Competitor comparison table
   9. Potential missed opportunity analysis
   10. Estimated revenue-loss scenarios (Low / Medium / High with explicit assumption labels)
   11. AI Receptionist solution
   12. AI Customer Support recommendations
   13. Appointment booking automation
   14. Customer journey improvement
   15. Recommended implementation plan
   16. Potential business benefits
   17. Limitations and assumptions
   18. Talox contact information and next steps
2. Tenant-Scoped Asset Storage & Version History:
   - Saves PDFs under isolated tenant directories (`<storage_root>/<tenant_id>/<lead_id>/...`),
     verifies path traversal protection, and tracks `version`, `sha256`, and `size_bytes` in `ri_generated_assets`.
3. Personalized Proposal Studio:
   - Generates editable proposal drafts, Proposal PDFs, compliant email drafts, and WhatsApp opt-in drafts.
   - Uses existing Talox AI Router when requested, with 100% deterministic template fallback.
"""

import base64
import hashlib
import io
import os
import tempfile
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from xml.sax.saxutils import escape

from app.core.exceptions import PermissionDeniedError, ResourceNotFoundError
from app.database.models.lead_hunter import HunterLead
from app.database.models.revenue_intel import (
    RiCompetitorProfile,
    RiDiagnosis,
    RiEvidence,
    RiGeneratedAsset,
    RiProposal,
)
from app.integrations.ai_providers.router import route_and_execute_ai_task
from app.services.ri_competitor_and_diagnosis_service import ri_competitor_and_diagnosis_service
from reportlab.graphics.charts.barcharts import VerticalBarChart
from reportlab.graphics.shapes import Drawing
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    HRFlowable,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession


ASSET_STORAGE_ROOT = Path(os.environ.get("TALOX_RI_STORAGE_DIR") or (Path(tempfile.gettempdir()) / "talox_ri_storage"))


def get_tenant_asset_dir(tenant_id: uuid.UUID, lead_id: uuid.UUID) -> Path:
    base = ASSET_STORAGE_ROOT.resolve()
    target = (base / str(tenant_id) / str(lead_id)).resolve()
    if not str(target).startswith(str(base)):
        raise PermissionDeniedError("Invalid storage path traversal attempt")
    target.mkdir(parents=True, exist_ok=True)
    return target


class RiPdfAndProposalService:
    """Produces versioned 18-section personalized Audit PDFs, Proposal PDFs, and editable Proposal Studio records."""

    async def generate_personalized_audit_pdf(
        self,
        session: AsyncSession,
        tenant_id: uuid.UUID,
        lead: HunterLead,
        diagnosis: Optional[RiDiagnosis] = None,
        competitor_report: Optional[Dict[str, Any]] = None,
    ) -> Tuple[RiGeneratedAsset, bytes]:
        """Generate a branded 18-section Talox Client Audit PDF for `lead` and persist versioned metadata."""
        if not diagnosis:
            diag_res = await session.execute(
                select(RiDiagnosis).where(RiDiagnosis.tenant_id == tenant_id, RiDiagnosis.lead_id == lead.id)
            )
            diagnosis = diag_res.scalar_one_or_none()
            if not diagnosis:
                diagnosis = await ri_competitor_and_diagnosis_service.diagnose_and_score_lead(session, tenant_id, lead)

        if not competitor_report:
            competitor_report = await ri_competitor_and_diagnosis_service.analyze_competitors_for_lead(
                session, tenant_id, lead
            )

        ev_res = await session.execute(
            select(RiEvidence).where(RiEvidence.tenant_id == tenant_id, RiEvidence.lead_id == lead.id).limit(25)
        )
        evidences = list(ev_res.scalars().all())

        # Determine next version number
        ver_res = await session.execute(
            select(RiGeneratedAsset.version)
            .where(
                RiGeneratedAsset.tenant_id == tenant_id,
                RiGeneratedAsset.lead_id == lead.id,
                RiGeneratedAsset.kind == "audit_pdf",
            )
            .order_by(desc(RiGeneratedAsset.version))
            .limit(1)
        )
        prev_ver = ver_res.scalar_one_or_none() or 0
        next_version = int(prev_ver) + 1

        pdf_bytes = self._render_18_section_audit_pdf(
            lead=lead,
            diagnosis=diagnosis,
            competitor_report=competitor_report,
            evidences=evidences,
            version=next_version,
        )

        sha = hashlib.sha256(pdf_bytes).hexdigest()
        asset_dir = get_tenant_asset_dir(tenant_id, lead.id)
        filename = f"talox_audit_v{next_version}_{lead.id.hex[:8]}.pdf"
        file_path = asset_dir / filename
        file_path.write_bytes(pdf_bytes)

        asset = RiGeneratedAsset(
            tenant_id=tenant_id,
            lead_id=lead.id,
            kind="audit_pdf",
            version=next_version,
            storage_backend="db_backed_tenant_vault",
            storage_path=str(file_path),
            content_type="application/pdf",
            size_bytes=len(pdf_bytes),
            sha256=sha,
            metadata_={
                "filename": filename,
                "business_name": lead.business_name,
                "score": diagnosis.score,
                "audit_label": diagnosis.audit_label,
                "sections_count": 18,
                "inline_b64": base64.b64encode(pdf_bytes).decode("ascii") if len(pdf_bytes) <= 800_000 else None,
            },
        )
        session.add(asset)
        await session.commit()
        await session.refresh(asset)
        return asset, pdf_bytes

    def _render_18_section_audit_pdf(
        self,
        lead: HunterLead,
        diagnosis: RiDiagnosis,
        competitor_report: Dict[str, Any],
        evidences: List[RiEvidence],
        version: int,
    ) -> bytes:
        buf = io.BytesIO()
        doc = SimpleDocTemplate(
            buf,
            pagesize=A4,
            leftMargin=16 * mm,
            rightMargin=16 * mm,
            topMargin=16 * mm,
            bottomMargin=16 * mm,
            title=f"Talox Revenue Intelligence Audit - {lead.business_name}",
            author="TaloxTech Autonomous Revenue Intelligence Network",
        )
        styles = getSampleStyleSheet()
        brand_h1 = ParagraphStyle(
            "TaloxBrandH1",
            parent=styles["Heading1"],
            fontSize=17,
            leading=21,
            textColor=colors.HexColor("#0f172a"),
            spaceAfter=3,
        )
        sub_banner = ParagraphStyle(
            "TaloxSubBanner",
            parent=styles["Normal"],
            fontSize=9.5,
            leading=13,
            textColor=colors.HexColor("#059669"),
            spaceAfter=6,
        )
        sec_h2 = ParagraphStyle(
            "TaloxSecH2",
            parent=styles["Heading2"],
            fontSize=11.5,
            leading=15,
            textColor=colors.HexColor("#1e3a8a"),
            spaceBefore=8,
            spaceAfter=4,
        )
        body = ParagraphStyle(
            "TaloxBody",
            parent=styles["Normal"],
            fontSize=9,
            leading=13,
            textColor=colors.HexColor("#1e293b"),
            spaceAfter=4,
        )
        small_muted = ParagraphStyle(
            "TaloxMuted",
            parent=styles["Normal"],
            fontSize=8,
            leading=11,
            textColor=colors.HexColor("#64748b"),
            spaceAfter=4,
        )

        diag_data = diagnosis.diagnosis or {}
        overview = diag_data.get("business_overview") or {}
        web_audit = diagnosis.website_audit or {}
        signals = diagnosis.missed_call_signals or []
        rev = diagnosis.revenue_scenarios or {}
        scenarios = (rev.get("scenarios") or {})
        matches = diagnosis.service_matches or []
        swot = competitor_report.get("swot_analysis") or {}
        comp_rows = competitor_report.get("comparison_table") or []

        story: List[Any] = []

        # 1. Business Name and Branding
        story.append(Paragraph("TALOXTECH REVENUE INTELLIGENCE &amp; PATIENT/CLIENT ACQUISITION AUDIT", sub_banner))
        story.append(Paragraph(escape(f"1. Customized Executive Audit for: {lead.business_name}"), brand_h1))
        story.append(
            Paragraph(
                escape(
                    f"Classification: {diagnosis.audit_label} | Version v{version} | "
                    f"Missed-Call Opportunity Score: {diagnosis.score}/100"
                ),
                small_muted,
            )
        )
        story.append(HRFlowable(width="100%", thickness=1, color=colors.HexColor("#cbd5e1"), spaceAfter=8))

        # 2. Business Overview
        story.append(Paragraph("2. Business Overview &amp; Public Identity", sec_h2))
        ov_rows = [
            ["Business Name", lead.business_name, "Category / Specialty", lead.category],
            ["City / Country", f"{lead.city}, {lead.country}", "Public Website", lead.website or "Not observed"],
            ["Public Phone (E.164)", overview.get("public_phone_e164") or lead.phone or "Not listed", "Phone Line Verified?", "No (E.164 formatted only)"],
            ["Public Email", lead.email or "Not listed on crawled pages", "Operating Hours", overview.get("operating_hours_observed") or "Not listed"],
        ]
        ov_tbl = Table(
            [[Paragraph(f"<b>{escape(str(c))}</b>" if i % 2 == 0 else escape(str(c)), body) for i, c in enumerate(r)] for r in ov_rows],
            colWidths=[38 * mm, 50 * mm, 38 * mm, 50 * mm],
        )
        ov_tbl.setStyle(
            TableStyle([
                ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#f8fafc")),
                ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
                ("INNERGRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#e2e8f0")),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ])
        )
        story.append(ov_tbl)

        # 3. Public Website Audit
        story.append(Paragraph("3. Public Website Audit", sec_h2))
        story.append(
            Paragraph(
                escape(
                    f"Pages Crawled: {web_audit.get('pages_crawled_count', 0)} | "
                    f"Online Self-Booking Detected: {'Yes' if web_audit.get('has_online_booking') else 'No'} | "
                    f"Contact Form: {'Yes' if web_audit.get('has_contact_form') else 'No'} | "
                    f"WhatsApp Link: {'Yes' if web_audit.get('has_whatsapp_link') else 'No'} | "
                    f"Broken Links: {web_audit.get('broken_links_count', 0)} | "
                    f"Robots Policy: {web_audit.get('robots_status', 'checked')}"
                ),
                body,
            )
        )

        # 4. Business Contact and Booking Journey
        story.append(Paragraph("4. Business Contact &amp; Booking Journey", sec_h2))
        bk_list = ", ".join(overview.get("booking_systems_observed") or []) or "None detected (Phone / Manual Inquiry First)"
        ch_list = ", ".join(overview.get("support_channels_observed") or []) or "Telephone / Static Contact Info"
        story.append(Paragraph(escape(f"Observed Booking Mechanism: {bk_list}. Customer Support Channels: {ch_list}."), body))

        # 5. Identified Operational Weaknesses
        story.append(Paragraph("5. Identified Customer Journey &amp; Operational Weaknesses", sec_h2))
        problems = diag_data.get("observed_problems") or []
        if problems:
            for p in problems:
                story.append(
                    Paragraph(
                        f"&bull; <b>{escape(p.get('area', 'Area'))}:</b> {escape(p.get('observation', ''))} "
                        f"<i>(Analytical implication: {escape(p.get('impact_inference', ''))})</i>",
                        body,
                    )
                )
        else:
            story.append(Paragraph("No acute structural barriers detected on crawled public pages.", body))

        # 6. Missed-Call Vulnerability Evidence
        story.append(Paragraph("6. Missed-Call Vulnerability Evidence &amp; 0-100 Score Breakdown", sec_h2))
        for sig in signals:
            story.append(
                Paragraph(
                    f"&bull; <b>[{escape(sig.get('severity', 'info').upper())} - {escape(sig.get('kind', 'observation'))}] "
                    f"{escape(sig.get('title', ''))}:</b> {escape(sig.get('detail', ''))}",
                    body,
                )
            )
        comps = (diagnosis.score_breakdown or {}).get("components") or {}
        if comps:
            sc_rows = [["Scoring Dimension", "Weight", "Sub-Score", "Weighted Pts", "Evidence Explanation"]]
            for k, v in comps.items():
                sc_rows.append([
                    k.replace("_", " ").title(),
                    f"{int(float(v.get('weight', 0)) * 100)}%",
                    str(v.get("subscore", 0)),
                    str(v.get("weighted_points", 0)),
                    str(v.get("explanation", ""))[:110],
                ])
            sc_tbl = Table(
                [[Paragraph(f"<b>{escape(c)}</b>" if r_i == 0 else escape(c), small_muted) for c in row] for r_i, row in enumerate(sc_rows)],
                colWidths=[36 * mm, 16 * mm, 18 * mm, 20 * mm, 86 * mm],
            )
            sc_tbl.setStyle(
                TableStyle([
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#eff6ff")),
                    ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#bfdbfe")),
                    ("INNERGRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#dbeafe")),
                    ("TOPPADDING", (0, 0), (-1, -1), 3),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
                ])
            )
            story.append(sc_tbl)

        # 7. Public Review Observations Where Permitted
        story.append(Paragraph("7. Public Review Observations (Permitted Sources Only)", sec_h2))
        rev_snips = (lead.metadata_ or {}).get("permitted_review_snippets") or []
        if rev_snips:
            for rs in rev_snips[:3]:
                story.append(Paragraph(f"&bull; {escape(str(rs))}", body))
        else:
            story.append(
                Paragraph(
                    "No third-party review text was scraped from restricted directories. "
                    "Only permitted first-party or authorized public review observations are included.",
                    body,
                )
            )

        # 8. Competitor Comparison
        story.append(Paragraph(escape(f"8. Local Competitor Comparison ({lead.city} - {lead.category})"), sec_h2))
        if comp_rows:
            ct_data = [["Competitor Name", "Website", "Booking Experience", "Support Channels", "Public Pricing"]]
            for cr in comp_rows[:5]:
                ct_data.append([
                    str(cr.get("business_name", ""))[:35],
                    str(cr.get("website", ""))[:38],
                    str(cr.get("online_booking", ""))[:32],
                    str(cr.get("support_channels", ""))[:28],
                    str(cr.get("public_pricing", "Not publicly published"))[:28],
                ])
            ct_tbl = Table(
                [[Paragraph(f"<b>{escape(c)}</b>" if idx == 0 else escape(c), small_muted) for c in row] for idx, row in enumerate(ct_data)],
                colWidths=[38 * mm, 42 * mm, 36 * mm, 30 * mm, 30 * mm],
            )
            ct_tbl.setStyle(
                TableStyle([
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#ecfdf5")),
                    ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#a7f3d0")),
                    ("INNERGRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#d1fae5")),
                    ("TOPPADDING", (0, 0), (-1, -1), 3),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
                ])
            )
            story.append(ct_tbl)
        else:
            story.append(Paragraph("No direct local peer competitors stored for this city/specialty yet.", body))

        # 9. Potential Missed Opportunity Analysis
        story.append(Paragraph("9. Potential Missed Opportunity &amp; SWOT Analysis", sec_h2))
        for gap in (competitor_report.get("market_gaps") or [])[:3]:
            story.append(Paragraph(f"&bull; {escape(gap)}", body))
        if swot.get("opportunities_inferred"):
            story.append(Paragraph(f"<b>Differentiation Opportunity:</b> {escape(swot['opportunities_inferred'][0])}", body))

        # 10. Estimated Revenue-Loss Scenarios + Visual Chart
        story.append(Paragraph("10. Estimated Revenue-Loss Scenario Calculator (Assumption-Based Model)", sec_h2))
        inputs = rev.get("inputs_and_assumptions") or {}
        story.append(
            Paragraph(
                escape(
                    f"Assumed Daily Calls: {inputs.get('estimated_inbound_calls_per_day', {}).get('value', 20)} | "
                    f"Working Days/Mo: {inputs.get('working_days_per_month', {}).get('value', 24)} | "
                    f"Assumed Avg Client Value: ${inputs.get('estimated_average_customer_value_usd', {}).get('value', 750)} USD "
                    "(All inputs are configurable industry assumptions — NOT claimed as actual lost revenue)."
                ),
                small_muted,
            )
        )
        sc_table_rows = [["Scenario Tier", "Assumed Unanswered %", "Assumed Conversion %", "Missed Calls/Mo", "Lost Clients/Mo", "Monthly Revenue Opportunity"]]
        chart_vals: List[float] = []
        for key in ("low_conservative", "medium_baseline", "high_peak_demand"):
            tier = scenarios.get(key) or {}
            m_usd = float(tier.get("potential_monthly_revenue_opportunity_usd", 0.0))
            chart_vals.append(m_usd)
            sc_table_rows.append([
                str(tier.get("scenario", key)),
                f"{tier.get('assumed_unanswered_pct', 0)}%",
                f"{tier.get('assumed_conversion_pct', 0)}%",
                str(tier.get("potential_missed_enquiries_per_month", 0)),
                str(tier.get("potential_lost_customers_per_month", 0)),
                f"${m_usd:,.2f} / mo",
            ])
        rev_tbl = Table(
            [[Paragraph(f"<b>{escape(c)}</b>" if i == 0 else escape(c), small_muted) for c in r] for i, r in enumerate(sc_table_rows)],
            colWidths=[38 * mm, 28 * mm, 28 * mm, 24 * mm, 24 * mm, 34 * mm],
        )
        rev_tbl.setStyle(
            TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#fef3c7")),
                ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#fcd34d")),
                ("INNERGRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#fde68a")),
                ("TOPPADDING", (0, 0), (-1, -1), 3),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
            ])
        )
        story.append(rev_tbl)
        story.append(Spacer(1, 4))

        # Native ReportLab Bar Chart comparing Low / Medium / High scenarios
        if any(v > 0 for v in chart_vals):
            drawing = Drawing(450, 95)
            bc = VerticalBarChart()
            bc.x = 45
            bc.y = 15
            bc.height = 70
            bc.width = 320
            bc.data = [chart_vals]
            bc.categoryAxis.categoryNames = ["Low Scenario", "Medium Scenario", "High Scenario"]
            bc.valueAxis.valueMin = 0
            bc.valueAxis.valueMax = max(chart_vals) * 1.25
            bc.bars[0].fillColor = colors.HexColor("#059669")
            drawing.add(bc)
            story.append(drawing)

        # 11. AI Receptionist Solution
        story.append(Paragraph("11. Talox 24/7 AI Receptionist Solution", sec_h2))
        story.append(
            Paragraph(
                escape(
                    f"Dedicated Telnyx TeXML voice number + Retell AI conversational voice agent trained on "
                    f"{lead.business_name}'s approved FAQs, operating hours, and specialty intake protocols. "
                    "Answers every call in under 1 second, handles overflow and after-hours calls, and transfers urgent cases to staff."
                ),
                body,
            )
        )

        # 12. AI Customer Support Recommendations
        story.append(Paragraph("12. AI Customer Support &amp; WhatsApp Concierge Recommendations", sec_h2))
        story.append(
            Paragraph(
                "Deploy Meta WhatsApp Cloud API concierge &amp; instant web triage to answer treatment/service questions, "
                "send directions, and capture patient/client details 24/7 with mandatory human escalation for sensitive queries.",
                body,
            )
        )

        # 13. Appointment Booking Automation
        story.append(Paragraph("13. Appointment Booking Automation", sec_h2))
        story.append(
            Paragraph(
                "Real-time Cal.com / Google Calendar availability lookup during live phone and WhatsApp conversations, "
                "automated confirmation messages, and pre-appointment reminders to reduce no-shows.",
                body,
            )
        )

        # 14. Customer Journey Improvement
        story.append(Paragraph("14. End-to-End Customer Journey Transformation", sec_h2))
        story.append(
            Paragraph(
                "Before: Caller dials after-hours -> voicemail or busy tone -> calls competitor. "
                "With Talox: Caller dials -> AI Receptionist answers immediately -> qualifies enquiry -> books slot -> notifies staff.",
                body,
            )
        )

        # 15. Recommended Implementation Plan
        story.append(Paragraph("15. Recommended Implementation Plan &amp; Matched Packages", sec_h2))
        for m in matches:
            pkg = m.get("suggested_package") or {}
            story.append(
                Paragraph(
                    f"&bull; <b>{escape(m.get('service_name', ''))}</b> "
                    f"({escape(str(pkg.get('plan_name', 'starter')).title())} Plan - ${pkg.get('monthly_price_usd', 149)}/mo): "
                    f"{escape(m.get('expected_workflow', ''))}",
                    body,
                )
            )

        # 16. Potential Business Benefits
        story.append(Paragraph("16. Potential Operational &amp; Patient/Client Experience Benefits", sec_h2))
        story.append(
            Paragraph(
                "&bull; 24/7 telephone and WhatsApp responsiveness without adding night-shift front-desk payroll.<br/>"
                "&bull; Structured CRM capture of every inbound caller, inquiry topic, and appointment request.<br/>"
                "&bull; Reduced front-desk interruption during peak clinical or consultation hours.",
                body,
            )
        )

        # 17. Limitations and Assumptions
        story.append(Paragraph("17. Audit Methodology, Limitations &amp; Explicit Assumptions", sec_h2))
        story.append(
            Paragraph(
                escape(
                    f"1) Audit Type: {diagnosis.audit_label} "
                    "2) All revenue calculator numbers are hypothetical mathematical scenarios using configurable industry benchmarks, "
                    "never claimed as actual lost revenue. "
                    "3) Phone numbers are E.164 formatted from public records and not claimed as carrier-verified unless tested on an authorized line. "
                    f"4) Evidence ledger records captured: {len(evidences)}."
                ),
                small_muted,
            )
        )

        # 18. Talox Contact Information and Next Steps
        story.append(Paragraph("18. TaloxTech Contact Information &amp; Next Steps", sec_h2))
        story.append(
            Paragraph(
                "<b>Web:</b> https://teloxtech.stream | <b>Book a Live Architecture Walkthrough:</b> "
                "https://cal.com/talha-azam-jhhqzd/30min | <b>Advisory Email:</b> advisory@teloxtech.stream",
                body,
            )
        )

        doc.build(story)
        return buf.getvalue()

    async def generate_proposal_for_lead(
        self,
        session: AsyncSession,
        tenant_id: uuid.UUID,
        lead: HunterLead,
        use_ai_router: bool = True,
    ) -> Tuple[RiProposal, RiGeneratedAsset]:
        """Generate a personalized Proposal Studio draft + Proposal PDF + compliant email/WhatsApp drafts (Section 13)."""
        diag_res = await session.execute(
            select(RiDiagnosis).where(RiDiagnosis.tenant_id == tenant_id, RiDiagnosis.lead_id == lead.id)
        )
        diagnosis = diag_res.scalar_one_or_none()
        if not diagnosis:
            diagnosis = await ri_competitor_and_diagnosis_service.diagnose_and_score_lead(session, tenant_id, lead)

        settings_row = await ri_competitor_and_diagnosis_service.get_or_create_tenant_settings(session, tenant_id)
        sender_id = settings_row.sender_identity or {}
        matches = diagnosis.service_matches or []
        primary_service = matches[0] if matches else {
            "service_slug": "office-receptionist",
            "service_name": "Office Receptionist (AI Voice Agent)",
            "suggested_package": {"plan_name": "starter", "monthly_price_usd": 149.0},
        }

        total_monthly = sum(float((m.get("suggested_package") or {}).get("monthly_price_usd", 149.0)) for m in matches[:2])
        med_scenario = ((diagnosis.revenue_scenarios or {}).get("scenarios") or {}).get("medium_baseline") or {}

        # Optional AI Router customization with deterministic fallback
        generated_by = "deterministic_template"
        custom_exec_summary = (
            f"Based on our public website and booking journey audit of {lead.business_name} in {lead.city}, "
            f"we identified high-impact opportunities to capture after-hours and overflow enquiries using "
            f"Talox's {primary_service.get('service_name')}."
        )
        if use_ai_router:
            try:
                ai_res = await route_and_execute_ai_task(
                    task_type="proposal_executive_summary",
                    prompt=(
                        f"Write a concise, factual 3-sentence executive value proposition for {lead.business_name}, "
                        f"a {lead.category} in {lead.city}, {lead.country}. "
                        f"Observed website findings: {', '.join(lead.pain_points or ['phone-first booking'])}. "
                        f"Recommended Talox service: {primary_service.get('service_name')}. "
                        "Do not fabricate revenue, customer counts, or guaranteed savings."
                    ),
                    tenant_id=str(tenant_id),
                    max_tokens=220,
                )
                if ai_res.success and ai_res.content and not ai_res.is_mock:
                    custom_exec_summary = ai_res.content.strip()
                    generated_by = f"ai_router:{ai_res.model}"
            except Exception:
                generated_by = "deterministic_template"

        proposal_content = {
            "prospect_name": lead.business_name,
            "category": lead.category,
            "city": lead.city,
            "country": lead.country,
            "audit_label": diagnosis.audit_label,
            "lead_score": diagnosis.score,
            "executive_value_proposition": custom_exec_summary,
            "business_diagnosis_summary": (diagnosis.diagnosis or {}).get("observed_problems", []),
            "recommended_solutions": matches,
            "scope_of_work": [
                "Phase 1 (Days 1-2): Configure dedicated Telnyx TeXML voice number & Retell AI receptionist knowledge base.",
                "Phase 2 (Days 3-4): Connect Cal.com / Google Calendar booking availability & WhatsApp Business opt-in templates.",
                "Phase 3 (Day 5): Run authorized sandbox call tests, staff handoff verification, and go-live approval.",
            ],
            "implementation_roadmap_days": 5,
            "pricing_summary": {
                "currency": "USD",
                "recommended_packages": [
                    {
                        "service_slug": m.get("service_slug"),
                        "service_name": m.get("service_name"),
                        "plan_name": (m.get("suggested_package") or {}).get("plan_name", "starter"),
                        "monthly_price_usd": (m.get("suggested_package") or {}).get("monthly_price_usd", 149.0),
                    }
                    for m in matches
                ],
                "combined_featured_monthly_usd": total_monthly,
                "pricing_basis": "Official Talox catalog package rates — zero hidden or fabricated fees.",
            },
            "roi_scenarios_with_assumptions": {
                "disclaimer": "Illustrative assumption-based scenario — not guaranteed savings or actual historical revenue.",
                "medium_baseline_scenario": med_scenario,
            },
        }

        sender_company = sender_id.get("company_name", "TaloxTech AI Automation")
        sender_addr = sender_id.get("mailing_address", "TaloxTech Stream, Office 402")
        opt_out = sender_id.get("opt_out_notice", "Reply STOP or Unsubscribe at any time to opt out.")

        email_subject = f"Public Booking & Reception Journey Audit for {lead.business_name} ({lead.city})"
        email_body = (
            f"Hello {lead.owner_name or lead.business_name + ' Team'},\n\n"
            f"We completed a public website and booking journey review for {lead.business_name} in {lead.city} "
            f"({diagnosis.audit_label}).\n\n"
            f"Key Observations:\n"
            + "\n".join(f"- {p}" for p in (lead.pain_points or ["Phone-first appointment intake observed"])[:3])
            + f"\n\nWe prepared a customized PDF audit and an interactive simulation showing how our "
            f"{primary_service.get('service_name')} (${(primary_service.get('suggested_package') or {}).get('monthly_price_usd', 149)}/mo) "
            f"can answer after-hours enquiries 24/7 and book appointments directly into your calendar.\n\n"
            f"Would you like us to share the personalized demo link, or you can book a 15-minute walkthrough here: "
            f"https://cal.com/talha-azam-jhhqzd/30min\n\n"
            f"Best regards,\n"
            f"{sender_id.get('sender_name', 'TaloxTech Client Advisory')}\n"
            f"{sender_company} | {sender_addr}\n"
            f"---\n"
            f"{opt_out}"
        )

        whatsapp_optin_draft = (
            f"Hi {lead.business_name} team — this is {sender_company}. We prepared a complimentary "
            f"24/7 AI Receptionist & booking audit for your {lead.city} practice. "
            f"Reply YES if you'd like us to send the PDF summary here, or reply STOP to opt out."
        )

        prop_row = RiProposal(
            tenant_id=tenant_id,
            lead_id=lead.id,
            status="draft",
            content=proposal_content,
            email_subject=email_subject,
            email_body=email_body,
            whatsapp_optin_draft=whatsapp_optin_draft,
            generated_by=generated_by,
        )
        session.add(prop_row)
        await session.flush()

        # Render Proposal PDF asset
        prop_pdf_bytes = self._render_proposal_pdf(lead, proposal_content)
        sha = hashlib.sha256(prop_pdf_bytes).hexdigest()
        asset_dir = get_tenant_asset_dir(tenant_id, lead.id)
        filename = f"talox_proposal_{prop_row.id.hex[:8]}.pdf"
        file_path = asset_dir / filename
        file_path.write_bytes(prop_pdf_bytes)

        asset = RiGeneratedAsset(
            tenant_id=tenant_id,
            lead_id=lead.id,
            kind="proposal_pdf",
            version=1,
            storage_backend="db_backed_tenant_vault",
            storage_path=str(file_path),
            content_type="application/pdf",
            size_bytes=len(prop_pdf_bytes),
            sha256=sha,
            metadata_={
                "filename": filename,
                "proposal_id": str(prop_row.id),
                "inline_b64": base64.b64encode(prop_pdf_bytes).decode("ascii") if len(prop_pdf_bytes) <= 800_000 else None,
            },
        )
        session.add(asset)
        await session.commit()
        await session.refresh(prop_row)
        await session.refresh(asset)
        return prop_row, asset

    def _render_proposal_pdf(self, lead: HunterLead, content: Dict[str, Any]) -> bytes:
        buf = io.BytesIO()
        doc = SimpleDocTemplate(
            buf,
            pagesize=A4,
            leftMargin=18 * mm,
            rightMargin=18 * mm,
            topMargin=18 * mm,
            bottomMargin=18 * mm,
            title=f"Talox Service Proposal - {lead.business_name}",
        )
        styles = getSampleStyleSheet()
        h1 = ParagraphStyle("PropH1", parent=styles["Heading1"], fontSize=16, textColor=colors.HexColor("#0f172a"))
        h2 = ParagraphStyle("PropH2", parent=styles["Heading2"], fontSize=12, textColor=colors.HexColor("#059669"), spaceBefore=8)
        body = ParagraphStyle("PropBody", parent=styles["Normal"], fontSize=9.5, leading=14)

        story: List[Any] = [
            Paragraph(escape(f"TaloxTech Personalized Automation Proposal: {lead.business_name}"), h1),
            Paragraph(escape(f"Location: {lead.city}, {lead.country} | Specialty: {lead.category} | Score: {content.get('lead_score')}/100"), body),
            Spacer(1, 6),
            Paragraph("Executive Value Proposition", h2),
            Paragraph(escape(str(content.get("executive_value_proposition", ""))), body),
            Paragraph("Recommended Talox Packages (Official Catalog Rates)", h2),
        ]
        for pkg in (content.get("pricing_summary") or {}).get("recommended_packages", []):
            story.append(
                Paragraph(
                    f"&bull; <b>{escape(str(pkg.get('service_name')))}</b> — "
                    f"{escape(str(pkg.get('plan_name')).title())} Plan: <b>${pkg.get('monthly_price_usd')}/month</b>",
                    body,
                )
            )
        story.append(Paragraph("5-Day Implementation Roadmap", h2))
        for step in content.get("scope_of_work") or []:
            story.append(Paragraph(f"&bull; {escape(step)}", body))
        story.append(Paragraph("Assumptions &amp; Compliance Notice", h2))
        story.append(
            Paragraph(
                escape(str((content.get("roi_scenarios_with_assumptions") or {}).get("disclaimer", ""))),
                body,
            )
        )
        doc.build(story)
        return buf.getvalue()

    async def get_asset_bytes(
        self,
        session: AsyncSession,
        tenant_id: uuid.UUID,
        asset_id: uuid.UUID,
    ) -> Tuple[RiGeneratedAsset, bytes]:
        """Tenant-isolated file retrieval with strict path confinement and ephemeral-disk DB fallback."""
        res = await session.execute(
            select(RiGeneratedAsset).where(RiGeneratedAsset.id == asset_id, RiGeneratedAsset.tenant_id == tenant_id)
        )
        asset = res.scalar_one_or_none()
        if not asset:
            raise ResourceNotFoundError("RiGeneratedAsset", str(asset_id))
        base = ASSET_STORAGE_ROOT.resolve()
        target = Path(asset.storage_path).resolve()
        if str(target).startswith(str(base)) and str(tenant_id) in str(target) and target.exists():
            return asset, target.read_bytes()

        # Ephemeral-disk resilience (Render restarts/deploys): restore from DB-backed base64 payload
        inline_b64 = (asset.metadata_ or {}).get("inline_b64")
        if inline_b64:
            raw = base64.b64decode(inline_b64)
            try:
                asset_dir = get_tenant_asset_dir(tenant_id, asset.lead_id)
                restored_path = asset_dir / Path(asset.storage_path).name
                restored_path.write_bytes(raw)
            except Exception:
                pass
            return asset, raw

        raise ResourceNotFoundError("AssetFile", asset.storage_path)


ri_pdf_and_proposal_service = RiPdfAndProposalService()
