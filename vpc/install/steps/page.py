"""/etc/vpc/{pcs.json,page.json,manifest.webmanifest}: made anew by each run (27.1), from the peers that vpc-root
keeps (`facts.peers` is its peers.json, which only the root part can read)."""
import json

from ..do import Do
from .want import put

PEER = ("root_pub", "name", "system", "shared", "bot_id", "wake", "page", "away")


def _peers(facts: dict) -> list[dict]:
    return [{"host": host, **entry} for host, entry in (facts.get("peers") or {}).items()]


def contents(w, facts: dict, release) -> dict:
    """path -> text."""
    from vpc.common import page     # as late as this: the root part imports the plan before it knows where vpc/ lies

    peers = _peers(facts)
    # as vpc-root: never the page of a shared PC on a PC that only he uses, whatever a stale entry says
    theirs = [p for p in peers if p.get("page") == "theirs" and (w.shared or not p.get("shared"))]
    mine = [p for p in peers if p.get("page") == "mine"]
    origins = [f"https://{p['host']}" for p in theirs] + [f"https://{w.host}"]
    known = {p["host"] for p in peers}
    others = [o for p in theirs for o in p.get("others") or () if o.get("host") not in known | {w.host}]
    pcs = {"origins": origins,
           "peers": [{"host": p["host"], **{k: p[k] for k in PEER if p.get(k) not in (None, False)},
                      "shared": bool(p.get("shared"))} for p in peers],
           "others": others}
    me = {"name": w.name, "host": w.host, "system": "linux", "shared": w.shared, "place": ""}
    told = facts.get("answers") or {}
    shots = sorted(rel.rsplit("/", 1)[1].removesuffix(".png") for rel in release.files
                   if rel.startswith("web/icons/shots/"))
    # a change that copies no files keeps the installed version, also when a newer program runs it
    build = release.build if w.copies else (facts.get("installed") or {}).get("build") or release.build
    shown = page.page_json(me, mine, build, release.changes, w.bot_username,
                           bool(told.get("caa")), theirs[0]["host"] if theirs else None)
    return {name: json.dumps(data, indent=1) + "\n" for name, data in (
        ("/etc/vpc/pcs.json", pcs), ("/etc/vpc/page.json", shown),
        ("/etc/vpc/manifest.webmanifest", page.manifest(me, mine, shots, first=not theirs)))}


def page_files(w, facts: dict, release) -> list[Do]:
    return [Do(f"Writing {path}", root=True, write=(path, 0o644, text), back=put(path))
            for path, text in contents(w, facts, release).items()]
