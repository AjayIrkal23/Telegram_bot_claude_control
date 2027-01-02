#!/usr/bin/python3
"""The windows of an X11 desktop, where no extension is needed (girni): JSON on stdin, JSON on stdout.

    {"op": "list"}                               [{"id","title","app","pid","monitor","focused","minimized"}]
    {"op": "activate"|"minimize"|"close", "id"}  true; false when the desktop did not do it; null when the window is gone

`app` is the desktop id, as our extension gives it, where one fits the window. `pid` comes from the X server, 0 when it
knows none: the window's own `_NET_WM_PID` is whatever the program says, and Force quit ends that process."""
import ctypes
import json
import sys
import time

import gi

gi.require_version("Gdk", "3.0")                # without it gi takes Gdk 4, and Gtk 3 then refuses to load
gi.require_version("GdkX11", "3.0")
gi.require_version("Gtk", "3.0")
gi.require_version("Wnck", "3.0")
from gi.repository import Gdk, GdkX11, Gio, Gtk, Wnck  # noqa: E402

_PID = 1 << 1                                   # XRES_CLIENT_ID_PID_MASK


class _Spec(ctypes.Structure):
    _fields_ = [("client", ctypes.c_ulong), ("mask", ctypes.c_uint)]


class _Value(ctypes.Structure):
    _fields_ = [("spec", _Spec), ("length", ctypes.c_long), ("value", ctypes.c_void_p)]


def _pids(windows: list) -> dict:
    """xid -> the process at the other end of its connection, through XRes, as Mutter itself finds it."""
    x11, xres = ctypes.CDLL("libX11.so.6"), ctypes.CDLL("libXRes.so.1")
    x11.XOpenDisplay.restype = ctypes.c_void_p
    x11.XCloseDisplay.argtypes = [ctypes.c_void_p]
    xres.XResQueryClientIds.argtypes = [ctypes.c_void_p, ctypes.c_long, ctypes.POINTER(_Spec),
                                        ctypes.POINTER(ctypes.c_long), ctypes.POINTER(ctypes.POINTER(_Value))]
    xres.XResGetClientPid.argtypes = [ctypes.POINTER(_Value)]
    xres.XResClientIdsDestroy.argtypes = [ctypes.c_long, ctypes.POINTER(_Value)]
    display = x11.XOpenDisplay(None)
    found = {}
    for window in windows:
        xid, count, values = window.get_xid(), ctypes.c_long(), ctypes.POINTER(_Value)()
        if display and xres.XResQueryClientIds(display, 1, ctypes.byref(_Spec(xid, _PID)), ctypes.byref(count),
                                               ctypes.byref(values)) == 0:
            pids = [xres.XResGetClientPid(ctypes.byref(values[n])) for n in range(count.value)]
            found[xid] = next((pid for pid in pids if pid > 0), 0)
            xres.XResClientIdsDestroy(count, values)
    if display:
        x11.XCloseDisplay(display)
    return found


def _desktop_ids() -> dict:
    """What a window may call itself -> the desktop id. What an entry says of its windows wins over its file name, and a
    program that is shown over a hidden one of the same name."""
    apps = sorted(Gio.AppInfo.get_all(), key=lambda one: one.should_show())
    found = {(one.get_id() or "").removesuffix(".desktop").lower(): one.get_id() for one in apps if one.get_id()}
    for one in apps:
        name = one.get_startup_wm_class() if isinstance(one, Gio.DesktopAppInfo) else None
        if name and one.get_id():
            found[name.lower()] = one.get_id()
    return found


def _app(window, ids: dict) -> str:
    names = [window.get_class_group_name(), window.get_class_instance_name()]
    return next((ids[name.lower()] for name in names if name and name.lower() in ids), names[0] or "")


def _monitor(window) -> int:
    x, y, w, h = window.get_geometry()
    display = Gdk.Display.get_default()
    scale = display.get_monitor(0).get_scale_factor()       # Wnck counts pixels, Gdk points
    found = display.get_monitor_at_point((x + w // 2) // scale, (y + h // 2) // scale)
    return next((n for n in range(display.get_n_monitors()) if display.get_monitor(n) == found), 0)


def _screen():
    Wnck.set_client_type(Wnck.ClientType.PAGER)
    screen = Wnck.Screen.get_default()
    screen.force_update()
    return screen


def _normal(screen) -> list:
    return [w for w in screen.get_windows() if w.get_window_type() == Wnck.WindowType.NORMAL]


def listed(screen) -> list:
    windows = _normal(screen)
    pids, ids = _pids(windows), _desktop_ids()
    return [{"id": w.get_xid(), "title": w.get_name(), "app": _app(w, ids), "pid": pids.get(w.get_xid(), 0),
             "monitor": _monitor(w), "focused": w.is_active(), "minimized": w.is_minimized()} for w in windows]


def _turn(done) -> bool:
    """Turns the main loop, where the request leaves and its answer comes, until `done()` and at most a second."""
    end = time.monotonic() + 1
    while True:
        Gdk.Display.get_default().sync()
        while Gtk.events_pending():
            Gtk.main_iteration_do(False)
        if done() or time.monotonic() > end:
            return done()
        time.sleep(0.02)


def act(screen, what: str, number: int):
    window = next((w for w in _normal(screen) if w.get_xid() == number), None)
    if window is None:
        return None
    stamp = GdkX11.x11_get_server_time(Gdk.get_default_root_window())
    {"activate": lambda: window.activate(stamp), "close": lambda: window.close(stamp),
     "minimize": window.minimize}[what]()
    # Only a request: GNOME ignores it while its overview is open or the screen is locked. A program may rightly refuse
    # to close (unsaved work), so that one is not waited for.
    return _turn({"activate": window.is_active, "minimize": window.is_minimized, "close": lambda: True}[what])


def main() -> None:
    ask = json.load(sys.stdin)
    screen = _screen()
    json.dump(listed(screen) if ask["op"] == "list" else act(screen, ask["op"], ask["id"]), sys.stdout)


if __name__ == "__main__":
    main()
