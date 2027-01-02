"""container.op and container.protected. A container is named by its id and looked up in Docker's own list, also a
stopped one; its name and its compose project say whether it is protected."""
import re

from vpc.common import protect
from vpc.common.protocol import VpcError

from .common import may, out

# never `docker inspect`: it holds the environment of the program, with its passwords
LIST = ["docker", "ps", "-a", "--no-trunc", "--format",
        '{{.ID}}\t{{.Names}}\t{{.Label "com.docker.compose.project"}}']


async def change(rctx, args: dict, secret: dict) -> None:
    rows = [line.split("\t") for line in (await out(rctx, LIST)).splitlines() if line.count("\t") == 2]
    found = [row for row in rows if re.fullmatch(r"[0-9a-f]{12,64}", args["id"]) and row[0].startswith(args["id"])]
    if len(found) != 1:
        raise VpcError("not_found", "That container is not there any more.")
    whole, name, project = found[0]
    may(rctx, protect.check("container", name, args["op"], rctx.config.pc, also=[project]), "container.protected", args)
    try:        # the first line says why; the last one of `docker start` only names the container
        await out(rctx, ["docker", args["op"], "--", whole], line=0)
    except VpcError as error:
        if error.code == "timeout":                 # only our docker command was ended, not the daemon's work
            error = VpcError("timeout", f"Docker is still busy with {name} after a minute. Look at it again soon.")
        raise error from None
