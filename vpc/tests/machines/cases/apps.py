"""The rows of the programs (contracts 10.3, 10.4): an entry of the test's own, `vpc-probe.desktop`, whose window is
the one of probe_window.py. gio, the X server, the portal's permission store and snap say what happened."""
import asyncio
import base64

from vpc.tests.data.desktop.seat import PROBE, close_probe, has, seat
from vpc.tests.machines.case import Case, keep, sh, until
from vpc.tests.machines.cases.overview import SERVER, act, rows
from vpc.tests.machines.machine import USER

APP = "vpc-probe.desktop"
_ENTRY = ("[Desktop Entry]\\nType=Application\\nName=vpc probe\\nStartupWMClass=vpc-probe\\n"
          "Exec=/usr/bin/python3 /tmp/vpc-probe.py /tmp/vpc-probe.log vpc-app\\n")
_STORE = ("busctl --user call org.freedesktop.impl.portal.PermissionStore /org/freedesktop/impl/portal/"
          "PermissionStore org.freedesktop.impl.portal.PermissionStore")
_WINDOWS = ("for w in $(xprop -root _NET_CLIENT_LIST | grep -oE '0x[0-9a-f]+'); do xprop -id $w WM_NAME; done")


async def _installed(world) -> None:
    await world.m.put(PROBE, "/tmp/vpc-probe.py")
    await seat(world, f"mkdir -p ~/.local/share/applications && printf '{_ENTRY}' > ~/.local/share/applications/{APP}")

    async def listed():
        return any(row["id"] == APP for row in await rows(world, "apps"))
    await until("the entry in the list", listed, 30, 1)


async def _away(world) -> None:
    await close_probe(world)
    await seat(world, f"rm -f ~/.local/share/applications/{APP} ~/.config/autostart/{APP}")


async def _icons(world):
    return await act(world, "apps.icons", {"ids": ["org.gnome.Nautilus.desktop", "firefox_firefox.desktop"]})


async def _icons_proof(world, found) -> None:
    kinds = {}
    for name, value in found.items():
        head, _, body = value.partition(",")
        data = base64.b64decode(body)
        kinds[name] = (head, len(data))
        assert data.startswith(b"\x89PNG") or b"<svg" in data[:2000], (name, head, data[:40])
    keep(world, "icons.json", kinds)
    assert len(kinds) == 2, kinds


async def _launch(world):
    await _installed(world)
    await close_probe(world)
    await seat(world, "rm -f /tmp/vpc-probe.log")
    await act(world, "apps.launch", {"id": APP})


async def _launch_proof(world, _) -> None:
    events = await has(world, "the started app", lambda e: e["ev"] == "ready", 30)
    keep(world, "proof.json", events)


async def _open(world):
    await seat(world, "mkdir -p ~/vpc-open-folder")
    await act(world, "apps.open", {"target": "/home/tester/vpc-open-folder"})


async def _open_proof(world, _) -> None:
    async def there():
        said = await seat(world, _WINDOWS)
        return said if "vpc-open-folder" in said else None
    keep(world, "proof.txt", await until("the folder's window", there, 30, 1))


async def _open_back(world) -> None:
    await seat(world, "nautilus -q; rmdir ~/vpc-open-folder; true")


async def _autostart(world):
    await _installed(world)
    said = {}
    for on in (True, False):
        await act(world, "apps.autostart", {"id": APP, "on": on})
        said[str(on)] = await seat(world, f"cat ~/.config/autostart/{APP}")
    return said


async def _autostart_proof(world, said) -> None:
    keep(world, "proof.json", said)
    assert "Hidden=true" not in said["True"] and "Hidden=true" in said["False"], said
    assert "Exec=/usr/bin/python3" in said["False"], said


async def _default(world):
    await _installed(world)
    await act(world, "apps.default", {"type": "text/x-vpc", "id": APP})


async def _default_proof(world, _) -> None:
    said = await seat(world, "LC_ALL=C gio mime text/x-vpc")
    keep(world, "proof.txt", said)
    assert f"Default application for “text/x-vpc”: {APP}" in said or APP in said.splitlines()[0], said


async def _default_back(world) -> None:
    await seat(world, "sed -i '/x-vpc/d' ~/.config/mimeapps.list; true")
    await _away(world)


async def _asked(world) -> None:
    """As a program that asked the portal once."""
    await _installed(world)
    await seat(world, f"{_STORE} SetPermission sbssas background true background vpc-probe 1 yes")


async def _lookup(world) -> str:
    return await seat(world, f"{_STORE} Lookup ss background background")


async def _permissions(world):
    await _asked(world)
    return await act(world, "apps.permissions", {"id": APP})


async def _permissions_proof(world, found) -> None:
    said = await _lookup(world)
    keep(world, "proof.json", {"the app": found, "the store": said})
    assert {"app": "vpc-probe", "table": "background", "id": "background", "allow": True} in found["portal"], found
    assert '"vpc-probe"' in said, said


async def _permission(world):
    await _asked(world)
    await act(world, "apps.permission",
              {"app": "vpc-probe", "table": "background", "id": "background", "allow": False})


async def _permission_proof(world, _) -> None:
    said = await _lookup(world)
    keep(world, "proof.txt", said)
    assert '"vpc-probe" 1 "no"' in said, said


async def _permission_back(world) -> None:
    await seat(world, f"{_STORE} DeletePermission sss background background vpc-probe")
    await _away(world)


async def _connections(world) -> dict:
    """plug -> slot of firefox, content plugs aside."""
    said = await sh(world.m, "snap connections firefox", USER)
    return {words[1].partition(":")[2]: words[2] for words in map(str.split, said.splitlines())
            if len(words) > 2 and words[1].startswith("firefox:") and not words[0].startswith("content")}


async def _snap(world):
    before = await _connections(world)
    plug = next(name for name in ("removable-media", "camera", "audio-record", "home") if before.get(name) != "-"
                and name in before)
    await act(world, "apps.snap_connect", {"snap": "firefox", "plug": plug, "on": False})
    world.cache["plug"] = plug
    return plug


async def _snap_proof(world, plug) -> None:
    now = await _connections(world)
    keep(world, "proof.json", {"plug": plug, "connections": now})
    assert now[plug] == "-", now


async def _snap_back(world) -> None:
    await act(world, "apps.snap_connect", {"snap": "firefox", "plug": world.cache["plug"], "on": True})


async def _running(world, number: int, on: bool, seconds: float) -> None:
    """Waits for the list that the open topic sends by itself."""
    async def look():
        try:
            data = (await world.d.wait("ev", number, seconds=seconds))["data"]
        except asyncio.TimeoutError:
            return None
        row = next((row for row in data["rows"] if row["id"] == APP), None)
        return data if row and row["running"] is on else None
    await until(f"the list by itself, with the probe {'running' if on else 'closed'}", look, seconds, 0.1)


async def _follows(world):
    """The page is open; an app is started and closed at the desktop, with no press in Assist."""
    await _installed(world)
    await close_probe(world)
    answer = await world.d.ask("sub", topic="apps", args={})
    assert answer["ok"], answer
    number = world.d.number
    try:
        first = (await world.d.wait("ev", number, seconds=20))["data"]
        await seat(world, f"setsid -f gio launch ~/.local/share/applications/{APP} >/dev/null 2>&1 </dev/null")
        await _running(world, number, True, 30)
        await close_probe(world)
        await _running(world, number, False, 30)
        return first
    finally:
        await world.d.ws.send_json({"t": "unsub", "id": number})


async def _follows_proof(world, first) -> None:
    keep(world, "proof.json", first)
    assert any(row["id"] == APP and not row["running"] for row in first["rows"]), "the probe was not in the list"


CASES = {
    "apps.icons": Case(_icons, _icons_proof, None, dict(SERVER)),
    "apps.launch": Case(_launch, _launch_proof, _away, dict(SERVER)),
    "apps.open": Case(_open, _open_proof, _open_back, dict(SERVER)),
    "apps.autostart": Case(_autostart, _autostart_proof, _away, dict(SERVER)),
    "apps.default": Case(_default, _default_proof, _default_back, dict(SERVER)),
    "apps.permissions": Case(_permissions, _permissions_proof, _permission_back, dict(SERVER)),
    "apps.permission": Case(_permission, _permission_proof, _permission_back, dict(SERVER)),
    "apps.snap_connect": Case(_snap, _snap_proof, _snap_back, dict(SERVER)),
    "topic.apps": Case(_follows, _follows_proof, _away, dict(SERVER)),
}
