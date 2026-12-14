"""Loader & fast 0ms matcher for Outbound Sales Closer, BANT Qualifier, and Objection Battlecards."""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List, Optional

import yaml

_HERE = Path(__file__).resolve()


def _resolve_outbound_dir() -> Path:
    candidates = [
        _HERE.parents[4] / "configs" / "outbound_playbooks" if len(_HERE.parents) > 4 else None,
        _HERE.parents[3] / "configs" / "outbound_playbooks" if len(_HERE.parents) > 3 else None,
        Path("/app/configs/outbound_playbooks"),
        Path.cwd() / "configs" / "outbound_playbooks",
    ]
    for cand in candidates:
        if cand is not None and cand.exists():
            return cand
    return Path("/app/configs/outbound_playbooks")


_OUTBOUND_DIR = _resolve_outbound_dir()


@lru_cache(maxsize=8)
def load_outbound_playbook(playbook_id: str) -> Dict[str, Any]:
    """Load one YAML playbook from configs/outbound_playbooks/ by id."""
    safe_id = "".join(ch for ch in playbook_id if ch.isalnum() or ch in ("_", "-"))
    path = _OUTBOUND_DIR / f"{safe_id}.yaml"
    if not path.exists():
        return {}
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    return data if isinstance(data, dict) else {}


@lru_cache(maxsize=1)
def list_outbound_playbooks() -> Dict[str, Any]:
    """Return index + loaded summary of all outbound sales playbooks."""
    index_path = _OUTBOUND_DIR / "index.json"
    if not index_path.exists():
        return {"playbooks": [], "sources": {}}
    index_data = json.loads(index_path.read_text(encoding="utf-8"))
    enriched: List[Dict[str, Any]] = []
    for entry in index_data.get("playbooks", []):
        pid = str(entry.get("id") or "")
        doc = load_outbound_playbook(pid)
        enriched.append(
            {
                "id": pid,
                "title": doc.get("title") or pid,
                "file_path": entry.get("file_path"),
                "items": entry.get("items", 0),
                "source_repos": doc.get("source_repos", []),
                "voice_ready": bool(doc.get("voice_ready", True)),
            }
        )
    return {
        "generated_at": index_data.get("generated_at"),
        "sources": index_data.get("sources", {}),
        "playbooks": enriched,
    }


def get_niche_pitch_hook(lead_category: str) -> Dict[str, Any]:
    """Match a prospect's business niche to the highest-ROI opening hook & diagnostic question."""
    doc = load_outbound_playbook("niche_pitch_hooks")
    niches: List[Dict[str, Any]] = doc.get("niches") or []
    q = (lead_category or "").strip().lower()
    fallback: Dict[str, Any] = {
        "niche": "general_local_business",
        "opening_hook": "We give local businesses a 24/7 AI voice receptionist that answers in 1 second, qualifies leads, and books appointments.",
        "roi_anchor": "Capturing just one missed customer a month pays for the entire system.",
        "diagnostic_question": "Do you ever lose potential customers to voicemail after hours or when the phone lines get busy?",
    }
    if not niches:
        return fallback

    best = None
    best_score = 0
    for item in niches:
        kws = [str(k).lower() for k in (item.get("keywords") or [])]
        score = sum(2 if kw in q else 0 for kw in kws if kw)
        if score > best_score:
            best_score = score
            best = item
        if item.get("niche") == "general_local_business":
            fallback = item
    return best or fallback


def detect_objection_battlecard(utterance: str) -> Optional[Dict[str, Any]]:
    """Fast 0ms keyword detector (SalesCopilot-inspired) returning the matching objection battlecard."""
    text = (utterance or "").strip().lower()
    if not text:
        return None
    doc = load_outbound_playbook("objection_battlecards")
    for card in doc.get("battlecards") or []:
        for trig in card.get("triggers") or []:
            if str(trig).lower() in text:
                return card
    return None
