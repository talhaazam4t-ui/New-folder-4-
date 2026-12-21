"""Unit tests for Voice Worker inbound vs outbound vs manual room routing."""

import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from voice_worker.agent.lead_outreach_agent import LeadOutreachAgentSession
from voice_worker.agent.receptionist import ReceptionistSession
from voice_worker.worker_main import create_session_for_room, is_manual_dial_room


def test_manual_dial_rooms_stand_down():
    assert is_manual_dial_room({"source_mode": "manual_browser"}, "manual-abc") is True
    assert is_manual_dial_room({"source_mode": "manual_bridge"}, "bridge-123") is True
    assert is_manual_dial_room({"call_type": "manual"}, "room-1") is True
    assert is_manual_dial_room({}, "manual-39ee09ac-man_123") is True
    assert is_manual_dial_room({"call_type": "outbound_lead", "source_mode": "ai_agent"}, "ai-123") is False
    assert is_manual_dial_room({"call_type": "inbound"}, "inbound-123") is False


def test_outbound_routes_never_fall_back_to_receptionist():
    s1 = create_session_for_room(
        {
            "tenant_id": "39ee09ac-9d82-4761-8738-ba2fd62f28a3",
            "call_id": "ai_1",
            "call_type": "outbound_lead",
            "direction": "outbound",
            "source_mode": "ai_agent",
            "business_name": "Lux Real Estate",
        }
    )
    assert isinstance(s1, LeadOutreachAgentSession)

    s2 = create_session_for_room(
        {
            "tenant_id": "39ee09ac-9d82-4761-8738-ba2fd62f28a3",
            "call_id": "ai_2",
            "direction": "outbound",
        }
    )
    assert isinstance(s2, LeadOutreachAgentSession)

    s3 = create_session_for_room(
        {
            "tenant_id": "39ee09ac-9d82-4761-8738-ba2fd62f28a3",
            "call_id": "in_1",
            "call_type": "inbound",
        }
    )
    assert isinstance(s3, ReceptionistSession)
