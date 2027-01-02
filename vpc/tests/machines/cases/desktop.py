"""The rows of the windows, the clipboard, notifications, colour profiles and Face Guard (contracts 10.3, 10.4): the X
server, the session's bus, GTK and colormgr say what happened. The window is the one of probe_window.py, as a window of
the X server also on Wayland (XWayland), so that a way that is not the app's says its state."""
import asyncio
import re

from vpc.tests.data.desktop.seat import LOG, PROBE, close_probe, has, seat
from vpc.tests.data.screen.machine_aspects import hold, pasted
from vpc.tests.machines.case import Case, keep, until
from vpc.tests.machines.cases.overview import SERVER, act, one, rows, topic

TITLE = "vpc probe"
_GONE = "pgrep -f '[v]pc-probe.py' || echo gone"
_XID = ("for w in $(xprop -root _NET_CLIENT_LIST | grep -oE '0x[0-9a-f]+'); do xprop -id $w WM_NAME | "
        f"grep -qF '\"{TITLE}\"' && echo $w; done; true")
# `app` is the desktop id where one fits the window; GNOME on Wayland calls a window without an entry `window:5`
_ENTRY = "~/.local/share/applications/vpc-probe.desktop"
_WRITE_ENTRY = ("mkdir -p ~/.local/share/applications; printf '[Desktop Entry]\\nType=Application\\nName=vpc probe\\n"
                f"Exec=/bin/true\\nStartupWMClass=vpc-probe\\n' >{_ENTRY}")
_MONITOR = ("setsid -f sh -c \"timeout 40 busctl --user monitor --json=short --match "
            "\\\"type='method_call',member='Notify'\\\" >/tmp/vpc-notify.log\" >/dev/null 2>&1 </dev/null; sleep 1")


def never(why: str) -> Case:
    async def nothing(*_):
        return None
    return Case(nothing, nothing, not_here={"all": why})


def _wayland(world) -> bool:
    return world.m.column.endswith("-wayland")


async def _window(world) -> int:
    await close_probe(world)
    if _wayland(world):
        await seat(world, _WRITE_ENTRY)
    await world.m.put(PROBE, "/tmp/vpc-probe.py")
    await seat(world, f"rm -f {LOG}; GDK_BACKEND=x11 setsid -f /usr/bin/python3 /tmp/vpc-probe.py {LOG} '{TITLE}' "
                      ">/tmp/vpc-probe.out 2>&1 </dev/null")
    await has(world, "the probe window", lambda event: event["ev"] == "ready", 30)
    # GNOME reads a new entry some 5 s after it was written; a window of a program it does not know yet is "window:N"
    named = await one(world, "windows", lambda row: row["title"] == TITLE and not row["app"].startswith("window:"))
    return named["id"]


async def _xid(world, ident: int) -> str:
    """The X server's number of the probe window. On X11 it is the app's id too; on Wayland the app has Mutter's."""
    found = (await seat(world, _XID)).split()
    assert len(found) == 1, f"the X server has {found} called {TITLE}"
    assert _wayland(world) or int(found[0], 16) == ident, (found, ident)
    return found[0]


async def _state(world, xid: str) -> str:
    return await seat(world, f"xprop -id {xid} _NET_WM_STATE; xprop -root _NET_ACTIVE_WINDOW")


async def _away(world) -> None:
    await close_probe(world)
    if _wayland(world):
        await seat(world, f"rm -f {_ENTRY}")


async def _windows_topic(world):
    ident = await _window(world)
    return ident, await rows(world, "windows")


async def _windows_topic_proof(world, found) -> None:
    ident, listed = found
    said = await seat(world, f"xprop -id {await _xid(world, ident)} WM_NAME WM_CLASS")
    keep(world, "proof.json", {"the app": listed, "xprop": said})
    mine = next(row for row in listed if row["id"] == ident)
    app = "vpc-probe.desktop" if _wayland(world) else "vpc-probe"
    assert f'"{TITLE}"' in said and '"vpc-probe"' in said, said
    assert mine["app"] == app and not mine["minimized"] and mine["pid"] > 0, mine


async def _minimize(world):
    ident = await _window(world)
    await act(world, "windows.minimize", {"id": ident})
    return ident


async def _minimize_proof(world, ident) -> None:
    said = await _state(world, await _xid(world, ident))
    keep(world, "proof.json", said)
    assert "_NET_WM_STATE_HIDDEN" in said, said


async def _activate(world):
    ident = await _minimize(world)
    await act(world, "windows.activate", {"id": ident})
    return ident


async def _activate_proof(world, ident) -> None:
    xid = await _xid(world, ident)
    said = await _state(world, xid)
    keep(world, "proof.json", said)
    assert "_NET_WM_STATE_HIDDEN" not in said and f"# {xid}" in said, said


async def _end(world, action: str):
    ident = await _window(world)
    await act(world, action, {"id": ident})
    return ident


async def _ended_proof(world, ident) -> None:
    async def gone():
        return (await seat(world, _GONE)).strip() == "gone"
    await until("the window's program ends", gone, 20, 1)
    listed = await rows(world, "windows")
    keep(world, "proof.json", listed)
    assert all(row["id"] != ident for row in listed), listed


async def _close(world):
    return await _end(world, "windows.close")


async def _force(world):
    return await _end(world, "windows.force_quit")


async def _clip_set(world):
    text = "from the phone ß ₹ ಡ\nsecond line"
    await act(world, "clip.set", {"text": text})
    return text


async def _clip_set_proof(world, text) -> None:
    said = await pasted(world)
    keep(world, "proof.json", {"sent": text, "the desktop pastes": said})
    assert said == text, repr(said)


async def _clip_get(world):
    await hold(world, "copied ß ₹ ಡ")
    return await act(world, "clip.get")


async def _clip_get_proof(world, found) -> None:
    keep(world, "proof.json", found)
    assert found["text"] == "copied ß ₹ ಡ", found


async def _clip_back(world) -> None:
    await seat(world, "pkill -f '[v]pc-hold'; true")


async def _notify(world):
    await seat(world, _MONITOR)
    await act(world, "notify.send", {"title": "vpc title ß", "text": "a <b>& b</b> \\n end"})


async def _notify_proof(world, _) -> None:
    async def there():
        said = await seat(world, "cat /tmp/vpc-notify.log")
        return said if "vpc title ß" in said else None
    said = await until("the notification on the bus", there, 20, 1)
    keep(world, "proof.txt", said)
    assert "&lt;b&gt;" in said, said                # what GNOME reads as markup is shown as typed


async def _forward(world):
    before = len(world.s.telegram.asked)
    await act(world, "notify.forward", {"on": True})
    await asyncio.sleep(3)                          # the monitor starts
    await seat(world, "notify-send -a 'vpc other app' 'vpc forwarded' 'to the chat'")
    return before


async def _forward_proof(world, before) -> None:
    async def told():
        return next((args for _, method, args in world.s.telegram.asked[before:]
                     if method == "sendmessage" and "vpc forwarded" in args.get("text", "")), None)
    said = await until("the message in the chat", told, 30, 1)
    keep(world, "proof.json", said)
    assert "vpc other app" in said["text"] and "to the chat" in said["text"], said


async def _forward_back(world) -> None:
    await act(world, "notify.forward", {"on": False})


async def _enabled(world) -> tuple[str, str]:
    """(object path, Enabled) of the first colour device."""
    said = await seat(world, "LC_ALL=C.UTF-8 colormgr get-devices")
    path = re.search(r"Object Path:\s+(\S+)", said).group(1)
    return path, re.search(r"Enabled:\s+(\S+)", said).group(1)


async def _color(world):
    path, before = await _enabled(world)
    await act(world, "color.set", {"device": path, "enabled": before != "Yes"})
    return path, before


async def _color_proof(world, found) -> None:
    path, before = found
    now = await _enabled(world)
    keep(world, "proof.json", {"device": path, "before": before, "after": now[1]})
    assert now == (path, "No" if before == "Yes" else "Yes"), now


async def _color_back(world) -> None:
    path, enabled = await _enabled(world)
    if enabled != "Yes":
        await act(world, "color.set", {"device": path, "enabled": True})


_NO_GUARD = "Face Guard needs its camera, and a test machine has none"
CASES = {
    "topic.windows": Case(_windows_topic, _windows_topic_proof, _away, dict(SERVER)),
    "windows.minimize": Case(_minimize, _minimize_proof, _away, dict(SERVER)),
    "windows.activate": Case(_activate, _activate_proof, _away, dict(SERVER)),
    "windows.close": Case(_close, _ended_proof, _away, dict(SERVER)),
    "windows.force_quit": Case(_force, _ended_proof, _away, dict(SERVER)),
    "clip.set": Case(_clip_set, _clip_set_proof, None, dict(SERVER)),
    "clip.get": Case(_clip_get, _clip_get_proof, _clip_back, dict(SERVER)),
    "notify.send": Case(_notify, _notify_proof, None, dict(SERVER)),
    "notify.forward": Case(_forward, _forward_proof, _forward_back, dict(SERVER)),
    "color.set": Case(_color, _color_proof, _color_back, dict(SERVER)),
    "guard.lock": never(_NO_GUARD),
    "guard.unlock": never(_NO_GUARD),
    "topic.guard": never(_NO_GUARD),
}
