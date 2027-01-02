"""Your PCs (contracts 9, 26.7, 27.6): the topic `pcs` and what the bot of this PC asks over ctl. The links are
`app.peers` (agent/peers.py)."""
import asyncio
import hashlib
from pathlib import Path

from ...common.protocol import APP_NAME
from .. import config as settings
from ..context import Topic, VpcError
from ..peerops import bot_of
from ..peers import PeerLinks

STATES = ("ok", "token", "foreign", "webhook")
OPS = ("yours", "bye", "question", "card", "page", "targets", "lock_all")
RELEASE = "/opt/vpc/release"
_sums: dict = {}                        # (path, mtime, size) -> sha256


async def setup(app) -> None:
    app.peers = PeerLinks(app)
    await app.peers.start()


async def teardown(app) -> None:
    if peers := getattr(app, "peers", None):
        await peers.stop()


def _links(app) -> PeerLinks:
    if app.peers is None:                   # the links did not start: the rest of the app goes on
        raise VpcError("not_supported", f"This part of {APP_NAME} does not run on {app.pc}.")
    return app.peers


def _installer(app) -> dict | None:
    """The package of this build, which he takes along to the next PC."""
    for path in sorted(Path(app.config.get("release_dir", RELEASE)).glob("*.deb"), reverse=True):
        found = path.stat()
        key = (str(path), found.st_mtime_ns, found.st_size)
        if key not in _sums:
            digest = hashlib.sha256()
            with path.open("rb") as file:
                while piece := file.read(1 << 20):
                    digest.update(piece)
            _sums[key] = digest.hexdigest()
        return {"path": str(path), "size": found.st_size, "sha256": _sums[key]}
    return None


async def read(ctx, args) -> dict:
    app, links = ctx.app, _links(ctx.app)
    try:
        state = await app.root.call("peer_state") or {}
    except VpcError:
        state = {}
    known, bot, rows = state.get("peers") or {}, links.bot, []
    for peer in links.listed():
        kept, card = known.get(peer.host) or {}, links.cards.get(peer.host) or {}
        theirs, build = bot_of(card, peer), card.get("build") or kept.get("build")
        old = peer.name in bot.get("old", ()) or bool(
            theirs and theirs["state"] == "token" and theirs["id"] == bot.get("id"))
        rows.append({
            "name": peer.name, "host": peer.host, "root_pub": peer.root_pub, "shared": peer.shared,
            "system": peer.system, "since": kept.get("since"), "online": peer.host in links.links, "away": peer.away,
            "heard": kept.get("heard"), "page": peer.page, "claims_alone": kept.get("claims_alone") == "asked",
            "outdated": links.outdated.get(peer.host), **({"build": build} if build else {}), "bot": theirs,
            "old_token": old, "others": [other["name"] for other in kept.get("others") or ()]})
    return {"me": {"name": app.pc, "host": app.config["host"], "shared": app.shared, "system": "linux",
                   "build": str(settings.page(app.config).get("build") or "")},
            "listing": links.listing(), "peers": rows, "invite": state.get("invite"), "joining": state.get("joining"),
            **({"lost": state["lost"]} if state.get("lost") else {}),
            "bot": {"id": bot.get("id"), "username": bot.get("username"), "state": bot.get("state", "none"),
                    **({"webhook": bot["webhook"]} if bot.get("webhook") else {}),
                    "names": bot.get("names", []), "old": bot.get("old", [])},
            "installer": await asyncio.to_thread(_installer, app)}


async def peers(ctx, args: dict) -> dict:
    links = _links(ctx.app)
    listed = {peer.host: peer for peer in links.listed()}
    rows = [{**row, "shared": listed[row["host"]].shared, "page": listed[row["host"]].page,
             "bot_id": (bot_of(links.cards.get(row["host"]) or {}, listed[row["host"]]) or {}).get("id")
             or listed[row["host"]].bot_id}
            for row in links.rows()]
    home = links.listing()
    return {"rows": rows, "home": None if home == ctx.app.config["host"] else home}


async def peer(ctx, args: dict):
    links, name, op, given = _links(ctx.app), args.get("pc"), args.get("op"), args.get("args") or {}
    host = next((one.host for one in links.listed() if one.name == name), None)
    if not host:
        raise VpcError("not_found", "There is no such PC.")
    if op not in OPS or not isinstance(given, dict):
        raise VpcError("bad_args", "That is not asked of another PC.")
    try:
        return await (links.card(host) if op == "card" else links.ask(host, op, given, 5))
    except VpcError as error:
        if op != "lock_all" or error.code != "failed":      # "failed": it answered with a no (Link.request)
            raise
        return {"locked": [], "missed": [name]}             # reached, but not confirmed: the chat tells the two apart (26.6)


async def peer_wait(ctx, args: dict) -> dict | None:
    return await _links(ctx.app).wait()


def _names(value) -> list:
    return [one for one in value[:60] if isinstance(one, str) and len(one) <= 64] if isinstance(value, list) else []


async def bot_state(ctx, args: dict) -> bool:
    """What the bot of this PC says of itself (26.7): for topic `pcs`, the card and, once, the phones."""
    app, links = ctx.app, _links(ctx.app)
    state, number, username = args.get("state"), args.get("id"), args.get("username")
    if state not in STATES:
        raise VpcError("bad_args", "state: not one of the list.")
    told = {"state": state, "id": number if type(number) is int else None,
            "username": username[:64] if isinstance(username, str) else None,
            "names": _names(args.get("names")), "old": _names(args.get("old")),
            "listening": args.get("listening") is True}
    if isinstance(args.get("webhook"), str):
        told["webhook"] = args["webhook"][:200]
    if type(args.get("l")) is int:
        told["l"] = args["l"]
    if isinstance(args.get("hosts"), dict):     # where the bot's list has each PC: no peer takes the name of another (27.4)
        told["hosts"] = args["hosts"]
    before = links.bot.get("state")
    links.bot_state(told)
    if state == "token" and before != "token":
        try:
            await app.root.call("notice", kind="bot", view="pcs", tag="pcs", silent=False,
                                text=f"Telegram no longer takes the token of the bot on {app.pc}. Enter a new one: "
                                     "Your PCs.")
        except VpcError as error:
            app.log.warning("the phones were not told of the token (%s)", error.code)
    return True


TOPICS = {"pcs": Topic(5, read)}
CTL = {"peers": peers, "peer": peer, "peer_wait": peer_wait, "bot_state": bot_state}
