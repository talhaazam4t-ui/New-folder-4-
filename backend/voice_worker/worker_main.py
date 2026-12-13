"""LiveKit Agents CLI entrypoint for the Voice OS real-time worker."""

import logging
import signal
import sys
from typing import Any

from voice_worker.agent.receptionist import ReceptionistSession
from voice_worker.config import get_worker_settings

logger = logging.getLogger("voice_worker.main")

try:
    from livekit import agents  # type: ignore[import-untyped]
except Exception:
    agents = None


async def entrypoint(ctx: Any) -> None:
    """LiveKit Agent job entrypoint invoked per inbound/outbound SIP room."""
    await ctx.connect()
    room_metadata = getattr(ctx.room, "metadata", "") or "{}"
    session = ReceptionistSession(room_metadata=room_metadata)

    def _handle_participant(participant: Any) -> None:
        identity = getattr(participant, "identity", "")
        session.on_participant_connected(str(identity))

    def _handle_dtmf(sip_dtmf: Any) -> None:
        digit = getattr(sip_dtmf, "digit", "")
        session.on_dtmf_received(str(digit))

    if hasattr(ctx.room, "on"):
        ctx.room.on("participant_connected", _handle_participant)
        ctx.room.on("sip_dtmf_received", _handle_dtmf)

    try:
        await session.start_opening_disclosure()
    finally:
        await session.finalize_and_report_call()


def _install_sigterm_handler() -> None:
    def _graceful_exit(_signum: int, _frame: Any) -> None:
        logger.info("Voice Worker received shutdown signal; exiting cleanly.")
        sys.exit(0)

    signal.signal(signal.SIGTERM, _graceful_exit)
    signal.signal(signal.SIGINT, _graceful_exit)


def main() -> None:
    """Start the LiveKit Worker process with low-RAM concurrency caps."""
    logging.basicConfig(level=logging.INFO)
    _install_sigterm_handler()
    cfg = get_worker_settings()
    if agents is None:
        raise RuntimeError("livekit-agents package is required to start the LiveKit worker runtime")
    opts = agents.WorkerOptions(
        entrypoint_fnc=entrypoint,
        num_idle_processes=1,
        max_retry=3,
        ws_url=cfg.livekit_url,
        api_key=cfg.livekit_api_key,
        api_secret=cfg.livekit_api_secret,
    )
    agents.cli.run_app(opts)


if __name__ == "__main__":
    main()
