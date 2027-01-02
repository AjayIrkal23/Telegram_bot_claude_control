"""Which microphone and which loudspeaker a talk with the room uses, and the volume of that loudspeaker (contracts
14.6). Only the loudspeaker's volume and mute are changed, and what was there before is noted first, so that it comes
back. The default devices, the cards, the sockets and the microphone are never touched."""
import asyncio
import logging
import weakref

from .. import env as programs
from ..context import VpcError
from . import sound

log = logging.getLogger("vpc.agent")
QUIETEST = 0.4                          # below this a tone cannot be relied on to be heard
SAME = 0.002                            # the sound server keeps a volume in whole steps, so it reads back nearly so
_turns: weakref.WeakKeyDictionary = weakref.WeakKeyDictionary()     # app -> one change of the volume at a time


# ---- which devices

def real(one) -> bool:
    """A device with a sound card behind it and something plugged in. A socket that cannot tell counts as plugged in."""
    if one.card == sound.NO_CARD or one.name.endswith(".monitor"):
        return False
    port = one.port_active
    return port is None or port.available != sound.pulsectl.PulsePortAvailableEnum.no


def _screen(one) -> bool:
    port = one.port_active
    words = f"{one.name} {one.description} {port.name if port else ''} {port.description if port else ''}".lower()
    return "hdmi" in words or "displayport" in words


def _cards(server, *buses) -> set:
    return {card.index for card in server.card_list() if card.proplist.get("device.bus") in buses}


def choose(server, saved: dict) -> dict:
    """What the sound server has that a person can hear and be heard with, and the pair that would be used now."""
    info = server.server_info()
    usb = _cards(server, "usb")
    mics = [one for one in server.source_list() if real(one)]
    speakers = [one for one in server.sink_list() if real(one)]
    both = {one.card for one in mics} & {one.card for one in speakers}

    def best(listed, default: str, wanted: str | None):
        # his own, then a card with both (USB first), then the default, then any; a screen's loudspeaker last
        return min(listed, default=None, key=lambda one: (
            one.name != wanted, one.card not in both, one.card not in both or one.card not in usb,
            one.name != default, _screen(one)))

    def named(one):
        return {"ref": one.name, "name": one.description} if one else None

    kinds = (("mic", mics, info.default_source_name), ("speaker", speakers, info.default_sink_name))
    found = {kind: named(best(listed, default, saved.get(kind))) for kind, listed, default in kinds}
    auto = {kind: best(listed, default, None) for kind, listed, default in kinds}
    return found | {"auto": {kind: one.description if one else None for kind, one in auto.items()},
                    "mics": [named(one) for one in mics], "speakers": [named(one) for one in speakers],
                    "chosen": {kind: saved.get(kind) for kind, *_ in kinds}}


async def read(ctx, args: dict) -> dict:
    """The data of the topic `talk`, without `since` and `by`."""
    env = await ctx.env()
    saved = ctx.app.state.get("talk") or {}
    try:
        found = await sound.pulse(lambda server: choose(server, saved))
    except VpcError:                # no sound system, or none that answers: the same as no device
        found = {"mic": None, "speaker": None, "auto": {"mic": None, "speaker": None}, "mics": [], "speakers": [],
                 "chosen": {"mic": saved.get("mic"), "speaker": saved.get("speaker")}}
    why = ("nobody" if not (env.get("DISPLAY") or env.get("WAYLAND_DISPLAY"))
           else "none" if not (found["mic"] or found["speaker"])
           else "no_mic" if not found["mic"] else "no_speaker" if not found["speaker"] else None)
    return {"ready": why is None, "why": why} | found


async def pick(ctx, args: dict) -> None:
    saved = ctx.app.state.get("talk") or {}
    wanted = {"mic": args.get("mic"), "speaker": args.get("speaker")}
    found = await sound.pulse(lambda server: choose(server, {}))
    for kind, listed in (("mic", found["mics"]), ("speaker", found["speakers"])):
        ref = wanted[kind]
        if ref and ref != saved.get(kind) and ref not in [one["ref"] for one in listed]:    # saved: unplugged for now
            raise VpcError("not_found", "That sound device is not there any more.")
    ctx.app.state["talk"] = wanted


# ---- the volume of the loudspeaker

async def _in_turn(app, work):
    """Reading, noting and setting are one step, and a caller that is cancelled must not leave it half done."""
    async def alone():
        async with _turns.setdefault(app, asyncio.Lock()):
            return await work()
    return await programs.finished(asyncio.ensure_future(alone()))


def _same(one: list, other: list) -> bool:
    return len(one) == len(other) and all(abs(a - b) < SAME for a, b in zip(one, other))


def _scaled(volumes: list, value: float) -> list:
    top = max(volumes, default=0)
    return [value * one / top for one in volumes] if top else [value] * len(volumes)      # the balance stays


async def _change(app, speaker: str, wanted) -> None:
    """wanted(volumes, mute) -> (volumes, mute). `set` in the note is what was set here: what differs from it later
    was changed by somebody else, and that becomes what has to come back."""
    note = app.state.get("talk_before")
    if note and note["speaker"] != speaker:
        await _restore(app)     # shortcut: one note; a speaker that is unplugged now keeps our volume
        note = None

    def look_at(server):
        one = sound._find(server, "sink", speaker)
        return list(one.volume.values), bool(one.mute)
    volumes, mute = await sound.pulse(look_at)
    new_volumes, new_mute = wanted(volumes, mute)
    there = {"volumes": volumes, "mute": mute}
    note = dict(note or {"speaker": speaker, **there, "set": there})
    done = dict(note["set"])
    if new_volumes != volumes:
        if not _same(volumes, done["volumes"]):
            note["volumes"] = volumes
        done["volumes"] = new_volumes
    if new_mute != mute:
        if mute != done["mute"]:
            note["mute"] = mute
        done["mute"] = new_mute
    app.state["talk_before"] = note | {"set": done}     # before the change: a crash in between loses nothing

    def apply(server):
        one = sound._find(server, "sink", speaker)
        if new_volumes != volumes:
            sound._set_volumes(server, one, new_volumes)
        if new_mute != mute:
            server.mute(one, new_mute)
    await sound.pulse(apply)


async def louder(app, speaker: str) -> None:
    """Before every tone: not muted, and at 40 % or more."""
    def heard(volumes, mute):
        return (volumes if max(volumes, default=0) >= QUIETEST else _scaled(volumes, QUIETEST)), False
    await _in_turn(app, lambda: _change(app, speaker, heard))


async def volume(app, value: float) -> None:
    """The slider of the app. It leaves a mute that was made at the PC."""
    async def work():
        if note := app.state.get("talk_before"):
            new = max(QUIETEST, min(value, 1.0))
            await _change(app, note["speaker"], lambda volumes, mute: (_scaled(volumes, new), mute))
    await _in_turn(app, work)


def _socket(one) -> str | None:
    return one.port_active and one.port_active.name


async def look(mic: str, speaker: str) -> dict:
    """`sockets`: the names of the two that are in use, None as soon as one of the two has nothing plugged in. The sound
    server changes a socket under the device's name, so only this tells of it. `fixed`: those of the two devices that
    are not on USB or Bluetooth, so that nobody takes them away as a whole."""
    def work(server):
        into, out = sound._find(server, "source", mic), sound._find(server, "sink", speaker)
        value = round(min(max(out.volume.values, default=0), 1.0), 3)
        loose = _cards(server, "usb", "bluetooth")
        return {"value": value, "muted": bool(out.mute) or value == 0, "mic_muted": bool(into.mute),
                "sockets": (_socket(into), _socket(out)) if real(into) and real(out) else None,
                "fixed": tuple(one.name for one in (into, out) if one.card not in loose)}
    return await sound.pulse(work)


async def changed(mic: str, speaker: str, sockets: tuple, fixed: tuple) -> bool:
    """Whether what a line used, as `look` told it, is another now: a socket that is another one or has nothing plugged
    in, or a `fixed` device that is gone. No answer of the sound server says nothing."""
    def work(server):
        for listed, name, socket in zip((server.source_list(), server.sink_list()), (mic, speaker), sockets):
            one = next((one for one in listed if one.name == name), None)
            if one is None:
                if name in fixed:
                    return True
            elif not real(one) or socket not in (None, _socket(one)):
                return True
        return False
    try:
        return await sound.pulse(work)
    except VpcError:
        return False


async def _restore(app) -> None:
    note = app.state.get("talk_before")
    if not note:
        return

    def work(server):
        one = sound._find(server, "sink", note["speaker"])
        if _same(list(one.volume.values), note["set"]["volumes"]):
            sound._set_volumes(server, one, note["volumes"])
        if bool(one.mute) == note["set"]["mute"] and bool(one.mute) != note["mute"]:
            server.mute(one, note["mute"])
    try:
        await sound.pulse(work)
    except VpcError as error:       # unplugged, or no sound server yet: the note stays for the next time
        log.info("the volume of the talk is not put back yet (%s)", error.code)
        return
    app.state.pop("talk_before", None)


async def put_back(app) -> None:
    """The volume and the mute as they were, as far as nobody else has changed them since."""
    await _in_turn(app, lambda: _restore(app))
