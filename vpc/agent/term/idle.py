"""Once a minute: which terminals are over."""
import logging

from ...common.protocol import VpcError
from ..push.front import SHELLS
from . import claude

log = logging.getLogger("vpc.agent")
EVERY = 60
IDLE = 24 * 3600
SET = 300                   # seconds that the date moves against the steady clock when it was set, or the PC has slept


async def sweep(terminals, now: float, since: float = 0, looked: dict | None = None) -> None:
    """Closes what has ended well, and a shell that nobody has looked at for a day, that runs nothing, and in which
    nothing was typed or printed for as long. Never one in which something runs, however long that takes.
    since: see always(). looked: terminal -> when somebody was last seen looking at it."""
    looked = {} if looked is None else looked
    for row in await terminals.rows():
        if row["viewers"]:
            looked[row["id"]] = now
            continue
        try:
            if row["dead"]:
                over = row["status"] == 0
            else:
                quiet = now - max(row["moved"], since, looked.get(row["id"], 0))
                # after `exec` another program is alone in the place of the shell
                over = quiet > IDLE and row["command"] in SHELLS and await terminals.alone(row)
            if over:
                await terminals.end_unseen(row["id"])
        except (VpcError, OSError) as error:            # one that is stuck does not keep the others
            log.warning("terminal %s was not looked after: %s", row["id"], error)


async def always(app, terminals) -> None:
    """What tmux noted before the date was set says nothing about how long ago that was, and an agent that has just
    started does not know who was looking. So the day begins again then: a terminal may be closed late, never early."""
    ahead, since = app.clock.now() - app.clock.mono(), app.clock.now()
    looked: dict = {}
    told: dict = {}                     # what is wrong with a step: said once, not every minute
    while True:
        now = app.clock.now()
        if abs(now - app.clock.mono() - ahead) > SET:
            since = now
        ahead = now - app.clock.mono()
        for name, step in (("sweep", lambda: sweep(terminals, now, since, looked)), ("widen", claude.widen_again)):
            try:
                await step()
                told.pop(name, None)
            except Exception as error:  # the next minute tries again; a sweep that has ended would never come back
                if told.get(name) != repr(error):
                    log.exception("looking after the terminals failed")
                told[name] = repr(error)
        await app.clock.sleep(EVERY)
