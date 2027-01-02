"""What an installed PC makes of its own list of PCs (contracts 20.1, 27.1): the page file, the manifest and the
look of a PC. The build makes the same manifests of vpc/pcs.json for the tests (web/scripts/manifests.mjs)."""
from pathlib import Path
from urllib.parse import quote

TERMINALS = {"linux": "Terminal", "windows": "PowerShell"}
SHOTS = (("phone-home", "780x1688", "narrow"), ("phone-terminal", "780x1688", "narrow"),
         ("wide-home", "1440x900", "wide"))
ENTRY = ("name", "host", "system", "shared")


def look(name: str, shared: bool) -> dict:
    letter = next((sign for sign in name if sign.isalnum()), "?").upper()
    return {"letter": letter, "shape": "square" if shared else "circle"}


def pictures() -> tuple[Path, list[str]]:
    """The folder of the app's pictures, installed or in the repository, and the names of the pictures of the app."""
    above = Path(__file__).resolve().parents
    places = (above[2] / "web/icons", above[1] / "web/dist/icons", above[1] / "web/public/icons")
    folder = next((place for place in places if (place / "icon-192.png").is_file()), places[0])
    return folder, sorted(path.stem for path in (folder / "shots").glob("*.png"))


def page_json(me: dict, peers: list[dict], build: str, changes: list, bot: str, caa: bool, home: str | None) -> dict:
    entries = [{**{key: one[key] for key in ENTRY}, **look(one["name"], one["shared"]), "place": one.get("place") or ""}
               for one in (me, *peers)]
    return {"pc": me["name"], "build": build, "bot": bot, "caa": caa, "home": home, "pcs": entries,
            "changes": changes[:10]}


def manifest(me: dict, others: list[dict], shots: list[str], first: bool | None = None) -> dict:
    """`first`: this PC's page is the one that lists all PCs. Who does not say: it lists others, or it is his alone."""
    if first is None:
        first = bool(others) or not me["shared"]
    have = {path.name for path in pictures()[0].glob("*-192.png")}

    def shortcut(name: str, pc: str, icon: str, view: str = "") -> dict:
        extra = {"short_name": name} if view else {}
        return {"name": f"{name} of {pc}" if view else name, **extra,
                "url": f"/?pc={quote(pc, safe='')}" + (f"&view={view}" if view else ""), "icons": [_picture(f"{icon}-192", 192)]}

    terminal = TERMINALS.get(me["system"], "Terminal")
    # Chrome on Android shows three: the PC whose page opens anyway comes last. A PC without a desktop has no screen.
    shortcuts = [] if me.get("desktop") is False else [shortcut("Screen", me["name"], "screen", "screen")]
    shortcuts.append(shortcut(terminal, me["name"], "terminal", "terminal"))
    for one in (*(others if first else ()), me):
        icon = one["name"] if f"{one['name']}-192.png" in have else "icon"
        shortcuts.append(shortcut(one["name"], one["name"], icon))

    known = len(others) + 1 if first else 2
    labels = {"phone-home": "Both PCs" if known == 2 else "Your PCs",
              "phone-terminal": "A terminal" if terminal == "Terminal" else terminal, "wide-home": "On a computer"}
    return {
        "id": "/", "name": "Docketrun Assist" if first else f"Docketrun Assist {me['name']}",
        "short_name": "Assist" if first else f"Assist {me['name']}",
        "description": "Your PCs: screen, terminal, files and settings.", "lang": "en", "start_url": "/",
        "scope": "/", "display": "standalone", "background_color": "#17181a", "theme_color": "#17181a",
        "categories": ["utilities"], "launch_handler": {"client_mode": ["focus-existing", "auto"]},
        "share_target": {"action": "/share", "method": "POST", "enctype": "multipart/form-data",
                         "params": {"title": "title", "text": "text", "url": "url",
                                    "files": [{"name": "files", "accept": ["*/*"]}]}},
        "icons": [_picture("icon-192", 192), _picture("icon-512", 512),
                  {**_picture("maskable-512", 512), "purpose": "maskable"}],
        "shortcuts": shortcuts,
        "screenshots": [{"src": f"/icons/shots/{name}.png", "sizes": size, "type": "image/png", "form_factor": form,
                         "label": labels[name]} for name, size, form in SHOTS if name in shots],
    }


def _picture(name: str, size: int) -> dict:
    return {"src": f"/icons/{name}.png", "sizes": f"{size}x{size}", "type": "image/png"}
