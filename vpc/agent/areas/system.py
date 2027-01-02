"""Overview and system (contracts 10.3, 10.4): what the PC does now and what runs on it. The work stands in
vpc/agent/system, one module a subject; here is only the table. What needs root is vpc-root's (P3)."""
import asyncio
import os

from ..context import Stream, Topic
from ..system import (
    containers,
    course,
    identity,
    impact,
    journal,
    live,
    packages,
    pm2,
    power,
    procs,
    services,
    sessions,
    signals,
    slow,
    updates,
)

HANDLERS = {
    "proc.signal": signals.signal_, "proc.nice": signals.nice, "proc.ionice": signals.ionice,
    "svc.user": services.user_op, "pm2.op": pm2.op, "pkg.simulate": packages.simulate,
    "power.lock": power.lock, "power.unlock": power.unlock, "power.screen_off": power.screen_off,
    "power.screen_on": power.screen_on, "power.profile": power.profile, "power.logout": power.logout,
    "power.impact": impact.impact, "power.wake": impact.wake,
}
TOPICS = {
    "live": Topic(1, live.topic), "slow": Topic(10, slow.read), "identity": Topic(None, identity.read),
    "procs": Topic(2, procs.read), "services": Topic(5, services.read), "timers": Topic(None, services.timers),
    "journal": Stream(journal.run), "containers": Topic(3, containers.read), "container_logs": Stream(containers.logs),
    "pm2": Topic(5, pm2.read), "updates": Topic(None, updates.read), "sessions": Topic(5, sessions.read),
    "users": Topic(None, sessions.users),
}


async def setup(app) -> None:
    app.spawn(course.keep(app.clock.sleep))         # the only work here without a viewer


def _docker() -> bool:
    """Docker runs and this user may talk to it. Never by connecting: that would start a stopped Docker."""
    return containers.running() and os.access(containers.SOCKET, os.W_OK)


async def caps(ctx) -> dict:
    return {"docker": await asyncio.to_thread(_docker), "pm2": pm2.daemon_env() is not None,
            "wake": list(impact.wakes(ctx.config)) or False}
