"""The socket of the chat (contracts 9): one request a connection, `{"cmd", "args"}` -> `{"ok"}` or `{"error"}`. It
only looks or takes access away; nothing here opens anything. An area may add commands with a table
`CTL = {cmd: async (ctx, args) -> data}`; each asks vpc-root by itself whether he has allowed it in the app."""
import asyncio
import json
import logging
import os

from ..common.protocol import APP_NAME, VpcError
from .context import Ctx
from .dispatch import failure
from .outbox import parse

log = logging.getLogger("vpc.agent")
REQUEST = 64 * 1024
ADMIN = {"devices": (), "remove": ("device",), "remove_browsers": (), "lock_all": (), "off": (), "deny_web": ("req",),
         "close_door": (), "not_me": ("device?", "round?"), "login_off": (), "forget": ("name",)}
LONGEST = {"name": 100}                 # characters of an argument, else 64: a PC is named by its name or its host


class Ctl:
    def __init__(self, app):
        self.app = app
        self._server: asyncio.AbstractServer | None = None

    async def start(self, path: str) -> None:
        self._server = await asyncio.start_unix_server(self._serve, path, limit=REQUEST)
        os.chmod(path, 0o600)

    async def stop(self) -> None:
        if self._server:
            self._server.close()

    async def _serve(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            line = await asyncio.wait_for(reader.readline(), 10)
            message = parse(line) or {}
            cmd, args = message.get("cmd"), message.get("args") or {}
            try:
                if not isinstance(cmd, str) or not isinstance(args, dict):
                    raise VpcError("bad_args", "That was no request.")
                answer = {"ok": await (self._while_there(reader, args) if cmd == "peer_wait"
                                       else self.command(cmd, args))}
            except VpcError as error:
                answer = {"error": error.msg}
            except Exception as error:
                answer = {"error": failure(error, self.app.pc, "a request of the chat").msg}
            writer.write(json.dumps(answer).encode() + b"\n")
            await writer.drain()
        except (OSError, ValueError, asyncio.TimeoutError):
            pass
        finally:
            writer.close()

    async def _while_there(self, reader: asyncio.StreamReader, args: dict):
        """`peer_wait` waits for a minute. A bot that hangs up meanwhile takes nothing: what comes is for the next one.
        Only this one: a command that changes something is finished also when nobody reads its answer."""
        work = asyncio.ensure_future(self.command("peer_wait", args))
        gone = asyncio.ensure_future(reader.read(1))        # one request a connection: any end of the wait is its end
        try:
            await asyncio.wait({work, gone}, return_when=asyncio.FIRST_COMPLETED)
            return work.result() if work.done() else None
        finally:
            work.cancel()
            gone.cancel()

    async def command(self, cmd: str, args: dict):
        if cmd == "page":
            return {"host": self.app.config["host"], "up": not self.app.off and self.app.door.links > 0}
        if cmd == "status":
            return await self.status()
        if cmd == "speed":
            return await self.app.dispatch.run(Ctx(self.app, act="speed.run"), {})
        if cmd == "busy":
            return {"rows": self.busy()}
        if cmd in ADMIN:
            return await self.app.root.call("admin", cmd=cmd, **_fields(cmd, args))
        for area in self.app.areas.modules.values():        # after the core's own, so none of those can be replaced
            if work := (getattr(area, "CTL", None) or {}).get(cmd):
                return await work(Ctx(self.app), args)
        raise VpcError("unknown_action", f"{APP_NAME} does not know this request.")

    def busy(self) -> list[str]:
        """What an update would cut off or slow down, a line for each (28.6). Root terminals and Claude sessions go on."""
        app = self.app
        ways = [("copy" if row.get("peer") else "download" if row["dir"] == "down" else "upload")
                for row in app.transfers.book.rows.values() if row["state"] == "running"]
        plural = {"download": "downloads", "upload": "uploads", "copy": "copies"}
        rows = [f"{count} {way if count == 1 else plural[way]}" for way in plural if (count := ways.count(way))]
        rows += [job["title"] for job in app.jobs.rows() if job["state"] == "running" and job["kind"].startswith("pkg.")]
        for one in sorted(app.sockets.open, key=lambda one: (one.kind, one.session.device["label"])):
            if (one.kind == "screen" and not one.paused) or one.kind == "talk" or (one.sees and not one.root):
                what = one.kind if one.kind in ("screen", "talk") else "terminal"
                rows.append(f"the {what} on {one.session.device['label']}")
        return rows

    async def _or_none(self, work):
        """A figure that is missing is no reason to show none."""
        try:
            return await asyncio.wait_for(work, 6)
        except Exception as error:
            log.warning("a figure of the status is missing (%s)", type(error).__name__)
            return None

    async def status(self) -> dict:
        app = self.app
        admin, live, slow, speeds = await asyncio.gather(
            app.root.call("admin", cmd="status", timeout=6), self._or_none(app.topics.read_once("live")),
            self._or_none(app.topics.read_once("slow")),
            self._or_none(app.dispatch.run(Ctx(app, act="speed.history"), {})))
        cpu, mem, net = ((live or {}).get(key) or {} for key in ("cpu", "mem", "net"))
        disk = next((d for d in (slow or {}).get("disks") or [] if d.get("mount") == "/"), None)
        speeds = speeds.get("rows") if isinstance(speeds, dict) else speeds
        return {"on": admin["on"], "links": app.door.links, **({"why": app.door.why} if app.door.why else {}),
                "host": app.config["host"], "cpu": _whole(cpu.get("pct")),
                "ram_used": _gib(mem.get("used")), "ram_total": _gib(mem.get("total")),
                "disk_pct": _whole(100 * disk["used"] / disk["total"]) if disk and disk.get("total") else None,
                "temp_c": _whole(cpu.get("temp_c")), "rx_bps": _whole(net.get("rx_bps")),
                "tx_bps": _whole(net.get("tx_bps")), "viewers": app.viewers(),
                "change": next(iter(app.changes.all()), None),
                "speed": max(speeds, key=lambda one: one.get("time") or 0) if speeds else None,
                "devices": admin["devices"], "browser_door": admin["browser_door"]}


def _fields(cmd: str, args: dict) -> dict:
    """The arguments of a command for vpc-root. One with `?` that is missing or empty is left out."""
    fields = {}
    for name in ADMIN[cmd]:
        key, value = name.rstrip("?"), args.get(name.rstrip("?"))
        if name.endswith("?") and value in (None, ""):
            continue
        if key == "round":              # a number, which a button's data carries as text
            value = int(value) if isinstance(value, str) and value.isdecimal() and len(value) < 10 else value
            good = type(value) is int and value >= 0
        else:
            good = isinstance(value, str) and 0 < len(value) <= LONGEST.get(key, 64)
        if not good:
            raise VpcError("bad_args", f"{cmd} needs {', '.join(one.rstrip('?') for one in ADMIN[cmd])}.")
        fields[key] = value
    return fields


def _whole(value) -> int | None:
    return None if value is None else round(value)


def _gib(value) -> int | None:
    return None if value is None else round(value / 2**30)
