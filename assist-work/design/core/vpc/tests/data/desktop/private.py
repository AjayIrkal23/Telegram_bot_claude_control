"""A desktop environment that reaches nothing of the real one: a keyfile in place of dconf, folders of its own and no
D-Bus. Every test that writes a setting takes it, and `tripwire` fails a test whose helper would get any other."""
from pathlib import Path


def private_env(tmp: Path) -> dict:
    for name in ("home", "config", "data", "run", "cache"):
        (tmp / name).mkdir(exist_ok=True)
    return {"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8", "HOME": str(tmp / "home"), "USER": "tester",
            "XDG_CONFIG_HOME": str(tmp / "config"), "XDG_DATA_HOME": str(tmp / "data"),
            "XDG_CACHE_HOME": str(tmp / "cache"), "XDG_RUNTIME_DIR": str(tmp / "run"), "XDG_DATA_DIRS": "/usr/share",
            "GSETTINGS_BACKEND": "keyfile"}


def keyfile(tmp: Path) -> Path:
    return tmp / "config" / "glib-2.0" / "settings" / "keyfile"


def tripwire(env: dict) -> None:
    """A write to dconf would change the desktop of whoever works at this PC."""
    assert env and env.get("GSETTINGS_BACKEND") == "keyfile", "the helper would write into the real dconf"
    assert "DBUS_SESSION_BUS_ADDRESS" not in env, "the helper could reach the real session bus"
