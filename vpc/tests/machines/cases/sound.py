"""The rows of sound and of what plays (contracts 10.3, 10.4): pactl, gsettings, a recording of the output's monitor and
a player of its own on the session bus are the proof."""
import json

from vpc.tests.machines.case import Case, keep, says, sh, until
from vpc.tests.machines.cases.overview import act, one, rows, told, topic
from vpc.tests.machines.machine import USER

_DEFAULT = "pactl get-default-sink"
_NULL = "pactl load-module module-null-sink sink_name=vpc_null >/dev/null"


async def _sink(world) -> str:
    return (await sh(world.m, _DEFAULT, USER)).strip()


async def _nosink(world) -> None:
    await sh(world.m, "pactl unload-module module-null-sink; true", USER)


def on_sink(action: str, args: dict, ask: str, becomes: str, back: str) -> Case:
    async def do(world):
        ref = await _sink(world)
        await act(world, action, {"kind": "sink", "ref": ref} | args)
        return ref

    async def proof(world, ref):
        keep(world, "pactl.txt", await told(world.m, ask.format(ref=ref), becomes, USER))

    async def undo(world):
        await sh(world.m, back.format(ref=await _sink(world)), USER)
    return Case(do, proof, undo)


async def _default(world):
    await sh(world.m, _NULL, USER)
    await act(world, "sound.default", {"kind": "sink", "ref": "vpc_null"})


async def _default_proof(world, _):
    keep(world, "pactl.txt", await told(world.m, _DEFAULT, "^vpc_null", USER))


async def _port(world):
    sinks = await rows(world, "sound", key="sinks")
    sink = next(s for s in sinks if s["ports"])
    other = next((p["ref"] for p in sink["ports"] if p["ref"] != sink["port"]), sink["port"])
    await act(world, "sound.port", {"kind": "sink", "ref": sink["ref"], "port": other})
    return sink, other


async def _port_proof(world, got):
    sink, port = got
    keep(world, "pactl.txt", await told(world.m, "pactl list sinks", f"Active Port: {port}", USER))


async def _profile(world):
    cards = await rows(world, "sound", key="cards")
    card = cards[0]
    other = next(p["ref"] for p in card["profiles"] if p["available"] and p["ref"] not in (card["profile"], "off"))
    await act(world, "sound.profile", {"card": card["ref"], "profile": other})
    world.cache["profile"] = (card["ref"], card["profile"])
    return other


async def _profile_proof(world, profile):
    keep(world, "pactl.txt", await told(world.m, "pactl list cards", f"Active Profile: {profile}", USER))


async def _profile_back(world):
    card, profile = world.cache.pop("profile")
    await sh(world.m, f"pactl set-card-profile {card} {profile}", USER)


async def _move(world):
    await sh(world.m, _NULL, USER)
    await sh(world.m, "setsid -f sh -c 'timeout 60 pacat --raw </dev/zero' >/dev/null 2>&1", USER)

    async def look():
        found = (await topic(world, "sound"))["streams"]
        return found[0] if found else None
    stream = await until("something plays", look, 30, 2)
    await act(world, "sound.move", {"stream": stream["index"], "sink": "vpc_null"})


async def _move_proof(world, _):
    number = (await sh(world.m, "pactl list short sinks | awk '$2==\"vpc_null\"{print $1}'", USER)).strip()
    keep(world, "pactl.txt", await told(world.m, "pactl list short sink-inputs", rf"^\d+\s+{number}\s", USER))


async def _move_back(world):
    await sh(world.m, "pkill -x pacat; true", USER)
    await _nosink(world)


# the peak of each side of what the output played, from the recording of its monitor
_PEAKS = ("python3 -c \"import array; a=array.array('h', open('/tmp/monitor.raw','rb').read()); "
          "print(max(map(abs, a[0::2]), default=0), max(map(abs, a[1::2]), default=0))\"")


async def _test(world):
    ref = await _sink(world)
    await sh(world.m, f"rm -f /tmp/monitor.raw; setsid -f sh -c 'timeout 5 parec -d {ref}.monitor --raw --channels=2 "
                      "--format=s16le >/tmp/monitor.raw' >/dev/null 2>&1; sleep 1", USER)
    await act(world, "sound.test", {"ref": ref, "side": "left"})


async def _test_proof(world, _):
    async def done():
        return (await world.m.run("pgrep -x parec", user=USER))[0] != 0
    await until("the recording ends", done, 30, 1)
    left, right = map(int, (await sh(world.m, _PEAKS, USER)).split())
    keep(world, "peaks.json", {"left": left, "right": right})
    assert left > 1000 and right < left // 10, (left, right)


_OVER = "gsettings get org.gnome.desktop.sound allow-volume-above-100-percent"


async def _overamp(world):
    await act(world, "sound.overamp", {"on": True})


async def _overamp_proof(world, _):
    on = await told(world.m, _OVER, "^true", USER)
    await act(world, "sound.overamp", {"on": False})
    keep(world, "gsettings.txt", f"{on}\n{await told(world.m, _OVER, '^false', USER)}")


async def _topic(world):
    return await topic(world, "sound")


async def _topic_proof(world, found):
    said = await sh(world.m, "pactl list short sinks; pactl get-default-sink", USER)
    keep(world, "proof.json", {"the app": found, "pactl": said})
    default = next(s["ref"] for s in found["sinks"] if s["default"])
    assert said.split()[-1] == default and all(s["ref"] in said for s in found["sinks"])


# --- what plays: a player that only says how it is (MPRIS)

_PLAYER = """
from gi.repository import Gio, GLib
XML = '''<node><interface name="org.mpris.MediaPlayer2"><property name="Identity" type="s" access="read"/></interface>
<interface name="org.mpris.MediaPlayer2.Player"><method name="PlayPause"/>
<property name="PlaybackStatus" type="s" access="read"/><property name="CanPause" type="b" access="read"/>
</interface></node>'''
state = {"PlaybackStatus": "Playing"}
def call(bus, sender, path, interface, method, args, invocation):
    state["PlaybackStatus"] = "Paused" if state["PlaybackStatus"] == "Playing" else "Playing"
    invocation.return_value(None)
def get(bus, sender, path, interface, name):
    if name == "Identity": return GLib.Variant("s", "vpc test player")
    if name == "CanPause": return GLib.Variant("b", True)
    return GLib.Variant("s", state[name])
def there(bus, name):
    for one in Gio.DBusNodeInfo.new_for_xml(XML).interfaces:
        bus.register_object("/org/mpris/MediaPlayer2", one, call, get, None)
Gio.bus_own_name(Gio.BusType.SESSION, "org.mpris.MediaPlayer2.vpctest", 0, there, None, None)
GLib.timeout_add_seconds(120, lambda: loop.quit())
loop = GLib.MainLoop()
loop.run()
"""
_STATUS = ("busctl --user get-property org.mpris.MediaPlayer2.vpctest /org/mpris/MediaPlayer2 "
           "org.mpris.MediaPlayer2.Player PlaybackStatus")


async def _player(world) -> None:
    await sh(world.m, f"cat > /tmp/player.py <<'E'\n{_PLAYER}E\nsetsid -f python3 /tmp/player.py >/tmp/player.log 2>&1",
             USER)
    await told(world.m, _STATUS, "Playing", USER)


async def _no_player(world):
    await sh(world.m, "pkill -f /tmp/player.py; true", USER)


async def _do(world):
    await _player(world)
    found = await one(world, "media", lambda r: r["player"].endswith(".vpctest"), key="players")
    await act(world, "media.do", {"player": found["player"], "op": "playpause"})


async def _do_proof(world, _):
    keep(world, "busctl.txt", await told(world.m, _STATUS, "Paused", USER))


async def _media(world):
    await _player(world)
    return await one(world, "media", lambda r: r["player"].endswith(".vpctest"), key="players")


async def _media_proof(world, row):
    said = await sh(world.m, _STATUS, USER)
    keep(world, "proof.json", {"the app": row, "busctl": said})
    says(said, row["status"])
    assert row["name"] == "vpc test player", json.dumps(row)


CASES = {
    "sound.volume": on_sink("sound.volume", {"value": 0.3}, "pactl get-sink-volume {ref}", r"\b30%",
                            "pactl set-sink-volume {ref} 50%"),
    "sound.mute": on_sink("sound.mute", {"on": True}, "pactl get-sink-mute {ref}", "Mute: yes",
                          "pactl set-sink-mute {ref} 0"),
    "sound.balance": on_sink("sound.balance", {"value": 0.5}, "pactl get-sink-volume {ref}", "balance 0.[45]",
                             "pactl set-sink-volume {ref} 50% 50%"),
    "sound.default": Case(_default, _default_proof, _nosink), "sound.port": Case(_port, _port_proof),
    "sound.profile": Case(_profile, _profile_proof, _profile_back), "sound.move": Case(_move, _move_proof, _move_back),
    "sound.test": Case(_test, _test_proof), "sound.overamp": Case(_overamp, _overamp_proof),
    "topic.sound": Case(_topic, _topic_proof),
    "media.do": Case(_do, _do_proof, _no_player), "topic.media": Case(_media, _media_proof, _no_player),
}
