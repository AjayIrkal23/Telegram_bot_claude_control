"""What plays (MPRIS on the session bus): the topic `media` and `media.do`. No media key is pressed; the player itself
is told."""
from dbus_fast import Variant

from ..context import VpcError
from . import bus

PREFIX = "org.mpris.MediaPlayer2."
PATH = "/org/mpris/MediaPlayer2"
ROOT, PLAYER = "org.mpris.MediaPlayer2", "org.mpris.MediaPlayer2.Player"
MEMBERS = {"playpause": "PlayPause", "next": "Next", "previous": "Previous", "stop": "Stop"}


async def _names(connection) -> list[str]:
    names = (await bus.call(connection, "org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus",
                            "ListNames"))[0]
    return sorted(n for n in names if n.startswith(PREFIX))


async def _player(connection, name: str) -> dict:
    player = await bus.properties(connection, name, PATH, PLAYER)
    root = await bus.properties(connection, name, PATH, ROOT)
    data = player.get("Metadata") or {}
    artists = data.get("xesam:artist") or []
    return {"player": name, "name": root.get("Identity") or name.removeprefix(PREFIX),
            "status": player.get("PlaybackStatus", "Stopped"), "title": str(data.get("xesam:title") or ""),
            "artist": ", ".join(artists if isinstance(artists, list) else [artists]),
            "position_ms": int(player.get("Position", 0)) // 1000,
            "length_ms": int(data.get("mpris:length", 0)) // 1000, "volume": player.get("Volume"),
            "can": {"next": bool(player.get("CanGoNext")), "previous": bool(player.get("CanGoPrevious")),
                    "seek": bool(player.get("CanSeek")), "pause": bool(player.get("CanPause"))},
            "track": data.get("mpris:trackid")}


async def read(ctx, args: dict) -> dict:
    connection = await bus.session(ctx)
    found = []
    for name in await _names(connection):
        try:
            found.append(await _player(connection, name))
        except VpcError:
            continue                        # it ended between the list and the question
    return {"players": [{k: v for k, v in one.items() if k != "track"} for one in found]}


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
    target = int(min(max(value, 0), player["length_ms"] or value) * 1000)
    if player["track"]:
        return await call("SetPosition", "ox", [player["track"], target])
    await call("Seek", "x", [target - player["position_ms"] * 1000])
