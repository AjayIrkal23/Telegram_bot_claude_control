"""The three files of /etc/vpc that agent and door read, made anew from the list (contracts 27.1), and the rule of
whose page lists both."""
import json
from pathlib import Path

from vpc.common import page

from .. import store

FILE_MODE = 0o644
CHANGES = Path(__file__).resolve().parents[2] / "changes.json"
DESKTOPS = (Path("/usr/share/xsessions"), Path("/usr/share/wayland-sessions"))
PEER = ("root_pub", "name", "system", "bot_id", "wake", "page", "away")     # of an entry, in pcs.json


def page_rule(mine_shared: bool, their_shared: bool, inviter: bool) -> str:
    """Whose page lists both: that of the PC that is his alone, else that of the PC that gave the invitation.
    "mine": it is this one's; "theirs": this PC accepts the other's page beside its own."""
    if mine_shared != their_shared:
        return "theirs" if mine_shared else "mine"
    return "mine" if inviter else "theirs"


def _note_lost(peers, old: dict) -> None:
    """Keeps the name of the PC that listed the others, once it is off the list (27.1). old: pcs.json as it was.
    shortcut: one of the others that is gone for good keeps the sentence; a way to end it, when he asks for one."""
    first = str((old.get("origins") or [""])[0]).removeprefix("https://")
    found = peers.core.store.state["lost"]
    for row in old.get("peers") or ():
        if row["host"] == first and first not in peers.all:
            found = {"name": row["name"], "others": [one["name"] for one in old.get("others") or ()]}
    names = {entry["name"] for entry in peers.all.values()}
    if found and (found["name"] in names or not set(found["others"]) - names):
        found = {}                  # joined again, or there is no other one left to join
    if found != peers.core.store.state["lost"]:
        peers.core.store.edit_quietly("state", lambda state: state.update(lost=found))


def write(peers, bot: str = "") -> None:
    """The page rule anew for every entry, then pcs.json, page.json and the manifest. bot: its new username."""
    core, config, folder = peers.core, peers.config, peers.config.setup
    # An emptied list is saved as a file, a lost one is not there. Then the files of before stay: published as empty,
    # every browser would forget the other PCs (27.1).
    if not peers.path.exists() and _json(folder / "pcs.json", dict).get("peers"):
        return
    ruled = {}
    for host, entry in peers.all.items():
        mine = entry["page"]
        if mine != "none":      # "none": he said that others use that PC; only `alone` ends it
            mine = page_rule(config.shared, entry["shared"], entry.get("inviter", False))
        ruled[host] = {**entry, "page": mine}
    if ruled != peers.all:
        peers.save(ruled)
    _note_lost(peers, _json(folder / "pcs.json", dict))     # before it is written anew

    rows =[{"host": host, **{key: entry[key] for key in PEER if entry.get(key) not in (None, "", False)},
             "shared": entry["shared"]} for host, entry in peers.all.items()]
    me = {"name": config.pc, "host": config.host, "system": "linux", "shared": config.shared, "place": "",
          "desktop": any(path for root in DESKTOPS for path in root.glob("*.desktop"))}
    mine = [{"host": host, **entry} for host, entry in peers.all.items() if entry["page"] == "mine"]
    listing = peers.listing()
    home = None if listing == config.host else listing
    old = _json(folder / "page.json", dict)
    changes = _json(CHANGES, list)
    caa = core.caa if core.caa is not None else old.get("caa") is True
    files = {
        "pcs.json": {"origins": peers.origins(), "peers": rows, "others": peers.others()},
        "page.json": page.page_json(me, mine, str(changes[0]["build"]) if changes else "", changes,
                                    bot or old.get("bot") or "", caa, home),
        "manifest.webmanifest": page.manifest(me, mine, page.pictures()[1], first=home is None)}
    for name, data in files.items():
        store.write(folder / name, (json.dumps(data, indent=1) + "\n").encode(), FILE_MODE)
    core.emit({"event": "pcs"})


def _json(path: Path, kind: type):
    """What the file holds, or an empty one."""
    try:
        found = json.loads(path.read_text("utf-8"))
    except (OSError, ValueError):
        return kind()
    return found if isinstance(found, kind) else kind()
