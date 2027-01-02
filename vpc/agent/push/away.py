"""Another PC of the list does not answer any more. Its page is asked on the way that his phone takes too."""
import asyncio
import ssl
import time

from ...common import pcs

EVERY, PATIENCE = 60, 15
LOOKS = 5                               # so many in a row, a minute apart: a PC that slept wakes up without a network


async def answers(addr: str, host: str) -> bool:
    """Whether the PC called `host` answers through the server at `addr`. Its certificate is not checked: nothing is
    sent, and nothing believed but that somebody answered."""
    async def ask() -> bool:
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        context.check_hostname, context.verify_mode = False, ssl.CERT_NONE
        server, _, port = addr.rpartition(":")
        reader, writer = await asyncio.open_connection(server, int(port), ssl=context, server_hostname=host)
        try:
            writer.write(f"GET /healthz HTTP/1.1\r\nHost: {host}\r\nConnection: close\r\n\r\n".encode())
            return b" 200 " in await reader.readline()
        finally:
            writer.close()
    try:
        return await asyncio.wait_for(ask(), PATIENCE)
    except (OSError, ValueError, asyncio.TimeoutError):
        return False


class Away:
    kind = "away"

    def __init__(self, watch):
        self.watch, self.app = watch, watch.app
        self.addr = (self.app.config.get("front") or {}).get("addr")
        self._heard: dict[str, float] = {}      # when each has answered last
        self._silent: dict[str, int] = {}       # looks in a row without an answer

    async def wait(self) -> None:
        await self.app.clock.sleep(EVERY)

    def forget(self) -> None:
        self._heard, self._silent = {}, {}
        if self.watch.saved.get("away"):
            self.watch.saved["away"] = {}

    async def look(self) -> None:
        # read anew each time: a PC may have joined, left or been taken out of the setup for a while (27.4)
        others = {p.name: p.host for p in pcs.known(self.app.pc) if p.host and not p.away}
        for name, host in others.items() if self.addr else ():
            if await answers(self.addr, host):
                self._heard[name], self._silent[name] = self.app.clock.now(), 0
                await self._back(name)
            elif name in self._heard or name in self._gone():
                self._silent[name] = self._silent.get(name, 0) + 1
                await self._still_away(name, host)

    def _gone(self) -> dict:
        """saved["away"]: {name: {"since", "told"}} of those that are silent now."""
        return self.watch.saved.get("away") or {}

    def _note(self, name: str, entry: dict | None) -> None:
        rest = {key: value for key, value in self._gone().items() if key != name}
        self.watch.saved["away"] = {**rest, name: entry} if entry else rest

    async def _back(self, name: str) -> None:
        entry = self._gone().get(name)
        if not entry or (entry["told"] and not await self.watch.tell(
                "away", f"{name} answers again.", "", f"away:{name}", True)):
            return
        self._note(name, None)

    async def _still_away(self, name: str, host: str) -> None:
        entry = self._gone().get(name)
        if not entry:
            entry = {"since": self._heard[name], "told": False}
            self._note(name, entry)
        if entry["told"] or self._silent[name] < LOOKS or not await answers(self.addr, self.app.config["host"]):
            return                      # when our own page is out of reach too, it is the server or our line
        if await answers(self.addr, host):
            return                      # the line came back between the two questions; the next look sees it
        self._note(name, {**entry, "told": True})
        time.tzset()                    # he may have changed the time zone since we were started
        since = time.strftime("%H:%M", time.localtime(entry["since"]))
        if not await self.watch.tell("away", f"{name} has not answered since {since}.", "", f"away:{name}"):
            self._note(name, entry)
