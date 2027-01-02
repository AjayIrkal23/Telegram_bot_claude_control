"""What goes on with root terminals beside the actions: the connection that shows one (contracts 8 `term_attach`, 13),
and the end of those that nobody uses."""
import asyncio
import contextlib
import itertools
import json
import os
import re
import struct

from vpc.common.protocol import VpcError
from vpc.common.ptybridge import Viewer

from . import terminals

FRAME = 64 * 1024                       # of keys or JSON from the app; more is no terminal
BYTES, JSON = 0, 1
LOOK, SWEEP = 1, 60
BACK = 5                                # rounds of the sweep after a start in which he can unlock and look again
SHELLS = ("bash", "sh", "dash", "zsh", "fish")      # after `exec` another program is alone in the place of one
ENV = {"HOME": "/root", "PATH": "/usr/bin:/bin", "LANG": "C.UTF-8", "TERM": "xterm-256color"}
_STATE = ("alternate_on", "mouse", "command", "folder", "dead", "status")
_quiet: dict[str, tuple[int, float]] = {}   # term -> (when tmux says it last moved, the same on our clock)


async def view(rctx, args: dict, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
    core, row = rctx.core, await terminals.find(rctx.core, args["id"])
    # before the first answer, so that he reads it when there is no pty or no process left
    viewer = Viewer([*terminals.base(core), "attach", "-t", f"={row['id']}"], ENV, args["cols"], args["rows"],
                    lambda data: send(BYTES, data))
    over = False

    def send(kind: int, payload: bytes) -> None:
        writer.write(struct.pack(">BI", kind, len(payload)) + payload)

    def say(message: dict) -> None:
        nonlocal over
        if message["t"] == "exit":
            if over:                    # how it ended was told: not again when its pane goes away too
                return
            over = True
        send(JSON, json.dumps(message).encode())
    rctx.answer({"id": row["id"], "title": row["title"]})
    parts = [asyncio.ensure_future(part) for part in (
        _keys(reader, viewer), _watch(core, row["id"], say), viewer.closed.wait())]
    try:
        done, _ = await asyncio.wait(parts, return_when=asyncio.FIRST_COMPLETED)
        if parts[2] in done and not parts[1].done():        # it was closed elsewhere, or its shell has just ended
            await _look(core, row["id"], {}, say)
    finally:
        viewer.close()
        for part in parts:
            part.cancel()
        await asyncio.gather(*parts, return_exceptions=True)


async def _keys(reader: asyncio.StreamReader, viewer: Viewer) -> None:
    """[u8 type][u32 length][payload] until the app goes away or sends what is none of it."""
    while True:
        try:
            kind, length = struct.unpack(">BI", await reader.readexactly(5))
            if length > FRAME:
                return
            payload = await reader.readexactly(length)
        except asyncio.IncompleteReadError:
            return
        if kind == BYTES:
            viewer.write(payload)
            continue
        try:
            message = json.loads(payload)
            if message["t"] == "resize":
                viewer.resize(int(message["cols"]), int(message["rows"]))
            elif message["t"] == "ack":
                viewer.ack(int(message["n"]))
        except (ValueError, KeyError, TypeError, OverflowError):
            return


async def _look(core, term: str, known: dict, say) -> dict | None:
    """Tells what has changed. None: it is gone."""
    try:
        row = await terminals.find(core, term)
    except VpcError as error:
        if error.code != "not_found":                       # tmux is only slow just now
            return known
        say({"t": "exit", "status": None})
        return None
    state = {name: row[name] for name in _STATE}
    if state != known:
        say({"t": "state", **state})
        if row["dead"]:
            say({"t": "exit", "status": row["status"]})
    if row["dead"] and row["status"] == 0:                  # ended well: nothing to read there any more
        with contextlib.suppress(VpcError):                 # written to the journal by the end itself
            await terminals.end(core, term)
        return None
    return state


async def _watch(core, term: str, say) -> None:
    known: dict | None = {}
    while known is not None:
        known = await _look(core, term, known, say)
        await asyncio.sleep(LOOK)


async def _alone(core, row: dict) -> bool:
    """Whether nothing but its shell is left in it."""
    if core.config.record:                                  # test mode has no scope that counts
        with open(f"/proc/{row['pid']}/task/{row['pid']}/children") as file:
            return not file.read().split()
    _, out, _ = await core.run(["systemctl", "show", terminals.unit(row["id"]), "-p", "TasksCurrent", "--value"])
    return out.strip() == "1"


def _idle(core, row: dict) -> float:
    """Seconds since anything moved in it or he looked at it, on the clock that never jumps. tmux counts by the time of
    day, so that only says whether something moved and, at the first look, how long ago."""
    now = core.clock.now()
    moved, since = _quiet.get(row["id"], (None, 0.0))
    if row["viewers"]:
        since = now
    elif moved != row["moved"]:
        # at the first look it may have been quiet for long (vpc-root was started again); later, for one round at most
        most = terminals.IDLE + 1 if moved is None else SWEEP
        since = now - min(max(core.clock.wall() - row["moved"], 0), most)
    _quiet[row["id"]] = row["moved"], since
    return now - since


async def _over(core, row: dict) -> bool:
    idle = _idle(core, row)
    if row["viewers"] or row["dead"]:
        return not row["viewers"] and row["status"] == 0
    return idle > terminals.IDLE and row["command"] in SHELLS and await _alone(core, row)


async def sweep(core) -> None:
    """Ends what ended by itself, and a shell that nobody looks at, that runs nothing and in which nothing moved for
    half an hour: a root shell is not left lying about."""
    terms = [row["id"] for row in await terminals.rows(core)]
    for gone in set(_quiet) - set(terms):
        del _quiet[gone]
    for term in terms:
        try:
            # looked at once more: to end the one before may have taken long, and he may have opened this one since
            if await _over(core, await terminals.find(core, term)):
                await terminals.end(core, term)
        except (VpcError, OSError) as error:        # one that does not end keeps no other one open
            if getattr(error, "code", "") != "not_found":
                core.broke(error)


async def _orphans(core) -> None:
    """Scopes whose terminal is gone, because vpc-root was ended while it closed one, or because the scope did not
    stop then. Only when tmux itself says which terminals there are: a server that does not answer is no reason to end
    them all."""
    if not os.path.exists(core.config.term_socket):
        return
    # the scopes first: a terminal that is made meanwhile is then only in the second list
    _, out, _ = await core.run(["systemctl", "list-units", "--type=scope", "--plain", "--no-legend", "vpcterm-*.scope"])
    await terminals.tmux(core, "display-message", "-p", "#{pid}")
    known = {terminals.unit(row["id"]) for row in await terminals.rows(core)}
    for name in re.findall(r"^(vpcterm-t[0-9a-f]{8}\.scope) ", out, re.M):
        if name not in known:
            await core.run(["systemctl", "stop", name], timeout=110)


async def _always(core) -> None:
    told: dict = {}                                 # step -> what is wrong with it: not again every minute
    for number in itertools.count():
        for step in (_orphans, sweep) if number >= BACK else (_orphans,):
            try:
                await step(core)
                told.pop(step, None)
            except (VpcError, OSError) as error:
                if told.get(step) != repr(error):
                    core.broke(error)
                told[step] = repr(error)
        await asyncio.sleep(SWEEP)


def setup(core) -> None:
    core.spawn(_always(core))
