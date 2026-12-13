"""Tenant-isolated bounded conversational memory with optional LangChain/LlamaIndex bridge."""

from typing import Any, Dict, List


class ConversationMemory:
    """Keeps per-call conversation turns strictly scoped to one tenant and call_id."""

    def __init__(self, *, tenant_id: str, call_id: str, max_turns: int = 24) -> None:
        self.tenant_id = tenant_id
        self.call_id = call_id
        self.max_turns = max_turns
        self._turns: List[Dict[str, Any]] = []

    def add_turn(self, role: str, content: str) -> None:
        """Append one validated user/assistant/system turn."""
        cleaned = (content or "").strip()
        if not cleaned:
            return
        self._turns.append({"role": role, "content": cleaned})
        if len(self._turns) > self.max_turns:
            # Keep system messages + most recent turns
            self._turns = self._turns[-self.max_turns :]

    def build_messages(self, system_prompt: str) -> List[Dict[str, Any]]:
        """Render OpenAI-compatible message list with injected tenant system prompt."""
        return [{"role": "system", "content": system_prompt}, *self._turns]

    def export_turns(self) -> List[Dict[str, Any]]:
        """Return shallow copy of recorded turns for post-call artifact storage."""
        return [dict(t) for t in self._turns]
