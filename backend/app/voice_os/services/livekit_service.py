"""LiveKit Server token minting and SIP Twirp REST management for Voice OS."""

import time
from typing import Any, Dict, List, Optional

import httpx
from jose import jwt

from app.voice_os.core.config import get_voice_os_settings


class LiveKitService:
    """Self-hosted LiveKit + LiveKit SIP integration via HS256 JWTs and Twirp REST."""

    def mint_access_token(
        self,
        *,
        room_name: str,
        identity: str,
        name: Optional[str] = None,
        metadata: Optional[str] = None,
        ttl_seconds: int = 1800,
        can_publish: bool = True,
        can_subscribe: bool = True,
    ) -> str:
        """Mint a LiveKit WebRTC room access token."""
        cfg = get_voice_os_settings()
        now = int(time.time())
        claims: Dict[str, Any] = {
            "iss": cfg.livekit_api_key,
            "sub": identity,
            "iat": now,
            "nbf": now,
            "exp": now + ttl_seconds,
            "video": {
                "roomJoin": True,
                "room": room_name,
                "canPublish": can_publish,
                "canSubscribe": can_subscribe,
                "canPublishData": True,
            },
        }
        if name:
            claims["name"] = name
        if metadata:
            claims["metadata"] = metadata
        return jwt.encode(claims, cfg.livekit_api_secret, algorithm="HS256")

    def _mint_sip_admin_token(self) -> str:
        cfg = get_voice_os_settings()
        now = int(time.time())
        claims = {
            "iss": cfg.livekit_api_key,
            "sub": "voice-os-backend",
            "iat": now,
            "nbf": now,
            "exp": now + 300,
            "sip": {"admin": True, "call": True},
            "video": {"roomCreate": True, "roomList": True, "roomAdmin": True},
        }
        return jwt.encode(claims, cfg.livekit_api_secret, algorithm="HS256")

    async def _twirp_post(self, service: str, method: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        cfg = get_voice_os_settings()
        base = cfg.livekit_api_url.rstrip("/").replace("wss://", "https://").replace("ws://", "http://")
        token = self._mint_sip_admin_token()
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(
                f"{base}/twirp/livekit.{service}/{method}",
                headers={
                    "Authorization": f"Bearer {token}",
                    "Content-Type": "application/json",
                },
                json=payload,
            )
        resp.raise_for_status()
        return resp.json() if resp.text else {}

    async def create_sip_inbound_trunk(
        self,
        *,
        name: str,
        numbers: List[str],
        allowed_addresses: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        """Register an inbound SIP trunk on LiveKit SIP."""
        trunk_payload: Dict[str, Any] = {
            "trunk": {
                "name": name,
                "numbers": numbers,
                "allowed_addresses": allowed_addresses or ["127.0.0.1"],
            }
        }
        return await self._twirp_post("SIP", "CreateSIPInboundTrunk", trunk_payload)

    async def create_sip_outbound_trunk(
        self,
        *,
        name: str,
        address: str,
        numbers: List[str],
        transport: int = 2,
    ) -> Dict[str, Any]:
        """Register an outbound SIP trunk on LiveKit SIP pointing to local Asterisk (127.0.0.1:5060)."""
        trunk_payload: Dict[str, Any] = {
            "trunk": {
                "name": name,
                "address": address,
                "numbers": numbers,
                "transport": transport,
            }
        }
        return await self._twirp_post("SIP", "CreateSIPOutboundTrunk", trunk_payload)

    async def create_sip_dispatch_rule(
        self,
        *,
        trunk_ids: List[str],
        room_prefix: str = "vos-",
        metadata: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Create a LiveKit SIP individual room dispatch rule."""
        payload: Dict[str, Any] = {
            "rule": {
                "dispatchRuleIndividual": {"roomPrefix": room_prefix},
            },
            "trunk_ids": trunk_ids,
        }
        if metadata:
            payload["metadata"] = metadata
        return await self._twirp_post("SIP", "CreateSIPDispatchRule", payload)

    async def create_room(
        self,
        *,
        name: str,
        metadata: Optional[str] = None,
        empty_timeout: int = 120,
    ) -> Dict[str, Any]:
        """Pre-create a LiveKit room with tenant-scoped JSON metadata before SIP dial."""
        payload: Dict[str, Any] = {"name": name, "empty_timeout": empty_timeout}
        if metadata:
            payload["metadata"] = metadata
        return await self._twirp_post("RoomService", "CreateRoom", payload)

    async def create_sip_participant(
        self,
        *,
        sip_trunk_id: str,
        sip_call_to: str,
        room_name: str,
        participant_identity: str,
        participant_name: Optional[str] = None,
        play_ringtone: bool = True,
        headers: Optional[Dict[str, str]] = None,
    ) -> Dict[str, Any]:
        """Trigger an outbound SIP call bridging into a LiveKit room."""
        payload: Dict[str, Any] = {
            "sip_trunk_id": sip_trunk_id,
            "sip_call_to": sip_call_to,
            "room_name": room_name,
            "participant_identity": participant_identity,
            "participant_name": participant_name or sip_call_to,
            "play_ringtone": play_ringtone,
        }
        if headers:
            payload["headers"] = headers
        return await self._twirp_post("SIP", "CreateSIPParticipant", payload)

    async def sip_trunk_health_check(self) -> Dict[str, Any]:
        """Verify LiveKit SIP trunk registration state via Twirp without exposing secrets."""
        cfg = get_voice_os_settings()
        base = (cfg.livekit_api_url or "").strip().rstrip("/")
        if not base or cfg.livekit_api_secret == "devsecret_change_me_32_chars_minimum":
            return {"ok": False, "configured": False, "detail": "LiveKit SIP credentials not configured"}
        try:
            inbound = await self._twirp_post("SIP", "ListSIPInboundTrunk", {})
            outbound = await self._twirp_post("SIP", "ListSIPOutboundTrunk", {})
            in_items = list(inbound.get("items") or [])
            out_items = list(outbound.get("items") or [])
            connected = len(in_items) > 0 and len(out_items) > 0
            detail = f"Connected ({len(in_items)} inbound, {len(out_items)} outbound)"
            if not connected:
                detail = f"Trunk missing ({len(in_items)} inbound, {len(out_items)} outbound)"
            return {
                "ok": connected,
                "configured": True,
                "inbound_trunks": len(in_items),
                "outbound_trunks": len(out_items),
                "detail": detail,
            }
        except Exception as exc:
            return {"ok": False, "configured": True, "detail": f"SIP Twirp error: {exc}"}

    async def health_check(self) -> Dict[str, Any]:
        """Verify LiveKit server HTTP reachability without breaking when local VPS is offline."""
        cfg = get_voice_os_settings()
        base = (cfg.livekit_api_url or "").strip().rstrip("/")
        if not base or cfg.livekit_api_secret == "devsecret_change_me_32_chars_minimum":
            return {"ok": False, "configured": False, "detail": "LIVEKIT_API_SECRET using default placeholder"}
        http_base = base.replace("wss://", "https://").replace("ws://", "http://")
        try:
            async with httpx.AsyncClient(timeout=4.0) as client:
                resp = await client.get(f"{http_base}/")
            return {"ok": resp.status_code < 500, "configured": True, "status_code": resp.status_code}
        except Exception as exc:
            return {"ok": False, "configured": True, "detail": str(exc)}


livekit_service = LiveKitService()
