"""The display of the desktop for what claude starts: girni runs X11, mercy Wayland, and a PC may have nobody logged in."""
from pathlib import Path

import pytest

import sessions
import terminal_env


@pytest.fixture
def desk(tmp_path: Path, monkeypatch):
    runtime, screens = tmp_path / "run", tmp_path / "x11"
    runtime.mkdir(), screens.mkdir()
    monkeypatch.setattr(terminal_env, "RUNTIME", runtime)
    monkeypatch.setattr(terminal_env, "X_SOCKETS", screens)
    return runtime, screens


def display() -> dict[str, str]:
    env = sessions.login_env()
    return {k: env[k] for k in ("WAYLAND_DISPLAY", "DISPLAY", "XAUTHORITY") if k in env}


def x11(runtime: Path) -> Path:
    (runtime / "gdm").mkdir()
    (runtime / "gdm" / "Xauthority").touch()
    return runtime / "gdm" / "Xauthority"


def test_a_desktop_on_x11(desk):
    runtime, screens = desk
    key = x11(runtime)
    (screens / "X1").touch()
    assert display() == {"DISPLAY": ":1", "XAUTHORITY": str(key)}


def test_the_lowest_screen_of_his_own_counts(desk):
    runtime, screens = desk
    x11(runtime)
    for name in ("X10", "X2", "Xnot-a-number"):
        (screens / name).touch()
    assert display()["DISPLAY"] == ":2"


def test_a_desktop_on_wayland_as_before(desk):
    runtime, screens = desk
    for file in (runtime / "wayland-0", runtime / ".mutter-Xwaylandauth.AB12", screens / "X0"):
        file.touch()
    assert display() == {"WAYLAND_DISPLAY": "wayland-0", "DISPLAY": ":0", "XAUTHORITY": str(runtime / ".mutter-Xwaylandauth.AB12")}


def test_no_display_while_nobody_is_at_a_desktop(desk):
    runtime, screens = desk
    (screens / "X0").touch()                      # a screen, but he has no desktop's key: the login window's
    assert display() == {}
    x11(runtime)
    (screens / "X0").unlink()
    assert display() == {}
