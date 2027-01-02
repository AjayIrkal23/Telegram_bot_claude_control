"""The GNOME extension (install.md 1, step 8): only on Wayland, and the one that names this version of GNOME."""
import json

from ..do import Do
from .want import emptied, put, want

NAME = "virtual-pc@docketrun"


def folder(release, gnome: str) -> str:
    """The folder of the release whose metadata names this GNOME, or ""."""
    major = str(gnome or "").split(".")[0]
    for name in ("gnome-42", "gnome-46"):
        path = release.path(f"vpc/extension/{name}/metadata.json")
        if path.is_file() and major in json.loads(path.read_text("utf-8")).get("shell-version", []):
            return name
    return ""


def do(answers: dict, facts: dict, release) -> list[Do]:
    w = want(answers, facts, release)
    if not w.app or facts.get("desktop") != "gnome" or facts.get("session") != "wayland":
        return []
    found = folder(release, facts.get("gnome"))
    if not found:
        return []
    to = f"{w.home}/.local/share/gnome-shell/extensions/{NAME}"
    back = (Do("Removing the extension again", call="extension", args={"name": NAME, "on": False}),) \
        if w.kind == "new" else put(to, False, tree=True)
    back += emptied(w.home, facts.get("folders_missing") or [], ".local/share")
    return [Do("Adding the GNOME extension", call="extension",
               args={"name": NAME, "on": True, "from": f"/opt/vpc/vpc/extension/{found}"}, back=back)]
