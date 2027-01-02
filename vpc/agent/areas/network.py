"""Network and speed (contracts 10.3, 10.4). The work stands in vpc/agent/network; here is only the table, and the
record of the traffic, which runs also while nobody looks. What needs root is vpc-root's (P3)."""
import os
import shutil

from .. import env as programs
from ..context import Stream, Topic, VpcError
from ..network import commands, counters, netuse, proxy, reach, record, speedtest, status, wifi

RECORD: dict = {}                       # state_dir -> Record of the running agent


async def history(ctx, args: dict) -> dict:
    kept = RECORD.get(ctx.app.state_dir)
    if not kept:
        raise VpcError("failed", "The record of the traffic is not running yet.")
    return await programs.in_thread(kept.history, args["iface"], args["period"])


async def set_proxy(ctx, args: dict) -> None:
    try:
        await proxy.set_(ctx, args)
    finally:
        status.STATUS.forget()          # the page shows what holds now at its next turn, also after half a save


HANDLERS = {
    "net.public_ip": reach.public_ip, "net.ping": reach.ping, "net.history": history, "net.proxy.set": set_proxy,
    "speed.run": speedtest.TEST.run, "speed.history": speedtest.TEST.history,
}
TOPICS = {
    "net": Topic(2, status.STATUS.read), "wifi": Topic(10, wifi.wifi), "net_saved": Topic(5, wifi.saved),
    "netuse": Topic(2, netuse.USE.read), "speed": Stream(speedtest.TEST.watch),
}


async def setup(app) -> None:
    kept = RECORD[app.state_dir] = record.Record(os.path.join(app.state_dir, "usage.json"), app.clock)
    app.spawn(record.keep_up(kept, app.clock.sleep))


async def teardown(app) -> None:
    if kept := RECORD.pop(app.state_dir, None):
        await programs.in_thread(kept.save)


async def caps(ctx) -> dict:
    return {"wifi": bool(await programs.in_thread(counters.wireless)), "warp": shutil.which("warp-cli") is not None,
            "nm": await commands.managed(ctx)}
