"""The socket /run/vpc/root.sock (contracts 8): lines of JSON from the agent (uid of the config) and from root."""
import asyncio
import inspect
import json
import math
import os
import re
import socket
import stat
import struct
from pathlib import Path

from vpc.common.protocol import VpcError

from . import ops

LINE = 4 * 1024 * 1024 + 65536              # a body of 4 MiB in its wrapping
UNSENT_MAX, AT_ONCE, CONNECTIONS = 32 << 20, 64, 128
CARRIED = {"term_attach": ({"sid": "str(64)", "attach": "str(64)", "cols": "int", "rows": "int"}, "attach"),
           "stream": ({"sid": "str(64)", "token": "str(64)", "sum": "str(64)?"}, "token")}


class Connection:
    def __init__(self, writer: asyncio.StreamWriter, root: bool):
        self.writer, self.root = writer, root

    def send(self, message: dict) -> None:
        """Whoever does not read what it asked for is cut, before it fills the memory."""
        transport = self.writer.transport
        if transport.is_closing():
            return
        if transport.get_write_buffer_size() > UNSENT_MAX:
            transport.abort()
            return
        line = json.dumps(message, separators=(",", ":")).encode() + b"\n"
        if len(line) > LINE:
            line = json.dumps({"id": message.get("id"), "ok": False, "code": "failed", "extra": {},
                               "msg": "The answer is too long."}).encode() + b"\n"
        self.writer.write(line)


def _number(text: str) -> float:
    """1e999 and NaN are numbers for Python, which would write them back as something that no browser can read."""
    if not math.isfinite(value := float(text)):
        raise ValueError("no number")
    return value


def refusal(error: VpcError) -> dict:
    return {"ok": False, "code": error.code, "msg": str(error.msg)[:500], "extra": error.extra}


class Server:
    def __init__(self, core):
        self.core, self.config = core, core.config
        self.main: Connection | None = None         # the agent's, which gets the events
        self._open: set[Connection] = set()
        self._server = None
        core.emit = self.emit

    async def start(self) -> None:
        path = Path(self.config.socket)
        if path.is_socket():
            path.unlink()
        old = os.umask(0o177)                       # never open to others, not even for a moment
        try:
            self._server = await asyncio.start_unix_server(self._serve, str(path), limit=LINE)
        finally:
            os.umask(old)
        if os.geteuid() == 0:
            os.chown(path, 0, self.config.gid)
            os.chmod(path, stat.S_IRUSR | stat.S_IWUSR | stat.S_IRGRP | stat.S_IWGRP)

    async def close(self) -> None:
        self._server.close()
        self.core.note_time()
        self.core.audit.sweep()                     # lines that wait for room would be gone with this process
        for conn in list(self._open):
            conn.writer.close()
        os.close(self.core.held)

    def emit(self, event: dict) -> None:
        if self.main:
            self.main.send(event)

    def _who(self, writer: asyncio.StreamWriter) -> bool | None:
        """True for root, False for the agent's user, None for everybody else."""
        raw = writer.get_extra_info("socket").getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12)
        uid = struct.unpack("3i", raw)[1]
        if uid == 0 or (self.config.test and uid == os.geteuid()):
            return True
        return False if uid == self.config.uid else None

    async def _serve(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        root = self._who(writer)
        if root is None or (not root and len(self._open) >= CONNECTIONS):       # `sudo vpc` always gets through
            writer.close()
            return
        conn = Connection(writer, root)
        self._open.add(conn)
        room = asyncio.Semaphore(AT_ONCE)
        try:
            while (line := await self._line(reader, conn)) is not None:
                request = self._parse(line, conn)
                if request is None:
                    continue
                if request.get("op") in ("term_attach", "stream"):
                    await self._carry(conn, request, reader, writer)
                    return
                await room.acquire()
                # a task each: a slow one holds up nobody. They begin in the order in which they came
                self.core.spawn(self._answer(conn, request)).add_done_callback(lambda _: room.release())
        except (ConnectionError, asyncio.CancelledError):
            pass
        finally:
            self._open.discard(conn)
            if self.main is conn:                   # the agent has gone, and every browser connection with it
                self.main = None
                self.core.sessions.end_all()
            writer.close()

    @staticmethod
    async def _line(reader: asyncio.StreamReader, conn: Connection) -> bytes | None:
        """The next line, None at the end. One that is too long is thrown away as it comes and answered bad_args."""
        head = None
        while True:
            try:
                line = await reader.readuntil(b"\n")
            except asyncio.LimitOverrunError as error:
                part = await reader.readexactly(max(1, error.consumed))
                head = part[:200] if head is None else head
                continue
            except asyncio.IncompleteReadError:
                return None
            if head is None:
                return line
            found = re.match(rb'\s*\{\s*"id"\s*:\s*(\d{1,15})\b', head)
            conn.send({"id": int(found[1]) if found else None,
                       **refusal(VpcError("bad_args", "That is too long for one message."))})
            head = None

    @staticmethod
    def _parse(line: bytes, conn: Connection) -> dict | None:
        try:
            request = json.loads(line, parse_float=_number, parse_constant=_number)
            if not isinstance(request, dict):
                raise ValueError("not an object")
        except (ValueError, RecursionError):
            conn.send({"id": None, **refusal(VpcError("bad_args", "That is no request."))})
            return None
        if not isinstance(request.get("id"), (int, str, type(None))) or len(str(request.get("id"))) > 64:
            request["id"] = None
        return request

    async def _answer(self, conn: Connection, request: dict) -> None:
        number = request.get("id")
        if request.get("op") == "events":
            await self._events(conn, number)
            return
        try:
            if request.get("op") == "upload_drop":
                from .verbs import rootfiles        # late: an area that does not load must not stop vpc-root
                work, given = rootfiles.drop, ops.fields(request, {"sid": "str(64)", "about": "obj"})
            else:
                work, given = ops.find(request, conn.root)
            data = work(self.core, **given)
            if inspect.isawaitable(data):
                data = await data
            conn.send({"id": number, "ok": True, "data": data})
        except VpcError as error:
            conn.send({"id": number, **refusal(error)})
        except Exception as error:
            self.core.broke(error)
            conn.send({"id": number, **refusal(VpcError("failed", "That did not work."))})

    async def _events(self, conn: Connection, number) -> None:
        """This is the agent's main connection from now on. An agent that was started again has no browser left."""
        if self.main is not conn:
            self.main = None
            self.core.sessions.end_all()
            self.main = conn
        conn.send({"id": number, "ok": True, "data": True})
        for change in self.core.changes.all():
            conn.send({"event": "change", **change})
        for job in self.core.jobs.each():       # as it is when its turn comes: the rows of all are too much at once
            conn.send({"event": "job", **job})
            await self._drain(conn.writer)
        if self.core.store.state["off"]:
            conn.send({"event": "off"})
        if self.core.peers.all:
            conn.send({"event": "pcs"})
        for host in self.core.invites.to_call():    # a joining, or a move that is not told yet
            conn.send({"event": "join", "host": host})

    async def _carry(self, conn: Connection, request: dict, reader, writer) -> None:
        """Hands the connection to the root terminal or the root file that the ticket was made for."""
        number, begun = request.get("id"), False

        def respond(answer: dict) -> None:
            nonlocal begun
            begun = True
            conn.send({"id": number, **answer})
        try:
            spec, name = CARRIED[request["op"]]
            given = ops.fields(request, spec)
            session, stream, args = self.core.tickets.take(given.pop("sid"), given.pop(name))
            rctx = self.core.context(session, stream, respond=respond)
            task = asyncio.ensure_future(self.core.areas.streams[stream](rctx, {**args, **given}, reader, writer))
            self.core.tickets.hold(session.sid, task, writer.transport, stream)
            try:
                await task
            finally:
                task.cancel()
        except (Exception, asyncio.CancelledError) as error:
            if not isinstance(error, (VpcError, ConnectionError, asyncio.CancelledError)):
                self.core.broke(error)
            if begun:
                writer.transport.abort()            # no line of JSON in the middle of a file or a terminal
                return
            conn.send({"id": number, **refusal(error if isinstance(error, VpcError)
                                               else VpcError("failed", "That did not work."))})
        await self._drain(writer)

    @staticmethod
    async def _drain(writer: asyncio.StreamWriter) -> None:
        try:
            await writer.drain()
        except (ConnectionError, asyncio.CancelledError):
            pass
