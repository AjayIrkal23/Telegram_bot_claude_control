"""The PCs of a stack, from `pcs.json` in the form of /etc/vpc (never vpc/pcs.json), and what each of them holds of the
list (contracts 27.1): the listing PC's page shows all, every other PC accepts that page and shows only itself."""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ALL = json.loads((HERE / "pcs.json").read_text())["peers"]


def chosen(names) -> list[dict]:
    by_name = {entry["name"]: entry for entry in ALL}
    return [by_name[name] for name in names]


def listing(entries: list[dict]) -> str:
    """The first that is his alone, else the first."""
    return next((entry for entry in entries if not entry["shared"]), entries[0])["name"]


def origins(entries: list[dict], me: str) -> list[str]:
    """The pages that `me` accepts, its own one last."""
    hosts = {entry["name"]: entry["host"] for entry in entries}
    return list(dict.fromkeys(f"https://{hosts[name]}" for name in (listing(entries), me)))


def page(entries: list[dict], me: str) -> list[dict]:
    """The `pcs` of `me`'s config.json: the own one first."""
    seen = entries if me == listing(entries) else [entry for entry in entries if entry["name"] == me]
    return [{key: value for key, value in entry.items() if key != "wake"}
            for entry in sorted(seen, key=lambda entry: entry["name"] != me)]


def etc(entries: list[dict], me: str, root_pubs: dict[str, str]) -> dict:
    """`me`'s /etc/vpc/pcs.json. A peer of the listing PC is every other; a peer of another is the listing PC alone."""
    first = listing(entries)
    rest = [entry for entry in entries if entry["name"] != me]
    peers = [entry | {"root_pub": root_pubs.get(entry["name"], ""), "page": "mine" if me == first else "theirs"}
             for entry in rest if first in (me, entry["name"])]
    named = [peer["name"] for peer in peers]
    others = [{key: entry[key] for key in ("name", "host", "system", "shared")}
              for entry in rest if entry["name"] not in named]
    return {"origins": origins(entries, me), "peers": peers, "others": others}


def seed(entries: list[dict], me: str, root_pubs: dict[str, str], now: float) -> dict:
    """`me`'s peers.json of vpc-root as after a real joining (root/auth/peers.py `add`), by host."""
    first = listing(entries)
    return {peer["host"]: {
        **{key: peer[key] for key in ("name", "system", "shared", "letter", "shape", "place", "root_pub", "page", "wake")
           if key in peer}, "inviter": me == first, "since": now, "away": False, "claims_alone": None,
        "heard": int(now), "build": "", "others": []} for peer in etc(entries, me, root_pubs)["peers"]}
