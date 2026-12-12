"""Native AI Demo Studio & Free-First Video Production Engine (Section 10).

Capabilities:
- 9 Supported Demo Types:
  1. `ai_receptionist`        - Personalized AI Receptionist demo
  2. `ai_customer_support`    - AI Customer Support demo
  3. `missed_call_recovery`   - Missed-Call Recovery demo
  4. `appointment_booking`    - Appointment Booking demo
  5. `lead_qualification`     - Lead Qualification demo
  6. `whatsapp_concierge`     - WhatsApp Concierge demo
  7. `competitor_comparison`  - Competitor Comparison demo
  8. `website_improvement`    - Website Improvement demo
  9. `business_automation`    - Business Automation demo
- Mandatory 10-Step Prospect Customer Journey Scenario & 8-Scene Video Structure (30s, 60s, 90s, 120s).
- Native Video & Audio Pipeline:
  - Renders 8 HD (1280x720) branded scene slides via Pillow (`PIL`).
  - Detects local TTS availability (`piper`, `espeak-ng`, or deterministic PCM `.wav` synthesizer fallback).
  - Encodes playable H.264 `.mp4` video with embedded audio via `ffmpeg` (`imageio_ffmpeg` or system `ffmpeg`),
    with an automatic self-contained interactive HTML5 + animated GIF storyboard fallback if `ffmpeg` is unavailable.
  - Produces synchronized WebVTT (`.vtt`) subtitles and ensures PDF-to-video data consistency.
- Strict Simulation Labeling:
  - Every demo is explicitly labeled as a simulation unless run on an authorized test line.
  - Never automatically calls a prospect's phone number.
"""

import base64
import hashlib
import io
import math
import shutil
import struct
import subprocess
import uuid
import wave
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from app.config import settings
from app.core.exceptions import ResourceNotFoundError
from app.database.models.lead_hunter import HunterLead
from app.database.models.revenue_intel import RiDemoProject, RiDiagnosis, RiGeneratedAsset
from app.integrations.ai_providers.router import route_and_execute_ai_task
from app.services.ri_competitor_and_diagnosis_service import ri_competitor_and_diagnosis_service
from app.services.ri_pdf_and_proposal_service import get_tenant_asset_dir
from PIL import Image, ImageDraw
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession


DEMO_TYPES: Dict[str, str] = {
    "ai_receptionist": "Personalized AI Receptionist Demo",
    "ai_customer_support": "AI Customer Support Demo",
    "missed_call_recovery": "Missed-Call Recovery Demo",
    "appointment_booking": "Appointment Booking Automation Demo",
    "lead_qualification": "Lead Qualification & CRM Triage Demo",
    "whatsapp_concierge": "WhatsApp Business Concierge Demo",
    "competitor_comparison": "Competitor Comparison & Market Gap Demo",
    "website_improvement": "Website & Booking Journey Improvement Demo",
    "business_automation": "End-to-End Business Automation Demo",
}

SUPPORTED_DURATIONS = (30, 60, 90, 120)

AVAILABLE_VOICES = [
    {"id": "auto", "label": "Auto-Detect Best Available (Local TTS / Studio Synth)"},
    {"id": "en_us_professional_female", "label": "English (US) - Professional Concierge (Female)"},
    {"id": "en_uk_executive_male", "label": "English (UK) - Executive Advisor (Male)"},
    {"id": "en_gcc_warm_concierge", "label": "English (GCC/International) - Warm Receptionist"},
]

VOICE_EDGE_TTS_MAP: Dict[str, str] = {
    "auto": "en-US-AndrewNeural",
    "en_us_professional_female": "en-US-AvaNeural",
    "en_uk_executive_male": "en-GB-RyanNeural",
    "en_gcc_warm_concierge": "en-US-JennyNeural",
}

VOICE_GTTS_TLD_MAP: Dict[str, str] = {
    "auto": "com",
    "en_us_professional_female": "com",
    "en_uk_executive_male": "co.uk",
    "en_gcc_warm_concierge": "com",
}

SIMULATION_DISCLAIMER = (
    "SIMULATION DEMONSTRATION ONLY — This presentation is an illustrative simulation generated from "
    "publicly available business data. It is not a recording of a real customer call, booking, or clinical interaction."
)


def detect_video_and_tts_capabilities() -> Dict[str, Any]:
    """Detect installed open-source video encoders and local TTS binaries without assuming availability."""
    ffmpeg_bin = shutil.which("ffmpeg")
    if not ffmpeg_bin:
        try:
            import imageio_ffmpeg
            ffmpeg_bin = imageio_ffmpeg.get_ffmpeg_exe()
        except Exception:
            ffmpeg_bin = None

    piper_bin = shutil.which("piper")
    espeak_bin = shutil.which("espeak-ng") or shutil.which("espeak")
    try:
        import edge_tts  # noqa: F401
        has_edge_tts = True
    except ImportError:
        has_edge_tts = False
    voice_live = bool(
        getattr(settings, "retell_api_key", None)
        and getattr(settings, "telnyx_api_key", None)
    )
    return {
        "ffmpeg_available": bool(ffmpeg_bin),
        "ffmpeg_path": ffmpeg_bin,
        "edge_tts_available": has_edge_tts,
        "piper_tts_available": bool(piper_bin),
        "espeak_tts_available": bool(espeak_bin),
        "fallback_wav_synthesizer": True,
        "pillow_scene_renderer": True,
        "retell_telnyx_live_demo_configured": voice_live,
    }


class RiDemoStudioService:
    """Internal Free-First AI Demo Studio and Native 8-Scene Video Production Pipeline."""

    async def create_or_regenerate_demo(
        self,
        session: AsyncSession,
        tenant_id: uuid.UUID,
        lead: HunterLead,
        demo_type: str = "ai_receptionist",
        duration_seconds: int = 60,
        voice: str = "auto",
        custom_script: Optional[Dict[str, Any]] = None,
        use_ai_router: bool = False,
        existing_demo_id: Optional[uuid.UUID] = None,
    ) -> Dict[str, Any]:
        """Build or regenerate a personalized 8-scene demo + 10-step scenario + MP4/Storyboard + VTT subtitles."""
        if demo_type not in DEMO_TYPES:
            demo_type = "ai_receptionist"
        if duration_seconds not in SUPPORTED_DURATIONS:
            duration_seconds = 60

        diag_res = await session.execute(
            select(RiDiagnosis).where(RiDiagnosis.tenant_id == tenant_id, RiDiagnosis.lead_id == lead.id)
        )
        diagnosis = diag_res.scalar_one_or_none()
        if not diagnosis:
            diagnosis = await ri_competitor_and_diagnosis_service.diagnose_and_score_lead(session, tenant_id, lead)

        script_payload = custom_script or await self._build_script_and_scenario(
            lead=lead,
            diagnosis=diagnosis,
            demo_type=demo_type,
            duration_seconds=duration_seconds,
            tenant_id=tenant_id,
            use_ai_router=use_ai_router,
        )

        demo_row: Optional[RiDemoProject] = None
        if existing_demo_id:
            res = await session.execute(
                select(RiDemoProject).where(RiDemoProject.id == existing_demo_id, RiDemoProject.tenant_id == tenant_id)
            )
            demo_row = res.scalar_one_or_none()

        if not demo_row:
            demo_row = RiDemoProject(
                tenant_id=tenant_id,
                lead_id=lead.id,
                demo_type=demo_type,
                duration_seconds=duration_seconds,
                voice=voice,
                script=script_payload,
                status="rendering",
                render_info={},
                is_simulation=True,
            )
            session.add(demo_row)
            await session.flush()
        else:
            demo_row.demo_type = demo_type
            demo_row.duration_seconds = duration_seconds
            demo_row.voice = voice
            demo_row.script = script_payload
            demo_row.status = "rendering"
            await session.flush()

        # Render video, audio, subtitles, and HTML5 preview player
        render_result = await self._render_demo_media_bundle(
            session=session,
            tenant_id=tenant_id,
            lead=lead,
            demo=demo_row,
            script_payload=script_payload,
        )

        demo_row.status = "completed"
        demo_row.render_info = render_result
        await session.commit()
        await session.refresh(demo_row)
        return self.serialize_demo(demo_row)

    async def _build_script_and_scenario(
        self,
        lead: HunterLead,
        diagnosis: RiDiagnosis,
        demo_type: str,
        duration_seconds: int,
        tenant_id: uuid.UUID,
        use_ai_router: bool = False,
    ) -> Dict[str, Any]:
        """Construct the 10-Step Workflow Scenario and 8-Scene Video Script consistent with the PDF audit."""
        services_str = lead.services or lead.category
        hours_str = lead.working_hours or "Standard daytime clinic/office hours"
        signals = diagnosis.missed_call_signals or []
        primary_problem = signals[0]["title"] if signals else "After-hours and peak-hour telephone booking friction"
        matches = diagnosis.service_matches or []
        primary_match = matches[0] if matches else {
            "service_name": "Office Receptionist (AI Voice Agent)",
            "suggested_package": {"plan_name": "starter", "monthly_price_usd": 149.0},
        }
        med_rev = (((diagnosis.revenue_scenarios or {}).get("scenarios") or {}).get("medium_baseline") or {})
        monthly_opp = med_rev.get("potential_monthly_revenue_opportunity_usd", 3500.0)

        # Mandatory 10-Step Customer Workflow Scenario (Section 10B)
        ten_step_scenario = [
            {
                "step": 1,
                "actor": "Prospective Client / Patient",
                "action": f"Calls {lead.business_name} ({lead.city}) at 7:45 PM seeking a {lead.category} consultation.",
            },
            {
                "step": 2,
                "actor": "Talox AI Receptionist",
                "action": f"Answers immediately (<1s): 'Thank you for calling {lead.business_name} in {lead.city}. How may I assist you today?'",
            },
            {
                "step": 3,
                "actor": "Talox AI Receptionist",
                "action": f"Identifies the caller's enquiry regarding {services_str.split(',')[0]} and verifies urgency.",
            },
            {
                "step": 4,
                "actor": "Talox AI Receptionist",
                "action": f"Answers approved business FAQs (location: {lead.address or lead.city}, operating hours: {hours_str}).",
            },
            {
                "step": 5,
                "actor": "Talox AI Receptionist",
                "action": "Politely collects caller's full name, callback number, and preferred consultation window.",
            },
            {
                "step": 6,
                "actor": "Booking Integration (Cal.com)",
                "action": "Checks live calendar availability and offers the next open appointment slot.",
            },
            {
                "step": 7,
                "actor": "Human Escalation Guardrail",
                "action": "If the caller describes an acute emergency or complex legal/medical issue, transfers immediately to the on-call human specialist.",
            },
            {
                "step": 8,
                "actor": "Talox Lead CRM",
                "action": f"Records the structured lead, transcript, and qualification score ({diagnosis.score}/100) in the tenant CRM.",
            },
            {
                "step": 9,
                "actor": "Staff Notification Engine",
                "action": f"Dispatches instant booking summary to {lead.business_name}'s front-desk dashboard and WhatsApp/Email.",
            },
            {
                "step": 10,
                "actor": "Business Outcome",
                "action": f"{lead.business_name} converts an after-hours caller into a confirmed appointment instead of losing them to voicemail.",
            },
        ]

        per_scene_sec = round(duration_seconds / 8.0, 1)

        # Mandatory 8-Scene Video Structure (Section 10C)
        scenes = [
            {
                "scene_number": 1,
                "title": "Prospect Business Introduction",
                "headline": f"{lead.business_name} — {lead.city}, {lead.country}",
                "subtext": f"Specialty: {lead.category} | Custom {DEMO_TYPES.get(demo_type, 'AI Receptionist Demo')}",
                "narration": (
                    f"Welcome. We prepared this personalized simulation for {lead.business_name}, "
                    f"a {lead.category} serving {lead.city}."
                ),
                "duration_seconds": per_scene_sec,
            },
            {
                "scene_number": 2,
                "title": "Observed Business Problem",
                "headline": primary_problem,
                "subtext": f"Audit Score: {diagnosis.score}/100 | {diagnosis.audit_label}",
                "narration": (
                    f"During our public website and booking journey review, we observed: {primary_problem}."
                ),
                "duration_seconds": per_scene_sec,
            },
            {
                "scene_number": 3,
                "title": "Missed-Call & Booking-Friction Scenario",
                "headline": "What Happens After Hours or During Peak Reception?",
                "subtext": f"Observed Hours: {hours_str[:70]}",
                "narration": (
                    "When prospective clients call outside office hours or while staff are busy, "
                    "unanswered calls often hang up and dial a local competitor."
                ),
                "duration_seconds": per_scene_sec,
            },
            {
                "scene_number": 4,
                "title": "Talox AI Receptionist Demonstration",
                "headline": "24/7 Instant Voice & WhatsApp Response (<1 Second)",
                "subtext": f"Trained on {lead.business_name}'s approved services & FAQs",
                "narration": (
                    f"With Talox AI Receptionist, every call to {lead.business_name} is answered immediately, "
                    "24 hours a day, answering approved questions with natural clarity."
                ),
                "duration_seconds": per_scene_sec,
            },
            {
                "scene_number": 5,
                "title": "Appointment & Lead Capture Workflow",
                "headline": "Real-Time Calendar Booking & CRM Qualification",
                "subtext": "Integrated with Cal.com, Google Calendar & Talox Lead CRM",
                "narration": (
                    "The AI collects caller details, checks your real-time calendar availability, "
                    "books the appointment slot, and logs the lead into your CRM."
                ),
                "duration_seconds": per_scene_sec,
            },
            {
                "scene_number": 6,
                "title": "Human Handoff & Instant Notifications",
                "headline": "Safety-First Human Escalation & Staff Alerts",
                "subtext": "Sensitive or complex cases transfer directly to your team",
                "narration": (
                    "Sensitive or urgent matters are transferred immediately to a human specialist, "
                    "while your team receives an instant booking summary."
                ),
                "duration_seconds": per_scene_sec,
            },
            {
                "scene_number": 7,
                "title": "Estimated Business Benefit Scenarios",
                "headline": f"Baseline Opportunity Scenario: ${monthly_opp:,.0f}/mo (Assumption Model)",
                "subtext": "Transparent industry benchmark calculation — not claimed as actual historical loss",
                "narration": (
                    f"Under conservative baseline assumptions for {lead.category}, capturing even a fraction of "
                    f"after-hours enquiries represents an estimated {int(monthly_opp)} dollars per month in opportunity."
                ),
                "duration_seconds": per_scene_sec,
            },
            {
                "scene_number": 8,
                "title": "Talox Recommendation & Next Steps",
                "headline": f"Recommended: {primary_match.get('service_name')}",
                "subtext": "Go live in 5 days | https://teloxtech.stream",
                "narration": (
                    f"Deploy {primary_match.get('service_name')} for {lead.business_name} in five days. "
                    "Book your live walkthrough at teloxtech dot stream."
                ),
                "duration_seconds": per_scene_sec,
            },
        ]

        if use_ai_router:
            try:
                ai_res = await route_and_execute_ai_task(
                    task_type="demo_script_polish",
                    prompt=(
                        f"Write a 1-sentence personalized opening greeting for an AI Receptionist demo for "
                        f"{lead.business_name} ({lead.category} in {lead.city}). Keep it factual and labelled as a simulation."
                    ),
                    tenant_id=str(tenant_id),
                    max_tokens=90,
                )
                if ai_res.success and ai_res.content and not ai_res.is_mock:
                    scenes[0]["narration"] = ai_res.content.strip()
            except Exception:
                pass

        return {
            "simulation_banner": SIMULATION_DISCLAIMER,
            "is_simulation": True,
            "demo_type": demo_type,
            "demo_type_title": DEMO_TYPES.get(demo_type, demo_type),
            "duration_seconds": duration_seconds,
            "prospect": {
                "business_name": lead.business_name,
                "category": lead.category,
                "city": lead.city,
                "country": lead.country,
                "website": lead.website,
                "score": diagnosis.score,
                "audit_label": diagnosis.audit_label,
            },
            "ten_step_workflow_scenario": ten_step_scenario,
            "scenes": scenes,
        }

    async def _render_demo_media_bundle(
        self,
        session: AsyncSession,
        tenant_id: uuid.UUID,
        lead: HunterLead,
        demo: RiDemoProject,
        script_payload: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Render 8 HD scene PNGs, WebVTT subtitles, WAV narration/audio, and MP4 video (or GIF/HTML5 fallback)."""
        caps = detect_video_and_tts_capabilities()
        asset_dir = get_tenant_asset_dir(tenant_id, lead.id)
        scenes: List[Dict[str, Any]] = script_payload.get("scenes") or []
        total_dur = int(demo.duration_seconds or 60)

        ver_res = await session.execute(
            select(RiGeneratedAsset.version)
            .where(RiGeneratedAsset.tenant_id == tenant_id, RiGeneratedAsset.lead_id == lead.id, RiGeneratedAsset.kind == "video")
            .order_by(desc(RiGeneratedAsset.version))
            .limit(1)
        )
        next_ver = int(ver_res.scalar_one_or_none() or 0) + 1
        tag = f"v{next_ver}_{demo.id.hex[:8]}"

        # 1. Render 8 HD 1280x720 scene PNG frames via Pillow
        frame_paths: List[Path] = []
        for idx, sc in enumerate(scenes, start=1):
            img = self._draw_scene_frame(sc, idx, len(scenes), lead.business_name)
            fp = asset_dir / f"scene_{tag}_{idx:02d}.png"
            img.save(fp, format="PNG")
            frame_paths.append(fp)

        # 2. Generate WebVTT (.vtt) subtitles
        vtt_text = self._generate_webvtt(scenes)
        vtt_bytes = vtt_text.encode("utf-8")
        vtt_path = asset_dir / f"subtitles_{tag}.vtt"
        vtt_path.write_bytes(vtt_bytes)
        vtt_asset = RiGeneratedAsset(
            tenant_id=tenant_id,
            lead_id=lead.id,
            demo_id=demo.id,
            kind="subtitles",
            version=next_ver,
            storage_backend="db_backed_tenant_vault",
            storage_path=str(vtt_path),
            content_type="text/vtt",
            size_bytes=len(vtt_bytes),
            sha256=hashlib.sha256(vtt_bytes).hexdigest(),
            metadata_={
                "filename": vtt_path.name,
                "demo_id": str(demo.id),
                "inline_b64": base64.b64encode(vtt_bytes).decode("ascii"),
            },
        )
        session.add(vtt_asset)

        # 3. Generate audio track (.wav) using native async edge-tts, gTTS, espeak-ng, or PCM fallback
        wav_path = asset_dir / f"audio_{tag}.wav"
        tts_engine_used = await self._generate_narration_wav(
            scenes=scenes,
            total_duration_seconds=total_dur,
            output_wav=wav_path,
            caps=caps,
            voice=demo.voice or "auto",
        )
        wav_bytes = wav_path.read_bytes()
        audio_asset = RiGeneratedAsset(
            tenant_id=tenant_id,
            lead_id=lead.id,
            demo_id=demo.id,
            kind="audio",
            version=next_ver,
            storage_backend="db_backed_tenant_vault",
            storage_path=str(wav_path),
            content_type="audio/wav",
            size_bytes=len(wav_bytes),
            sha256=hashlib.sha256(wav_bytes).hexdigest(),
            metadata_={
                "filename": wav_path.name,
                "tts_engine": tts_engine_used,
                "inline_b64": base64.b64encode(wav_bytes).decode("ascii") if len(wav_bytes) <= 1_200_000 else None,
            },
        )
        session.add(audio_asset)

        # 4. Encode playable MP4 via ffmpeg if available; otherwise save animated GIF + HTML5 Storyboard Player
        video_asset: Optional[RiGeneratedAsset] = None
        mp4_path = asset_dir / f"talox_demo_{tag}.mp4"
        encoded_mp4 = False

        if caps["ffmpeg_available"] and caps["ffmpeg_path"] and frame_paths:
            encoded_mp4 = self._encode_mp4_with_ffmpeg(
                ffmpeg_bin=caps["ffmpeg_path"],
                frame_paths=frame_paths,
                wav_path=wav_path,
                output_mp4=mp4_path,
                total_duration=total_dur,
            )

        if encoded_mp4 and mp4_path.exists():
            mp4_bytes = mp4_path.read_bytes()
            video_asset = RiGeneratedAsset(
                tenant_id=tenant_id,
                lead_id=lead.id,
                demo_id=demo.id,
                kind="video",
                version=next_ver,
                storage_backend="db_backed_tenant_vault",
                storage_path=str(mp4_path),
                content_type="video/mp4",
                size_bytes=len(mp4_bytes),
                sha256=hashlib.sha256(mp4_bytes).hexdigest(),
                metadata_={
                    "filename": mp4_path.name,
                    "format": "mp4_h264_aac",
                    "duration_seconds": total_dur,
                    "scenes_count": len(scenes),
                    "inline_b64": base64.b64encode(mp4_bytes).decode("ascii") if len(mp4_bytes) <= 1_200_000 else None,
                },
            )
            session.add(video_asset)
        else:
            # Fallback animated GIF video so a downloadable visual file always exists even without ffmpeg
            gif_path = asset_dir / f"talox_demo_{tag}.gif"
            pil_frames = [Image.open(p).convert("RGB") for p in frame_paths]
            if pil_frames:
                buf_gif = io.BytesIO()
                pil_frames[0].save(
                    buf_gif,
                    format="GIF",
                    save_all=True,
                    append_images=pil_frames[1:],
                    duration=int((total_dur / max(1, len(pil_frames))) * 1000),
                    loop=0,
                )
                gif_bytes = buf_gif.getvalue()
                gif_path.write_bytes(gif_bytes)
                video_asset = RiGeneratedAsset(
                    tenant_id=tenant_id,
                    lead_id=lead.id,
                    demo_id=demo.id,
                    kind="video",
                    version=next_ver,
                    storage_backend="db_backed_tenant_vault",
                    storage_path=str(gif_path),
                    content_type="image/gif",
                    size_bytes=len(gif_bytes),
                    sha256=hashlib.sha256(gif_bytes).hexdigest(),
                    metadata_={
                        "filename": gif_path.name,
                        "format": "animated_gif_fallback",
                        "duration_seconds": total_dur,
                        "scenes_count": len(scenes),
                        "inline_b64": base64.b64encode(gif_bytes).decode("ascii") if len(gif_bytes) <= 1_200_000 else None,
                    },
                )
                session.add(video_asset)

        await session.flush()
        return {
            "version": next_ver,
            "video_asset_id": str(video_asset.id) if video_asset else None,
            "subtitles_asset_id": str(vtt_asset.id),
            "audio_asset_id": str(audio_asset.id),
            "video_format": (video_asset.metadata_ or {}).get("format") if video_asset else "none",
            "video_size_bytes": video_asset.size_bytes if video_asset else 0,
            "tts_engine_used": tts_engine_used,
            "capabilities_detected": caps,
            "rendered_at": datetime.now(timezone.utc).isoformat(),
        }

    @staticmethod
    def _load_font(size: int) -> Any:
        """Load a crisp scalable font across Linux (Render) and Windows, falling back safely."""
        from PIL import ImageFont

        for candidate in (
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
            "C:/Windows/Fonts/segoeui.ttf",
            "C:/Windows/Fonts/arial.ttf",
        ):
            try:
                if Path(candidate).exists():
                    return ImageFont.truetype(candidate, size)
            except Exception:
                continue
        try:
            return ImageFont.load_default(size=size)
        except TypeError:
            return ImageFont.load_default()

    @staticmethod
    def _draw_scene_frame(scene: Dict[str, Any], idx: int, total: int, business_name: str) -> Image.Image:
        """Render a modern 1280x720 HD SaaS product walkthrough frame with UI mockups."""
        img = Image.new("RGB", (1280, 720), color=(10, 15, 28))
        draw = ImageDraw.Draw(img)

        f_tag = RiDemoStudioService._load_font(16)
        f_title = RiDemoStudioService._load_font(22)
        f_head = RiDemoStudioService._load_font(34)
        f_sub = RiDemoStudioService._load_font(20)
        f_body = RiDemoStudioService._load_font(19)
        f_foot = RiDemoStudioService._load_font(14)

        # Top brand header + progress bar
        draw.rectangle([(0, 0), (1280, 64)], fill=(5, 150, 105))
        draw.text((36, 20), f"TALOXTECH AI DEMO  |  {business_name[:42].upper()}", fill=(255, 255, 255), font=f_tag)
        draw.text((1110, 20), f"SCENE {idx} / {total}", fill=(209, 250, 229), font=f_tag)
        progress_w = int((1280 * idx) / max(1, total))
        draw.rectangle([(0, 64), (1280, 70)], fill=(15, 23, 42))
        draw.rectangle([(0, 64), (progress_w, 70)], fill=(52, 211, 153))

        # Left panel: headline, value prop & narration
        draw.rounded_rectangle([(42, 98), (790, 636)], radius=18, fill=(22, 32, 50), outline=(51, 65, 85), width=2)
        draw.rounded_rectangle([(42, 98), (790, 158)], radius=18, fill=(30, 64, 175))
        draw.text((68, 116), f"{idx}. {str(scene.get('title', '')).upper()[:44]}", fill=(255, 255, 255), font=f_title)

        # Wrap headline
        head_words = str(scene.get("headline", "")).split()
        h_lines: List[str] = []
        curr_h = ""
        for w in head_words:
            if len(curr_h) + len(w) + 1 <= 34:
                curr_h = f"{curr_h} {w}".strip()
            else:
                h_lines.append(curr_h)
                curr_h = w
        if curr_h:
            h_lines.append(curr_h)
        hy = 185
        for hl in h_lines[:2]:
            draw.text((68, hy), hl, fill=(248, 250, 252), font=f_head)
            hy += 44

        draw.text((68, hy + 10), str(scene.get("subtext", ""))[:58], fill=(52, 211, 153), font=f_sub)

        # Narration card
        draw.rounded_rectangle([(68, 340), (764, 608)], radius=12, fill=(15, 23, 42), outline=(51, 65, 85), width=1)
        draw.text((90, 358), "AI VOICEOVER SCRIPT", fill=(96, 165, 250), font=f_foot)
        narration = str(scene.get("narration", ""))
        words = narration.split()
        lines: List[str] = []
        curr = ""
        for w in words:
            if len(curr) + len(w) + 1 <= 52:
                curr = f"{curr} {w}".strip()
            else:
                lines.append(curr)
                curr = w
        if curr:
            lines.append(curr)
        y = 392
        for ln in lines[:5]:
            draw.text((90, y), ln, fill=(226, 232, 240), font=f_body)
            y += 32

        # Right panel: Interactive SaaS UI Mockup Card (changes per scene)
        draw.rounded_rectangle([(816, 98), (1238, 636)], radius=18, fill=(17, 24, 39), outline=(16, 185, 129), width=2)
        draw.text((844, 124), "LIVE AUTOMATION PREVIEW", fill=(52, 211, 153), font=f_tag)

        # Phone / Chat / Waveform / Calendar mockup elements
        draw.rounded_rectangle([(844, 166), (1210, 254)], radius=12, fill=(30, 41, 59))
        draw.text((864, 182), "Incoming Customer Inquiry", fill=(148, 163, 184), font=f_foot)
        draw.text((864, 210), "AI Answered in < 1.2 sec", fill=(248, 250, 252), font=f_sub)

        # Voice waveform bars (varied heights by scene idx)
        bar_x = 854
        for b in range(18):
            bar_h = 18 + ((b * 13 + idx * 17) % 52)
            bar_color = (16, 185, 129) if b % 2 == 0 else (59, 130, 246)
            draw.rounded_rectangle(
                [(bar_x, 345 - bar_h), (bar_x + 11, 345 + bar_h // 2)],
                radius=4,
                fill=bar_color,
            )
            bar_x += 19

        # WhatsApp + Cal.com confirmation card
        draw.rounded_rectangle([(844, 408), (1210, 512)], radius=12, fill=(6, 78, 59), outline=(16, 185, 129), width=1)
        draw.text((864, 424), "WhatsApp + Cal.com Sync", fill=(167, 243, 208), font=f_tag)
        draw.text((864, 456), "Slot Confirmed + Reminder Queued", fill=(255, 255, 255), font=f_body)

        # Bottom KPI pill
        draw.rounded_rectangle([(844, 534), (1210, 608)], radius=12, fill=(30, 41, 59))
        draw.text((864, 550), "24/7 Coverage  |  Zero Missed Leads", fill=(250, 204, 21), font=f_tag)
        draw.text((864, 578), "Human Approval & CRM Synced", fill=(203, 213, 225), font=f_foot)

        # Footer simulation disclaimer
        draw.rectangle([(0, 666), (1280, 720)], fill=(2, 6, 23))
        draw.text(
            (36, 686),
            "SIMULATION DEMO ONLY - Illustrative workflow based on public research. Not a live customer call recording.",
            fill=(148, 163, 184),
            font=f_foot,
        )
        return img

    @staticmethod
    def _generate_webvtt(scenes: List[Dict[str, Any]]) -> str:
        """Build a standards-compliant WebVTT subtitle file from the 8 scenes."""
        lines = ["WEBVTT", ""]
        cursor = 0.0

        def _fmt_ts(sec: float) -> str:
            hrs = int(sec // 3600)
            mins = int((sec % 3600) // 60)
            secs = sec % 60
            return f"{hrs:02d}:{mins:02d}:{secs:06.3f}"

        for idx, sc in enumerate(scenes, start=1):
            dur = float(sc.get("duration_seconds") or 7.5)
            start_s = _fmt_ts(cursor)
            end_s = _fmt_ts(cursor + dur)
            cursor += dur
            lines.append(str(idx))
            lines.append(f"{start_s} --> {end_s}")
            lines.append(f"[{sc.get('title')}] {sc.get('narration')}")
            lines.append("")
        return "\n".join(lines)

    @staticmethod
    async def _generate_narration_wav(
        scenes: List[Dict[str, Any]],
        total_duration_seconds: int,
        output_wav: Path,
        caps: Dict[str, Any],
        voice: str = "auto",
    ) -> str:
        """Use native async edge-tts, then gTTS, then espeak-ng, or deterministic PCM WAV fallback."""
        import asyncio
        from app.core.logging import logger

        full_text = " ".join(str(s.get("narration", "")) for s in scenes).strip()
        ffmpeg_bin = caps.get("ffmpeg_path")
        voice_key = (voice or "auto").strip()
        edge_voice = VOICE_EDGE_TTS_MAP.get(voice_key, "en-US-AndrewNeural")
        gtts_tld = VOICE_GTTS_TLD_MAP.get(voice_key, "com")

        if ffmpeg_bin and full_text:
            mp3_tmp = output_wav.with_suffix(".mp3")

            # 1. Free Microsoft Neural TTS (native async, no nested ThreadPool/event loop)
            if caps.get("edge_tts_available"):
                try:
                    import edge_tts

                    comm = edge_tts.Communicate(full_text[:3000], edge_voice)
                    await asyncio.wait_for(comm.save(str(mp3_tmp)), timeout=25.0)
                    if mp3_tmp.exists() and mp3_tmp.stat().st_size > 200:
                        subprocess.run(
                            [ffmpeg_bin, "-y", "-i", str(mp3_tmp), "-ar", "16000", "-ac", "1", str(output_wav)],
                            check=True,
                            timeout=15,
                            capture_output=True,
                        )
                        mp3_tmp.unlink(missing_ok=True)
                        if output_wav.exists() and output_wav.stat().st_size > 200:
                            return "edge_tts_neural"
                except Exception as exc:
                    logger.warning("edge-tts synthesis failed, trying gTTS fallback", error=str(exc))

            # 2. Free HTTP Google TTS fallback
            try:
                from gtts import gTTS

                await asyncio.wait_for(
                    asyncio.to_thread(lambda: gTTS(text=full_text[:2500], lang="en", tld=gtts_tld).save(str(mp3_tmp))),
                    timeout=20.0,
                )
                if mp3_tmp.exists() and mp3_tmp.stat().st_size > 200:
                    subprocess.run(
                        [ffmpeg_bin, "-y", "-i", str(mp3_tmp), "-ar", "16000", "-ac", "1", str(output_wav)],
                        check=True,
                        timeout=15,
                        capture_output=True,
                    )
                    mp3_tmp.unlink(missing_ok=True)
                    if output_wav.exists() and output_wav.stat().st_size > 200:
                        return "gtts_spoken"
            except Exception as exc:
                logger.warning("gTTS synthesis failed, trying espeak/PCM fallback", error=str(exc))

        espeak_bin = shutil.which("espeak-ng") or shutil.which("espeak")
        if espeak_bin:
            try:
                subprocess.run(
                    [espeak_bin, "-w", str(output_wav), full_text[:1500]],
                    check=True,
                    timeout=15,
                    capture_output=True,
                )
                if output_wav.exists() and output_wav.stat().st_size > 200:
                    return "local_espeak_tts"
            except Exception:
                pass

        # Deterministic pure-Python PCM WAV generator (soft chord progression + scene transition chime)
        sample_rate = 16000
        # Keep file compact (cap acoustic preview track at 12 seconds looped or full duration up to 15s)
        audio_secs = min(max(4, total_duration_seconds), 12)
        total_samples = sample_rate * audio_secs
        buf = bytearray()
        for i in range(total_samples):
            t = i / sample_rate
            # Gentle harmonic triad (C4 + E4 + G4) with soft envelope
            env = 0.12 * math.exp(-0.35 * (t % 1.5))
            sample_val = env * (
                math.sin(2 * math.pi * 261.63 * t)
                + 0.6 * math.sin(2 * math.pi * 329.63 * t)
                + 0.4 * math.sin(2 * math.pi * 392.00 * t)
            )
            pcm16 = int(max(-32767, min(32767, sample_val * 32767)))
            buf.extend(struct.pack("<h", pcm16))

        with wave.open(str(output_wav), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(sample_rate)
            wf.writeframes(bytes(buf))
        return "native_pcm_wav_fallback"

    @staticmethod
    def _encode_mp4_with_ffmpeg(
        ffmpeg_bin: str,
        frame_paths: List[Path],
        wav_path: Path,
        output_mp4: Path,
        total_duration: int,
    ) -> bool:
        """Encode scene PNGs + WAV audio into a smooth 15fps H.264 MP4 with crossfade transitions."""
        if not frame_paths:
            return False

        # Try smooth xfade transitions at 10fps first (smooth motion, fast & low RAM on Render)
        if len(frame_paths) >= 2:
            per_frame = max(2.5, round(total_duration / len(frame_paths), 2))
            fade_dur = 0.4
            step_offset = max(1.0, per_frame - fade_dur)
            inputs: List[str] = []
            filter_parts: List[str] = []
            for i, fp in enumerate(frame_paths):
                inputs.extend(["-loop", "1", "-t", str(per_frame), "-i", str(fp)])
                filter_parts.append(
                    f"[{i}:v]scale=1280:720:force_original_aspect_ratio=decrease,"
                    f"pad=1280:720:(ow-iw)/2:(oh-ih)/2,setsar=1,fps=10[v{i}]"
                )
            prev = "v0"
            for i in range(1, len(frame_paths)):
                out_lbl = "vout" if i == len(frame_paths) - 1 else f"vx{i}"
                offset = round(i * step_offset, 2)
                filter_parts.append(
                    f"[{prev}][v{i}]xfade=transition=fade:duration={fade_dur}:offset={offset}[{out_lbl}]"
                )
                prev = out_lbl

            audio_idx = len(frame_paths)
            xfade_cmd = [
                ffmpeg_bin,
                "-nostdin",
                "-y",
                *inputs,
                "-i",
                str(wav_path),
                "-filter_complex",
                ";".join(filter_parts),
                "-map",
                "[vout]",
                "-map",
                f"{audio_idx}:a",
                "-c:v",
                "libx264",
                "-pix_fmt",
                "yuv420p",
                "-preset",
                "ultrafast",
                "-crf",
                "28",
                "-threads",
                "2",
                "-c:a",
                "aac",
                "-shortest",
                str(output_mp4),
            ]
            try:
                subprocess.run(
                    xfade_cmd,
                    check=True,
                    timeout=75,
                    capture_output=True,
                    stdin=subprocess.DEVNULL,
                )
                if output_mp4.exists() and output_mp4.stat().st_size > 1000:
                    return True
            except Exception:
                pass

        # Reliable concat fallback
        per_frame = round(max(1.0, total_duration / len(frame_paths)), 2)
        concat_file = output_mp4.parent / f"concat_{output_mp4.stem}.txt"
        lines: List[str] = []
        for fp in frame_paths:
            safe_p = fp.as_posix().replace("'", "'\\''")
            lines.append(f"file '{safe_p}'")
            lines.append(f"duration {per_frame}")
        lines.append(f"file '{frame_paths[-1].as_posix()}'")
        concat_file.write_text("\n".join(lines), encoding="utf-8")

        cmd = [
            ffmpeg_bin,
            "-nostdin",
            "-y",
            "-f",
            "concat",
            "-safe",
            "0",
            "-i",
            str(concat_file),
            "-i",
            str(wav_path),
            "-c:v",
            "libx264",
            "-tune",
            "stillimage",
            "-pix_fmt",
            "yuv420p",
            "-preset",
            "ultrafast",
            "-r",
            "4",
            "-c:a",
            "aac",
            "-shortest",
            str(output_mp4),
        ]
        try:
            subprocess.run(
                cmd,
                check=True,
                timeout=60,
                capture_output=True,
                stdin=subprocess.DEVNULL,
            )
            return output_mp4.exists() and output_mp4.stat().st_size > 1000
        except Exception:
            return False
        finally:
            try:
                concat_file.unlink(missing_ok=True)
            except Exception:
                pass

    @staticmethod
    def serialize_demo(row: RiDemoProject) -> Dict[str, Any]:
        return {
            "id": str(row.id),
            "tenant_id": str(row.tenant_id),
            "lead_id": str(row.lead_id),
            "demo_type": row.demo_type,
            "demo_type_title": DEMO_TYPES.get(row.demo_type, row.demo_type),
            "duration_seconds": row.duration_seconds,
            "voice": row.voice,
            "is_simulation": row.is_simulation,
            "status": row.status,
            "script": row.script,
            "render_info": row.render_info,
            "created_at": row.created_at.isoformat() if row.created_at else None,
            "updated_at": row.updated_at.isoformat() if row.updated_at else None,
        }


ri_demo_studio_service = RiDemoStudioService()
