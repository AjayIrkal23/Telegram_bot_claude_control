"""The topic `sound` and the `sound.*` actions, with pulsectl: one way for PipeWire and PulseAudio. pulsectl blocks, so
every look and change runs in a thread on a connection of its own. 1.0 is 100 % of the desktop's slider."""
import asyncio
import re
from concurrent.futures import ThreadPoolExecutor

try:
    import pulsectl
    from pulsectl._pulsectl import LibPulse
    LOST = (pulsectl.PulseError, LibPulse.CallError, OSError)   # the second, no PulseError: it ended between two calls
except OSError:                         # no libpulse on this PC: the other devices go on without it
    pulsectl, LOST = None, ()

from ..context import VpcError
from ..network import commands

WAIT = 10                               # seconds for one look or change; a server that hangs is given up then
_THREADS = ThreadPoolExecutor(2, thread_name_prefix="vpc-sound")        # all that a hung server can ever hold
SOUND = "org.gnome.desktop.sound"
OVERAMP = "allow-volume-above-100-percent"
NO_CARD = 0xFFFFFFFF                    # a dummy or a virtual output belongs to no sound card
TONE_BUFFERS = 50                       # of 20 ms: one second
PAN = {"left": "-1", "right": "1", "both": "0"}


def _open():
    return pulsectl.Pulse("vpc-sound", connect=False)


OPEN = _open                            # a test puts a fake server here


def _with(work):
    with OPEN() as server:
        server.connect()        # with a `timeout` pulsectl waits all of it, connected or not; WAIT bounds the caller
        return work(server)


async def pulse(work, wait: float | None = None):
    if pulsectl is None:
        raise VpcError("not_supported", "This PC has no sound system.")
    done = asyncio.get_running_loop().run_in_executor(_THREADS, _with, work)
    try:
        return await asyncio.wait_for(done, wait or WAIT)
    except asyncio.TimeoutError:
        raise VpcError("timeout", "The sound system does not answer.") from None
    except LOST as error:
        raise VpcError("failed", "The sound system does not answer.") from error


async def overamp(ctx) -> bool:
    env = commands.environment(await ctx.env())
    return (await commands.maybe(ctx, ["gsettings", "get", SOUND, OVERAMP], env=env)).strip() == "true"


def balance(volumes: list[float]) -> float | None:
    """-1 all left, 1 all right, as PulseAudio reckons it; only for two channels."""
    if len(volumes) != 2:
        return None
    left, right = volumes
    if left == right:
        return 0.0
    return round(-1 + right / left if left > right else 1 - left / right, 2)


def _device(server_default: str, o) -> dict:
    volumes = list(o.volume.values)
    gone = pulsectl.PulsePortAvailableEnum.no
    found = {"ref": o.name, "name": o.description, "volume": round(max(volumes, default=0), 3), "mute": bool(o.mute),
             "default": o.name == server_default, "hardware": o.card != NO_CARD,
             "ports": [{"ref": p.name, "name": p.description, "available": p.available != gone} for p in o.port_list],
             "port": o.port_active.name if o.port_active else None}
    if (tilt := balance(volumes)) is not None:
        found["balance"] = tilt
    return found


def _sources(server) -> list:
    return [s for s in server.source_list() if not s.name.endswith(".monitor")]  # what an output plays is no microphone


def _read(server) -> dict:
    info, sinks = server.server_info(), server.sink_list()
    by_index = {s.index: s.name for s in sinks}
    return {
        "server": info.server_name,
        "sinks": [_device(info.default_sink_name, s) for s in sinks],
        "sources": [_device(info.default_source_name, s) for s in _sources(server)],
        "streams":[{"index": i.index, "app": i.proplist.get("application.name") or i.name,
                     "sink": by_index.get(i.sink, ""), "volume": round(max(i.volume.values, default=0), 3),
                     "mute": bool(i.mute)} for i in server.sink_input_list()],
        "cards": [{"ref": c.name, "name": c.proplist.get("device.description") or c.name,
                   "profile": c.profile_active.name,
                   "profiles": [{"ref": p.name, "name": p.description, "available": bool(p.available)}
                                for p in c.profile_list]} for c in server.card_list()],
    }


async def read(ctx, args: dict) -> dict:
    return await pulse(_read) | {"overamp": await overamp(ctx)}


def _find(server, kind: str, ref: str):
    listed = {"sink": server.sink_list, "source": lambda: _sources(server), "stream": server.sink_input_list}[kind]()
    for one in listed:
        if (str(one.index) if kind == "stream" else one.name) == ref:
            return one
    raise VpcError("not_found", "That sound device is not there any more.")


def _set_volumes(server, obj, volumes: list[float]) -> None:
    server.volume_set(obj, pulsectl.PulseVolumeInfo(volumes))


async def volume(ctx, args: dict) -> None:
    value = args["value"]
    if value > 1 and not await overamp(ctx):
        raise VpcError("refused", "Switch on 'Louder than 100 %' first.")

    def work(server):
        obj = _find(server, args["kind"], args["ref"])
        now = list(obj.volume.values)
        top = max(now, default=0)
        _set_volumes(server, obj, [value * one / top for one in now] if top else [value] * len(now))   # balance stays
    await pulse(work)


async def mute(ctx, args: dict) -> None:
    await pulse(lambda server: server.mute(_find(server, args["kind"], args["ref"]), args["on"]))


async def set_balance(ctx, args: dict) -> None:
    def work(server):
        obj = _find(server, args["kind"], args["ref"])
        now = list(obj.volume.values)
        if len(now) != 2:
            raise VpcError("not_supported", "This device has no left and right.")
        top, tilt = max(now), args["value"]
        _set_volumes(server, obj, [top * (1 - max(tilt, 0)), top * (1 + min(tilt, 0))])
    await pulse(work)


async def default(ctx, args: dict) -> None:
    def work(server):
        obj = _find(server, args["kind"], args["ref"])
        server.default_set(obj)
        if args["kind"] == "sink":              # what plays now follows, as in the desktop's settings
            for stream in server.sink_input_list():
                try:
                    server.sink_input_move(stream.index, obj.index)
                except pulsectl.PulseError:
                    pass                        # a program may not let its stream be moved
    await pulse(work)


async def port(ctx, args: dict) -> None:
    def work(server):
        obj = _find(server, args["kind"], args["ref"])
        if args["port"] not in [p.name for p in obj.port_list]:
            raise VpcError("not_found", "This device has no such socket.")
        server.port_set(obj, args["port"])
    await pulse(work)


async def profile(ctx, args: dict) -> None:
    def work(server):
        card = next((c for c in server.card_list() if c.name == args["card"]), None)
        if not card or args["profile"] not in [p.name for p in card.profile_list]:
            raise VpcError("not_found", "That sound card or profile is not there any more.")
        server.card_profile_set(card, args["profile"])
    await pulse(work)


async def move(ctx, args: dict) -> None:
    def work(server):
        stream = _find(server, "stream", str(args["stream"]))
        server.sink_input_move(stream.index, _find(server, "sink", args["sink"]).index)
    await pulse(work)


async def test(ctx, args: dict) -> None:
    """A tone of one second on one side of one output; the name comes from a fresh list, so it cannot fall back."""
    sink = await pulse(lambda server: _find(server, "sink", args["ref"]).name)
    if not re.fullmatch(r"[A-Za-z0-9_.:+-]+", sink):     # gst-launch reads its arguments as one pipeline text
        raise VpcError("not_supported", "No test tone can be sent to an output with such a name.")
    argv = ["gst-launch-1.0", "-q", "audiotestsrc", f"num-buffers={TONE_BUFFERS}", "samplesperbuffer=960", "freq=440",
            "volume=0.2", "!", "audio/x-raw,rate=48000,channels=1", "!", "audiopanorama",
            f"panorama={PAN[args['side']]}", "!", "audio/x-raw,channels=2", "!", "pulsesink", f"device={sink}"]
    await commands.out(ctx, argv, timeout=10, env=commands.environment(await ctx.env()))


async def set_overamp(ctx, args: dict) -> None:
    env = commands.environment(await ctx.env())
    value = "true" if args["on"] else "false"
    await commands.out(ctx, ["gsettings", "set", SOUND, OVERAMP, value], env=env)
    # gsettings ends well and says nothing when the store of the desktop took nothing: a full disk, a lost bus
    if (await commands.out(ctx, ["gsettings", "get", SOUND, OVERAMP], env=env)).strip() != value:
        raise VpcError("failed", "The desktop did not keep this setting.")
    if args["on"]:
        return

    def work(server):                       # nothing stays louder than the slider can show
        for device in [*server.sink_list(), *_sources(server), *server.sink_input_list()]:
            now = list(device.volume.values)
            if max(now, default=0) > 1:
                _set_volumes(server, device, [one / max(now) for one in now])
    await pulse(work)


async def has_output() -> bool:
    # 2 s: `caps` has 3 s for the whole area, and Bluetooth and the camera must not be lost with the sound
    return await pulse(lambda server: any(sink.card != NO_CARD for sink in server.sink_list()), wait=2)
