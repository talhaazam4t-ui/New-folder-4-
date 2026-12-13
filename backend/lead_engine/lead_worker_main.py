"""Combined asyncio entrypoint supervising discovery_worker and outbound_dispatcher."""

import asyncio
import logging
import signal
import sys
from typing import Any

from lead_engine.discovery_worker import discovery_worker
from lead_engine.outbound_dispatcher import outbound_dispatcher

logger = logging.getLogger("voice_os.lead_worker_main")


def _install_signal_handlers() -> None:
    def _shutdown(_signum: int, _frame: Any) -> None:
        logger.info("Lead Worker shutting down gracefully.")
        sys.exit(0)

    signal.signal(signal.SIGTERM, _shutdown)
    signal.signal(signal.SIGINT, _shutdown)


async def run_supervisors() -> None:
    """Run OSM lead discovery and human-approved outbound dialing concurrently."""
    await asyncio.gather(
        discovery_worker.run_forever(),
        outbound_dispatcher.run_forever(interval_seconds=15),
    )


def main() -> None:
    """Entrypoint for the vos-lead-worker container."""
    logging.basicConfig(level=logging.INFO)
    _install_signal_handlers()
    asyncio.run(run_supervisors())


if __name__ == "__main__":
    main()
