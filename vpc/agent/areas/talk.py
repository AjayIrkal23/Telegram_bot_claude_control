"""Talking with the people at this PC (contracts 14.6): who may, one conversation at a time, and what outlives it.
Which devices and how loud stands in `devices/talk.py`, the program of one conversation in `talk_child.py`."""
import asyncio
import json
import logging
import unicodedata
import weakref
from pathlib import Path

from .. import env as programs
from ..context import Topic, VpcError
from ..devices import talk as devices
from ..devices.onchange import on_change
from .screen import PYTHON, _until_the_first_ends
from .talk_child import Talker

log = logging.getLogger("vpc.agent")
PROGRAM = Path(__file__).resolve().parents[2] / "talk" / "main.py"
MUTED_FOR = 120                 # seconds that a switched off microphone and an End at the PC outlive their line
LAST_WORDS = 2                  # seconds for what an ended program had still said
AGAIN = 30                      # seconds until the second try to put back a volume that a crash left behind
REFUSED = {"nobody": "Nobody is logged in at {pc}, so there is no desktop.",
           "none": "{pc} has no microphone and speaker.", "no_mic": "{pc} has no microphone.",
           "no_speaker": "{pc} has no speaker."}


class Line:
    """The one conversation of this PC: whose it is, since when, and how it is told to end."""

    def __init__(self, device: str, since: int, before: "Line | None"):
        self.device, self.since, self.before = device, since, before
        self.why = ""                   # the agent's own reason to end it
        self.stop, self.over = asyncio.Event(), asyncio.Event()

    def end(self, why: str) -> None:
        self.why = self.why or why
        self.stop.set()


class _Kept:
    """What the area keeps in memory for one agent."""

    def __init__(self):
        self.line: Line | None = None
        self.touched: dict = {}         # device -> when he last tapped "Talk" or touched the app
        self.shut: dict = {}            # device -> until when a line that the app asks for by itself is refused
        self.used: dict = {}            # device -> (mic, speaker, sockets, fixed) of the line since his last tap
        self.parts: asyncio.Task | None = None


_agents: weakref.WeakKeyDictionary = weakref.WeakKeyDictionary()


def _kept(app) -> _Kept:
    return _agents.setdefault(app, _Kept())


# ---- what this PC has

async def _ask_parts() -> bool:
    try:
        rc, out, _ = await programs.run([*PYTHON, str(PROGRAM), "--parts"], timeout=20)
    except VpcError:
        return False
    return rc == 0 and out.strip() == "yes"


def _mute_ends(app) -> None:
    """A line in which the microphone was switched off has ended: for 2 minutes a new one starts like that."""
    if app.state.get("talk_muted") == 0:
        app.state["talk_muted"] = app.clock.now() + MUTED_FOR


async def setup(app) -> None:
    _kept(app).parts = app.spawn(_ask_parts())
    _mute_ends(app)                             # the start of the agent counts as an end
    app.spawn(_put_back(app))                   # after a crash; not waited for, a sound server may take its time


async def _put_back(app) -> None:
    """Until it worked: after a power cut the agent runs before the sound server knows the speaker. Not under a
    conversation, which puts the volume back at its own end."""
    pause = AGAIN
    while app.state.get("talk_before"):
        if not _kept(app).line:
            await devices.put_back(app)
        await app.clock.sleep(pause)
        pause = min(2 * pause, 600)             # a speaker that never comes back must not fill the journal


async def teardown(app) -> None:
    if line := _kept(app).line:
        line.end("")
        await line.over.wait()                  # the volume is back before the agent ends


async def caps(ctx) -> dict:
    asked = _kept(ctx.app).parts
    if asked:
        await asyncio.wait({asked}, timeout=2)
    return {"talk": bool(asked and asked.done() and not asked.cancelled() and asked.result())}


async def _read(ctx, args) -> dict:
    data, line = await devices.read(ctx, args), _kept(ctx.app).line
    return data | {"since": line.since if line else None, "by": line.device if line else None}


# ---- one conversation

def _usable(ctx, data: dict) -> None:
    if not data["ready"]:
        raise VpcError("not_supported", REFUSED[data["why"]].format(pc=ctx.pc))


def _busy(ctx, line: Line) -> VpcError:
    return VpcError("busy", f"The line to {ctx.pc} is in use.", {"since": line.since})


async def open_talk(ctx, args) -> dict:
    _usable(ctx, await devices.read(ctx, {}))
    kept = _kept(ctx.app)
    if kept.line and kept.line.device != ctx.device:
        raise _busy(ctx, kept.line)
    if not args.get("again"):
        kept.touched[ctx.device] = ctx.app.clock.mono()         # his tap on "Talk"
        kept.used.pop(ctx.device, None)                         # what is plugged in now counts
    name = "".join(one for one in args.get("name") or "" if unicodedata.category(one) not in ("Cc", "Cs")).strip()
    if name:
        ctx.app.state["talk_name"] = name
    return {"ticket": ctx.ticket("talk", {"rtc": args["rtc"], "again": bool(args.get("again"))})}


async def _sockets(mic: str, speaker: str) -> tuple:
    """(sockets, fixed) of `devices.look`; nothing is known while the sound server does not answer."""
    try:
        now = await devices.look(mic, speaker)
    except VpcError:
        return (None, None), ()
    return now["sockets"] or (None, None), now["fixed"]


def _starts_muted(app) -> bool:
    """A line that starts switched off stays so until somebody at the PC switches it on, so it counts as one in which
    that was pressed: otherwise a cut line would open the microphone once the first 2 minutes are over."""
    until = app.state.get("talk_muted")
    if until is None:
        return False
    if until == 0 or app.clock.now() < until:
        app.state["talk_muted"] = 0
        return True
    app.state.pop("talk_muted", None)
    return False


async def serve(ctx, ws, params) -> None:
    app, kept = ctx.app, _kept(ctx.app)
    before = kept.line
    if before and before.device != ctx.device:
        raise _busy(ctx, before)
    line = kept.line = Line(ctx.device, int(app.clock.now()), before)      # taken before the first wait
    child = listening = None
    try:
        if before:
            before.end("moved")
            await before.over.wait()            # it is over when its volume is back
        used = kept.used.get(ctx.device) if params["again"] else None
        if params["again"] and kept.shut.get(ctx.device, 0) > app.clock.mono():
            line.end("ended_here")
        elif used and await devices.changed(*used):
            line.end("device")          # changed while the app was away. A USB or Bluetooth one that went is replaced
        else:
            kept.shut.pop(ctx.device, None)
        if not line.why:
            data = await devices.read(ctx, {})  # they may have gone since the ticket
            _usable(ctx, data)
            mic, speaker = data["mic"]["ref"], data["speaker"]["ref"]
            # the same two as before keep what was known of them, and the Talker compares it before its tone
            known = used[2:] if used and used[:2] == (mic, speaker) else await _sockets(mic, speaker)
            env = await ctx.env()
        if not line.why:                        # a newer line may have taken the place meanwhile
            proc = await programs.start([*PYTHON, str(PROGRAM)], env, stdin=asyncio.subprocess.PIPE,
                                        stdout=asyncio.subprocess.PIPE)
            kept.touched.setdefault(ctx.device, app.clock.mono())
            kept.used[ctx.device] = mic, speaker, *known
            child = Talker(ctx, ws, proc, line, mic, speaker, *known, kept.touched)
            listening = app.spawn(child.listen())
            app.spawn(ctx.root.log("talk_open", {}))
            await child.tell({"pc": ctx.pc, "name": app.state.get("talk_name") or ctx.session.device["label"],
                              "mic": child.mic, "speaker": child.speaker, "rtc": params["rtc"],
                              "muted": _starts_muted(app)})
            await _until_the_first_ends(asyncio.wait({listening}), child.forward(), child.guard(), line.stop.wait())
            if listening.done():
                listening.result()              # a program that says odd things is an error of the socket
        if line.why or (listening and listening.done() and not child.why):
            await ws.send_str(json.dumps({"t": "closed", "reason": line.why or "failed"}))
    finally:
        # a task of its own: a lost connection cancels this handler, also here
        await asyncio.shield(app.spawn(_close(ctx, line, child, listening)))


async def _close(ctx, line: Line, child: Talker | None, listening: asyncio.Task | None) -> None:
    """The end of a line: the program, the volume, the 2 minutes, the line of the log and then the free place."""
    app, kept = ctx.app, _kept(ctx.app)
    try:
        if line.before:
            await line.before.over.wait()
        if child:
            alone = listening.done()            # it stopped talking before it was told to end
            await child.end()
            await asyncio.wait({listening}, timeout=LAST_WORDS)
            listening.cancel()
            if line.device in kept.used:        # what was learned of the two since the start counts for the next line
                kept.used[line.device] = child.mic, child.speaker, child.sockets, child.fixed
            why = "ended_here" if child.why == "ended_here" else line.why or child.why or (
                "failed" if alone else "ended")
            if why == "failed":     # what the program itself wrote about it stands in this log too, as `vpc-talk:`
                log.warning("a conversation failed: the sound program %s (exit %s)",
                            "said so" if child.why else "stopped by itself", child.proc.returncode)
            _mute_ends(app)
            if why == "ended_here":
                kept.shut[line.device] = app.clock.mono() + MUTED_FOR
            await devices.put_back(app)
            app.spawn(ctx.root.log("talk_close", {"seconds": round(app.clock.mono() - child.began), "why": why}))
            await child.take_notice_away()
    finally:
        line.before = None
        if kept.line is line:
            kept.line = None
        line.over.set()


HANDLERS = {"talk.open": open_talk, "talk.devices": devices.pick}
TOPICS = {"talk": Topic(1, on_change(_read, 1))}
SOCKETS = {"talk": serve}
