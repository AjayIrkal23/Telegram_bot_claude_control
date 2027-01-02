"""What plays (MPRIS on the session bus): the topic `media` and `media.do`. No media key is pressed; the player itself
is told. A player is any program: what it says is taken for no more than text and numbers."""
import asyncio
import math
import re

from dbus_fast import Variant

from ..context import VpcError
from . import bus

PREFIX = "org.mpris.MediaPlayer2."
PATH = "/org/mpris/MediaPlayer2"
ROOT, PLAYER = "org.mpris.MediaPlayer2", "org.mpris.MediaPlayer2.Player"
MEMBERS = {"playpause": "PlayPause", "next": "Next", "previous": "Previous", "stop": "Stop"}
ASK = 3                                 # seconds for a player to answer; one that hangs is left out
MOST, LONG = 16, 300                    # players listed, characters of a name or title
LAST = 2**53                            # milliseconds; in microseconds it still fits what the bus carries
TRACK = re.compile(r"(/[A-Za-z0-9_]+)+")
NO_TRACK = f"{PATH}/TrackList/NoTrack"


async def _names(connection) -> list[str]:
    names = (await bus.call(connection, "org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus",
                            "ListNames"))[0]
    return sorted(n for n in names if n.startswith(PREFIX))


def _whole(value) -> int:
    return max(value, 0) if isinstance(value, int) else 0


async def _player(connection, name: str) -> dict:
    player = await bus.properties(connection, name, PATH, PLAYER, ASK)
    root = await bus.properties(connection, name, PATH, ROOT, ASK)
    data = player.get("Metadata")
    data = data if isinstance(data, dict) else {}
    artists = data.get("xesam:artist") or []
    volume, track = player.get("Volume"), data.get("mpris:trackid")
    usable = isinstance(track, str) and TRACK.fullmatch(track) and track != NO_TRACK
    return {"player": name, "name": str(root.get("Identity") or name.removeprefix(PREFIX))[:LONG],
            "status": str(player.get("PlaybackStatus", "Stopped"))[:LONG],
            "title": str(data.get("xesam:title") or "")[:LONG],
            "artist": ", ".join(map(str, artists if isinstance(artists, list) else [artists]))[:LONG],
            "position_ms": _whole(player.get("Position")) // 1000,
            "length_ms": _whole(data.get("mpris:length")) // 1000,
            "volume": volume if isinstance(volume, float) and math.isfinite(volume) else None,
            "can": {"next": bool(player.get("CanGoNext")), "previous": bool(player.get("CanGoPrevious")),
                    "seek": bool(player.get("CanSeek")), "pause": bool(player.get("CanPause"))},
            "track": track if usable else None}


async def read(ctx, args: dict) -> dict:
    connection = await bus.session(ctx)

    async def one(name: str) -> dict | None:
        try:
            return await _player(connection, name)
        except VpcError:
            return None                     # it ended between the list and the question, or does not answer
    found = await asyncio.gather(*(one(name) for name in (await _names(connection))[:MOST]))
    return {"players": [{k: v for k, v in player.items() if k != "track"} for player in found if player]}


async def do(ctx, args: dict) -> None:
    connection = await bus.session(ctx)
    name, op, value = args["player"], args["op"], args.get("value")
    if name not in await _names(connection):
        raise VpcError("not_found", "That player has ended.")

    async def call(member: str, signature: str = "", body: list | None = None) -> None:
        await bus.call(connection, name, PATH, PLAYER, member, signature, body)
    if op in MEMBERS:
        return await call(MEMBERS[op])
    if value is None:
        raise VpcError("bad_args", f"{op} needs a value.")
    if op == "volume":
        return await bus.set_property(connection, name, PATH, PLAYER, "Volume", Variant("d", min(max(value, 0), 1)))
    player = await _player(connection, name)        # seek: value is the place in milliseconds
    target = int(min(max(value, 0), player["length_ms"] or LAST) * 1000)
    if player["track"]:
        return await call("SetPosition", "ox", [player["track"], target])
    await call("Seek", "x", [target - player["position_ms"] * 1000])
