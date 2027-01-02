"""The sound program of one conversation (contracts 14.6, `vpc/talk/main.py`): what goes to it, what comes from it and
what of that the app, the sound server and the agent get. It has no table of its own; `talk.py` starts and ends it."""
import asyncio
import json
import logging
import struct

from aiohttp import WSMsgType

from ..context import VpcError
from ..devices import bus
from ..devices import talk as devices
from ..outbox import parse
from .screen import Child

log = logging.getLogger("vpc.agent")
NOTES = "org.freedesktop.Notifications"
APP, VOICE, AGENT = 0, 2, 3             # types of the frames: JSON of app or for it, voice, JSON of agent or for it
LARGEST = 1 << 16                       # bytes of one frame of the program
VOICE_MOST = 4096                       # bytes of one voice message of the app; the longest that fits has 2,022
WAITS = 4000                            # bytes that may wait for the browser before voice is thrown away
LOOK = 1                                # seconds between two looks at the volume
QUIET = 900                             # seconds without a touch of the app until the line ends


class Talker(Child):
    def __init__(self, ctx, ws, proc, line, mic: str, speaker: str, sockets: tuple, fixed: tuple, touched: dict):
        super().__init__(ctx, ws, proc, False, "")
        self.line, self.mic, self.speaker, self.touched = line, mic, speaker, touched
        self.sockets, self.fixed = sockets, fixed   # of `devices.look`, as far as the sound server has told them
        self.notice = None              # the number of the notice that the program shows
        self.began = ctx.app.clock.mono()
        self.why = self.phase = ""      # the reason of the program's `closed`, and the phase that it told last
        self.opened, self.told = False, None    # whether the line was open once; the volume that the app knows
        self.look_now = asyncio.Event()

    async def tell(self, message, kind: int = APP) -> None:
        data = message if kind == VOICE else json.dumps(message, separators=(",", ":")).encode()
        try:
            self.proc.stdin.write(struct.pack(">IB", len(data), kind) + data)
            await self.proc.stdin.drain()
        except (ConnectionError, RuntimeError):         # it has ended; `listen` notices that too
            pass

    async def _to_app(self, send, data) -> None:
        """Nothing more once the end is decided. A browser that went is noticed by `forward`."""
        if self.line.why or self.ending:
            return
        try:
            await send(data)
        except (ConnectionError, RuntimeError):
            pass

    async def listen(self) -> None:
        """Until the program ends, also while it is being ended: a button of its notice counts to the last."""
        out = self.proc.stdout
        try:
            while True:
                size, kind = struct.unpack(">IB", await out.readexactly(5))
                if size > LARGEST:
                    raise VpcError("failed", "The sound program has sent something odd.")
                data = await out.readexactly(size)
                if kind == VOICE:
                    request = self.ws._req      # no public way to what waits there; None once the socket is answered
                    if request and request.transport and request.transport.get_write_buffer_size() <= WAITS:
                        await self._to_app(self.ws.send_bytes, data)
                elif kind == APP:
                    self._noted(parse(data) or {})
                    await self._to_app(self.ws.send_str, data.decode())
                elif kind == AGENT:
                    self._reported(parse(data) or {})
        except asyncio.IncompleteReadError:
            pass

    def _noted(self, said: dict) -> None:
        if said.get("t") == "closed":
            self.why = said.get("reason")
        elif said.get("t") == "state":
            if said.get("phase") == "open" and self.phase != "open":    # the app hears the volume at each opening
                self.opened, self.told = True, None
                self.look_now.set()
                self.ctx.app.spawn(self._check_tone())
            self.phase = said.get("phase")

    def _reported(self, said: dict) -> None:
        state = self.ctx.app.state
        if said.get("t") == "tone" and not self.ending:     # not after the volume has been put back
            self.ctx.app.spawn(self._ready_for_tone())
        elif said.get("t") == "muted":
            if said.get("on"):
                state["talk_muted"] = 0     # `talk.py` makes it "2 minutes from now" when this line ends
            else:
                state.pop("talk_muted", None)
        elif said.get("t") == "notice" and type(said.get("id")) is int:
            self.notice = said["id"]

    def _replugged(self, now: dict) -> bool:
        """Pulled out, headphones plugged in, another microphone of the card: the conversation is over (`device`)."""
        self.fixed = self.fixed or now["fixed"]
        seen = now["sockets"]
        if seen is None:
            return True
        self.sockets = tuple(one or two for one, two in zip(self.sockets, seen))    # one named only now is taken
        return seen != self.sockets

    async def _ready_for_tone(self) -> None:
        """Beside `listen`, which has to go on reading: the sound server may take longer than the end of a line waits
        for the program's last words, and a button of the notice may be among them."""
        try:
            if self._replugged(await devices.look(self.mic, self.speaker)):
                return self.line.end("device")      # no tone into an empty socket, nor louder headphones
            await devices.louder(self.ctx.app, self.speaker)
        except VpcError as error:       # no answer: the program then ends with `no_tone`, its microphone never open
            if error.code == "not_found":       # one of the two went while the program had no stream on it
                return self.line.end("device")
            log.warning("the speaker is not ready for the tone (%s)", error.code)
        else:
            await self.tell({"t": "tone"}, AGENT)

    async def _check_tone(self) -> None:
        """The tone counts only if the loudspeaker still let it through at its end (SPEC talk 5.4): it can be muted,
        turned down or pulled out while it rings, which the program does not see. The microphone is open by now, so
        one look decides."""
        try:
            now = await devices.look(self.mic, self.speaker)
        except VpcError:                # a device went: the program says so
            return
        unheard = now["muted"] or now["value"] < devices.QUIETEST - devices.SAME
        if self.ending:                 # an ending line may have its old volume back already
            return
        if self._replugged(now):
            self.line.end("device")
        elif unheard:
            self.line.end("no_tone")

    async def forward(self) -> None:
        """From the app until the browser is gone. `here` and `volume` are the agent's own."""
        async for message in self.ws:
            if message.type == WSMsgType.BINARY and len(message.data) <= VOICE_MOST:
                await self.tell(message.data, VOICE)
            elif message.type == WSMsgType.TEXT and (said := parse(message.data)):
                if said.get("t") == "here":
                    self.ctx.session.used()         # the only thing on this socket that counts as use
                    self.touched[self.line.device] = self.ctx.app.clock.mono()
                elif said.get("t") == "volume":
                    await self._volume(said.get("value"))
                else:
                    await self.tell(said)

    async def _volume(self, value) -> None:
        if self.phase != "open" or type(value) not in (int, float) or not -1e9 < value < 1e9:
            return
        try:
            await devices.volume(self.ctx.app, value)
        except VpcError:                # the device went: the program says so
            pass
        self.look_now.set()

    async def guard(self) -> None:
        """Once a second, in every phase: the sockets, the volume for the app, the microphone's mute for the program,
        and the 15 minutes."""
        clock, mic_muted, odd = self.ctx.app.clock, None, 0
        while clock.mono() - self.touched[self.line.device] < QUIET:
            try:
                now = await devices.look(self.mic, self.speaker)
            except VpcError:            # a device went: the program notices that by itself
                now = None
            if now:
                odd = odd + 1 if self._replugged(now) else 0
                if odd == 2:            # one look could be a flicker
                    return self.line.end("device")
                if now["mic_muted"] != mic_muted:
                    mic_muted = now["mic_muted"]
                    await self.tell({"t": "mic", "muted": mic_muted}, AGENT)
                said = {"t": "volume", "value": now["value"], "muted": now["muted"]}
                if self.opened and said != self.told:
                    self.told = said
                    await self._to_app(self.ws.send_str, json.dumps(said))
            await clock.wait(self.look_now, LOOK)
            self.look_now.clear()
        self.line.end("quiet")

    async def take_notice_away(self) -> None:
        """A program that crashed or had to be killed leaves its notice: it goes on saying that the microphone is on,
        lies over the notice of the next conversation, and its buttons do nothing. Once the program has ended."""
        if self.notice is None or self.proc.returncode == 0:
            return
        try:
            await bus.call(await bus.session(self.ctx), NOTES, "/org/freedesktop/Notifications", NOTES,
                           "CloseNotification", "u", [self.notice], timeout=2)
        except VpcError as error:
            log.warning("the notice of the conversation stays at the PC (%s)", error.code)
