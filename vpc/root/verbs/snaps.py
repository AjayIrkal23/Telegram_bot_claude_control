"""apps.snap_connect: gives a snap one of its plugs (camera, files ...) or takes it back."""
import re

from vpc.common.protocol import VpcError

from .common import out
from .packages import SNAP

_PLUG = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")


async def connect(rctx, args: dict, secret: dict) -> None:
    if not SNAP.fullmatch(args["snap"]) or not _PLUG.fullmatch(args["plug"]):
        raise VpcError("bad_args", "That is no name of a snap or of a plug.")
    plug = f"{args['snap']}:{args['plug']}"
    listed = [line.split() for line in (await out(rctx, ["snap", "connections", "--", args["snap"]])).splitlines()]
    if plug not in [words[1] for words in listed if len(words) > 2]:
        raise VpcError("not_found", f"{args['snap']} has no {args['plug']}.")
    await out(rctx, ["snap", "connect" if args["on"] else "disconnect", "--", plug])
