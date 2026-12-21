"""3-Layer Outbound Memory Manager (Live State JSON + Cross-Call Snapshot + Sliding Window)."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

import httpx


@dataclass
class LiveStateScratchpad:
    prospect_name: str = ""
    business_type: str = ""
    pain_point: str = ""
    objections_raised: List[str] = field(default_factory=list)
    budget_signal: str = ""
    stage: str = "OPENER"
    preferred_slot: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "prospect_name": self.prospect_name,
            "business_type": self.business_type,
            "pain_point": self.pain_point,
            "objections_raised": list(self.objections_raised),
            "budget_signal": self.budget_signal,
            "stage": self.stage,
            "preferred_slot": self.preferred_slot,
        }


class ThreeLayerMemoryManager:
    """Maintains static prompt prefix first (for prompt caching), rolling summary, and 6-10 turn window."""

    def __init__(self, *, tenant_id: str, phone: str, lead_id: str = "", window_turns: int = 8) -> None:
        self.tenant_id = tenant_id
        self.phone = phone
        self.lead_id = lead_id
        self.window_turns = max(6, min(10, int(window_turns)))
        self.live_state = LiveStateScratchpad()
        self.cross_call_summary_3lines: str = ""
        self.rolling_summary: str = ""
        self.turns: List[Dict[str, str]] = []

    def add_turn(self, role: str, content: str) -> None:
        cleaned = (content or "").strip()
        if not cleaned:
            return
        self.turns.append({"role": role, "content": cleaned})
        if len(self.turns) > self.window_turns * 2:
            overflow = self.turns[: len(self.turns) - self.window_turns]
            self.turns = self.turns[-self.window_turns :]
            snippets = [f"{t['role']}: {t['content'][:80]}" for t in overflow[-4:]]
            self.rolling_summary = " | ".join(snippets)

    def build_cached_messages(self, static_system_prompt: str) -> List[Dict[str, str]]:
        """Keep static rules strictly first for prompt caching, followed by dynamic state & window."""
        messages: List[Dict[str, str]] = [{"role": "system", "content": static_system_prompt}]
        dynamic_parts: List[str] = []
        if self.cross_call_summary_3lines:
            dynamic_parts.append(f"PRIOR CALL MEMORY:\n{self.cross_call_summary_3lines}")
        if self.rolling_summary:
            dynamic_parts.append(f"EARLIER IN THIS CALL:\n{self.rolling_summary}")
        dynamic_parts.append(f"LIVE SCRATCHPAD: {self.live_state.to_dict()}")
        messages.append({"role": "system", "content": "\n\n".join(dynamic_parts)})
        messages.extend(self.turns[-self.window_turns :])
        return messages

    async def load_snapshot(self, *, supabase_url: Optional[str] = None, service_role_key: Optional[str] = None) -> None:
        sb_url = (supabase_url or os.getenv("SUPABASE_URL") or "").rstrip("/")
        sb_key = service_role_key or os.getenv("SUPABASE_SERVICE_ROLE_KEY") or ""
        if not sb_url or not sb_key or not self.phone:
            return
        async with httpx.AsyncClient(timeout=8.0) as client:
            resp = await client.get(
                f"{sb_url}/rest/v1/lead_memory_snapshots",
                params={"tenant_id": f"eq.{self.tenant_id}", "phone": f"eq.{self.phone}", "limit": "1"},
                headers={"Authorization": f"Bearer {sb_key}", "apikey": sb_key},
            )
            if resp.status_code == 200 and resp.json():
                row = resp.json()[0]
                self.cross_call_summary_3lines = str(row.get("summary_3lines") or "")
                state = row.get("live_state_json") or {}
                if isinstance(state, dict):
                    self.live_state.prospect_name = str(state.get("prospect_name") or "")
                    self.live_state.business_type = str(state.get("business_type") or "")
                    self.live_state.pain_point = str(state.get("pain_point") or "")
                    self.live_state.preferred_slot = str(state.get("preferred_slot") or row.get("preferred_slot") or "")
                objs = row.get("objections_raised") or []
                if isinstance(objs, list):
                    self.live_state.objections_raised = [str(o) for o in objs]

    async def save_snapshot(
        self,
        *,
        call_id: str,
        last_outcome: str,
        summary_3lines: str,
        supabase_url: Optional[str] = None,
        service_role_key: Optional[str] = None,
    ) -> bool:
        sb_url = (supabase_url or os.getenv("SUPABASE_URL") or "").rstrip("/")
        sb_key = service_role_key or os.getenv("SUPABASE_SERVICE_ROLE_KEY") or ""
        if not sb_url or not sb_key or not self.phone:
            return False
        payload = {
            "tenant_id": self.tenant_id,
            "lead_id": self.lead_id or None,
            "phone": self.phone,
            "last_call_id": call_id,
            "summary_3lines": summary_3lines[:800],
            "live_state_json": self.live_state.to_dict(),
            "objections_raised": self.live_state.objections_raised,
            "preferred_slot": self.live_state.preferred_slot or None,
            "last_outcome": last_outcome,
        }
        async with httpx.AsyncClient(timeout=8.0) as client:
            resp = await client.post(
                f"{sb_url}/rest/v1/lead_memory_snapshots?on_conflict=tenant_id,phone",
                json=payload,
                headers={
                    "Authorization": f"Bearer {sb_key}",
                    "apikey": sb_key,
                    "Content-Type": "application/json",
                    "Prefer": "resolution=merge-duplicates,return=minimal",
                },
            )
            return resp.status_code in (200, 201, 204)
