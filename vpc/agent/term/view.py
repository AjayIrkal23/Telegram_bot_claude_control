"""/ws/term (contracts 13): one viewer of one terminal. The terminal itself does not notice when it comes or goes.

    app -> PC   bytes: keys (at most 64 KiB)     {"t": "resize", cols, rows}   {"t": "ack", n}
    PC -> app   bytes: output                    {"t": "ok"} {"t": "state"} {"t": "exit"}"""
import asyncio
import contextlib
import json
from collections.abc import Coroutine

from aiohttp import WSMsgType

from ...common.protocol import VpcError
from ...common.ptybridge import Viewer
from . import claude
from .tmux import surroundings

KEYS = 64 * 1024
LOOK = 1                                # second between two looks at what goes on in it
STATE = ("alternate_on", "mouse", "command", "folder", "dead", "status")


class Own:
    """A terminal of the app."""

    def __init__(self, terminals, term: str):
        self.terminals, self.term = terminals, term

    async def row(self, exactly: bool = False) -> dict | None:
        """exactly: as it is now. None: it is gone."""
        rows = await (self.terminals.rows if exactly else self.terminals.glance)()
        return next((row for row in rows if row["id"] == self.term), None)

    async def argv(self, row: dict) -> list[str]:
        return [*self.terminals.tmux.argv, "attach", "-t", f"={self.term}"]

    async def ended(self, row: dict) -> bool:
        """What ended well goes away; with an error it stays readable until he closes it."""
        if row["status"] == 0:
            with contextlib.suppress(VpcError):         # another viewer of it was faster
                await self.terminals.end(self.term)
        return row["status"] == 0

    async def left(self) -> None:
        pass


class Claude:
    """A session of Claude. It is the bot's: nothing here ends it."""

    def __init__(self, term: str):
        self.term, self.name = term, ""

    async def row(self, exactly: bool = False) -> dict | None:
        return next((row for row in await claude.rows() if row["id"] == self.term), None)

    async def argv(self, row: dict) -> list[str]:
        self.name = row["name"]
        claude.looking[self.name] += 1
        await claude.make_ready(self.name)
        return [*claude.server().argv, "-T", "RGB", "attach", "-t", f"={row['name']}"]    # true colour for this viewer

    async def ended(self, row: dict) -> bool:
        return False

    def left(self) -> Coroutine:
        """Counted at once, not when the task runs: an agent that ends never gets there."""
        claude.looking[self.name] -= 1
        return self._widen()

    async def _widen(self) -> None:
        """His keys at the PC at once. For the width tmux needs a moment to see that its client is gone; idle.py looks
        again for what is missed here."""
        await claude.widen_again()
        for _ in range(100):
            if claude.looking[self.name]:
                return                                  # whoever is last does it
            row = await self.row()
            if row is None or not row["viewers"]:
                break
            await asyncio.sleep(0.1)
        await claude.widen_again()


async def serve(ctx, ws, place, cols: int, rows: int) -> None:
    row = await place.row(exactly=True)
    if row is None:
        raise VpcError("not_found", "That terminal has been closed.")
    await ws.send_str(json.dumps({"t": "ok", "id": row["id"], "title": row["title"], "root": False}))
    try:
        await _show(ws, place, await place.argv(row), cols, rows)
    finally:                                            # also of one who goes before tmux has him
        ctx.app.spawn(place.left())


async def _show(ws, place, argv: list[str], cols: int, rows: int) -> None:
    box: asyncio.Queue = asyncio.Queue()        # bytes and messages in their order; the viewer's window keeps it short
    viewer = Viewer(argv, surroundings(), cols, rows, box.put_nowait)
    sending = asyncio.ensure_future(_send(box, ws))
    parts = [asyncio.ensure_future(part) for part in (_keys(ws, viewer), _watch(place, box), viewer.closed.wait())]
    try:
        done, _ = await asyncio.wait([sending, *parts], return_when=asyncio.FIRST_COMPLETED)
        for part in done:
            part.result()                       # what the browser did wrong is told to it
        if sending not in done and parts[0] not in done:    # it ended, and the browser is still there
            await asyncio.wait({parts[1]}, timeout=LOOK + 2)            # who watches it says how
            box.put_nowait(None)                # and all that was printed goes out before that
            await sending
    finally:
        viewer.close()                          # before the first await: whoever is cancelled twice comes no further
        for part in (sending, *parts):
            part.cancel()
        await asyncio.gather(sending, *parts, return_exceptions=True)


async def _send(box: asyncio.Queue, ws) -> None:
    while (item := await box.get()) is not None:
        await (ws.send_bytes(item) if isinstance(item, bytes | bytearray) else ws.send_str(json.dumps(item)))


async def _keys(ws, viewer: Viewer) -> None:
    async for message in ws:
        if message.type == WSMsgType.BINARY:
            if len(message.data) > KEYS:
                raise VpcError("bad_args", "Too much at once for a keyboard.")
            viewer.write(message.data)
        elif message.type == WSMsgType.TEXT:
            try:
                said = json.loads(message.data)
                if said["t"] == "resize":
                    viewer.resize(int(said["cols"]), int(said["rows"]))
                elif said["t"] == "ack":
                    viewer.ack(int(said["n"]))
            except (ValueError, KeyError, TypeError, OverflowError, RecursionError):    # the last: endless brackets
                raise VpcError("bad_args", "That is no message of a terminal.") from None


async def _look(place, known: dict, box: asyncio.Queue) -> dict | None:
    """Tells what has changed. None: it is gone."""
    row = await place.row()
    if row is None:
        box.put_nowait({"t": "exit", "status": None})
        return None
    state = {name: row[name] for name in STATE}
    if state != known:
        box.put_nowait({"t": "state", **state})
        if row["dead"]:
            box.put_nowait({"t": "exit", "status": row["status"]})
    return None if row["dead"] and await place.ended(row) else state


async def _watch(place, box: asyncio.Queue) -> None:
    known: dict | None = {}
    while known is not None:
        try:
            known = await _look(place, known, box)
        except VpcError:                        # tmux is only slow just now
            pass
        await asyncio.sleep(LOOK)
