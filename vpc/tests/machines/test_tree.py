"""What the snapshot of a column gets (tree.py), on a machine that only notes what it is told."""
import asyncio
import json

from vpc.install import releasefile
from vpc.tests.machines import image, told, tree


class Noting:
    def __init__(self, session: str):
        self.data, self.ran = {"ubuntu": "26.04", "desktop": True, "session": session}, []

    async def run(self, cmd, user="root", timeout=60):
        self.ran.append((user, cmd))
        if "gnome-shell --version" in cmd:
            return 0, "GNOME Shell 50.1\n", ""
        return 0, '{"ok": null}\n' if "calls_user.py" in cmd else "", ""

    async def put(self, source, target) -> None:
        pass


def extensions(monkeypatch, session: str) -> list:
    """(user, what calls_user.py of the setup was told) for each call of the snapshot."""
    monkeypatch.setattr(releasefile, "release", lambda _: releasefile.Release("2026-12-25.1", tree.REPO, {}, []))
    monkeypatch.setattr(tree, "package", lambda to: (to, "x"))
    monkeypatch.setattr(tree, "wheels", lambda *_: tree.REPO)
    monkeypatch.setattr(told, "settings", lambda *_: {})
    monkeypatch.setattr(image, "identity", lambda: {"pin": "246810"})
    m = Noting(session)
    asyncio.run(tree.install(m))
    return [(user, json.loads(cmd.split("echo '", 1)[1].split("' |", 1)[0])) for user, cmd in m.ran
            if "calls_user.py" in cmd]


def test_a_wayland_snapshot_has_the_gnome_extension_and_an_x11_one_has_none(monkeypatch):
    (user, asked), = extensions(monkeypatch, "wayland")
    assert (user, asked["name"], asked["args"]["on"]) == ("tester", "extension", True)
    assert asked["args"]["from"] == "/opt/vpc/vpc/extension/gnome-46"      # the folder that names GNOME 50
    assert extensions(monkeypatch, "x11") == []
