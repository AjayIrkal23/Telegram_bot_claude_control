#!/usr/bin/python3
"""The windows of an X11 desktop, where no extension is needed (girni): JSON on stdin, JSON on stdout.

    {"op": "list"}                               [{"id","title","app","pid","monitor","focused","minimized"}]
    {"op": "activate"|"minimize"|"close", "id"}  true, or null when that window is gone"""
import json
import sys

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Wnck", "3.0")
from gi.repository import Gdk, GdkX11, Gtk, Wnck  # noqa: E402


def _monitor(window) -> int:
    x, y, w, h = window.get_geometry()
    display = Gdk.Display.get_default()
    found = display.get_monitor_at_point(x + w // 2, y + h // 2)
    return next((n for n in range(display.get_n_monitors()) if display.get_monitor(n) == found), 0)


def _screen():
    Wnck.set_client_type(Wnck.ClientType.PAGER)
    screen = Wnck.Screen.get_default()
    screen.force_update()
    return screen


def _normal(screen) -> list:
    return [w for w in screen.get_windows() if w.get_window_type() == Wnck.WindowType.NORMAL]


def listed(screen) -> list:
    return [{"id": w.get_xid(), "title": w.get_name(), "app": w.get_class_group_name() or "", "pid": w.get_pid(),
             "monitor": _monitor(w), "focused": w.is_active(), "minimized": w.is_minimized()} for w in _normal(screen)]


def act(screen, what: str, number: int):
    window = next((w for w in _normal(screen) if w.get_xid() == number), None)
    if window is None:
        return None
    time = GdkX11.x11_get_server_time(Gdk.get_default_root_window())
    {"activate": lambda: window.activate(time), "close": lambda: window.close(time),
     "minimize": window.minimize}[what]()
    for _ in range(20):                       # the request only leaves once the main loop has turned
        Gtk.main_iteration_do(False)
    Gdk.Display.get_default().sync()
    return True


def main() -> None:
    ask = json.load(sys.stdin)
    screen = _screen()
    json.dump(listed(screen) if ask["op"] == "list" else act(screen, ask["op"], ask["id"]), sys.stdout)


if __name__ == "__main__":
    main()
