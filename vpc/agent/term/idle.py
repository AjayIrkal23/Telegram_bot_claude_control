"""Once a minute: which terminals are over."""
import logging

from ...common.protocol import VpcError
from . import claude

log = logging.getLogger("vpc.agent")
EVERY = 60
IDLE = 24 * 3600


async def sweep(terminals, now: float) -> None:
    """Closes what has ended well, and a shell that nobody looks at, that runs nothing, and in which nothing was typed or
    printed for a day. Never one in which something runs, however long that takes."""
    for row in await terminals.rows():
        if row["viewers"]:
            continue
        if row["dead"]:
            over = row["status"] == 0
        else:
            over = now - row["moved"] > IDLE and await terminals.alone(row)
        if over:
            await terminals.end(row["id"])


async def always(app, terminals) -> None:
    while True:
        for step in (lambda: sweep(terminals, app.clock.now()), claude.widen_again):
            try:
                await step()
            except (VpcError, OSError) as error:
                log.warning("looking after the terminals failed: %s", error)
        await app.clock.sleep(EVERY)
