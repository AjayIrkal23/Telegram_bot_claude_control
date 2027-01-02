"""For cases/settings.py: how a page writes a row, and the rows that the general way does not fit. The language, and the
families made while the code runs (cases/__init__.py sends them all through settings.set, also a colour row that has an
action of its own, and needs a program that has already sent a notification)."""
import json
import re

from vpc.agent.desktop.rows_system import MIME
from vpc.tests.data.desktop.seat import seat
from vpc.tests.data.desktop.settings_values import other, says
from vpc.tests.machines.case import Case, keep, until
from vpc.tests.machines.cases.overview import SERVER, act
from vpc.tests.machines.machine import USER

_GERMAN = "mkdir -p /usr/share/locale-langpack/de && locale-gen de_DE.UTF-8"
_LANGUAGE = ("busctl --system call org.freedesktop.Accounts /org/freedesktop/Accounts/User$(id -u {0}) "
             "org.freedesktop.Accounts.User SetLanguage s '{1}'")
_CHILDREN = "org.gnome.desktop.notifications application-children"
_APP = ("gsettings get org.gnome.desktop.notifications.application:"
        "/org/gnome/desktop/notifications/application/vpc-test/ enable")
_COLOURS = "colormgr get-devices | grep '{0}'"      # the rest of the list moves by itself
_PROGRAM = ("[Desktop Entry]\\nType=Application\\nName=vpc {0}\\nExec=true %%U\\nMimeType=x-scheme-handler/http;"
            "x-scheme-handler/https;text/html;x-scheme-handler/mailto;text/calendar;audio/mpeg;audio/flac;audio/ogg;"
            "audio/x-wav;audio/mp4;video/mp4;video/x-matroska;video/webm;video/x-msvideo;video/quicktime;image/jpeg;"
            "image/png;image/gif;image/webp;image/tiff;\\n")


def two_programs(kind: str) -> str:
    """Two programs of the test for this kind, the second one the default. With one alone there is nothing to choose;
    a default that he does not see (Ubuntu's `firefox.desktop` stand-in) could not be chosen again."""
    folder = "~/.local/share/applications"
    made = " && ".join(f"printf '{_PROGRAM.format(one)}' > {folder}/vpc-{one}.desktop" for one in ("default", "other"))
    chosen = " && ".join(f"gio mime {mime} vpc-other.desktop" for mime in MIME[kind])
    return f"mkdir -p {folder} && {made} && update-desktop-database {folder} && {chosen}"


async def view(world, panel: str, row_id) -> dict | None:
    """`row_id`: the id, or what says of an id that it is the one."""
    wanted = row_id if callable(row_id) else row_id.__eq__
    found = await world.d.act("settings.list", {"panel": panel})
    return next((one for one in found if wanted(one["id"])), None)


async def send(world, row: dict, value) -> dict | None:
    """As the page does: a row with an action of its own takes that, every other one `settings.set`."""
    named = row.get("act")
    if named:
        return await act(world, named["id"], named.get("args", {}) | {named["arg"]: value})
    return await act(world, "settings.set", {"id": row["id"], "value": json.dumps(value)})


def language_case(row) -> Case:
    """Ubuntu takes only a language that has translations, and makes another one of any other without a word: the test
    machine has English alone, so German is made first."""
    async def do(world):
        rc, _, error = await world.m.run(_GERMAN, user="root", timeout=200)
        assert rc == 0, error
        world.cache[row.id] = (await seat(world, says(row))).split('"')[1]
        await act(world, "settings.set", {"id": row.id, "value": '"de_DE.utf8"'})

        async def german():
            said = await seat(world, says(row))
            return 's "de_DE"' in said and (await view(world, row.panel, row.id))["value"] == "de_DE.utf8"
        await until("German is the language of the account", german, 30, 1)
        return {"before": world.cache[row.id], "after": "de_DE"}

    async def proof(world, found):
        keep(world, "proof.json", found)

    async def undo(world):
        if row.id in world.cache:
            await world.m.run(_LANGUAGE.format(USER, world.cache.pop(row.id)), user="root")
    return Case(do, proof, undo, dict(SERVER))


def _made_case(panel: str, wanted, system: str, first: str = "true", last: str = "true") -> Case:
    """A row of a family: `wanted(id)` says which, `system` asks without the app, `first` and `last` are run around."""
    async def do(world):
        await seat(world, first)
        row = await view(world, panel, wanted)
        was, value = await seat(world, system), other(row)
        world.cache[system] = (row, was)
        await send(world, row, value)

        async def moved():
            return await seat(world, system) != was and (await view(world, panel, row["id"]))["value"] == value
        await until(f"{row['id']} = {value!r} in the system and the app", moved, 30, 1)
        return {"id": row["id"], "sent": value}

    async def proof(world, found):
        keep(world, "proof.json", found)

    async def undo(world):
        if system not in world.cache:
            return
        row, was = world.cache.pop(system)
        await send(world, row, row["value"])

        async def back():
            now = await seat(world, system)
            keep(world, "undo.json", {"before": was, "now": now})
            return now == was
        await until(f"the system as before after {row['id']}", back, 30, 1)
        await seat(world, last)
    return Case(do, proof, undo, dict(SERVER))


MADE = {
    "setting.app.<child>.*": _made_case("notifications", "app.vpc-test.enable".__eq__, _APP,
                                        f"gsettings set {_CHILDREN} \"['vpc-test']\"", f"gsettings reset {_CHILDREN}"),
    "setting.color.<n>": _made_case("color", re.compile(r"color\.\d+").fullmatch, _COLOURS.format("Profile 1:")),
    "setting.color.<n>.on": _made_case("color", re.compile(r"color\.\d+\.on").fullmatch, _COLOURS.format("Enabled:")),
}
