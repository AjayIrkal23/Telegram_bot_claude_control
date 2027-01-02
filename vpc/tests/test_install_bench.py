"""A Setup on a made-up PC with a Telegram, a front and a root part that are stand-ins. No tests in here."""
from pathlib import Path
from types import SimpleNamespace

import pytest
from installfakes import Bench
from test_install_world import Front, Programs, fake, made_pc, server_line  # noqa: F401 - `fake` is a fixture

from vpc.install import facts, reach, remote
from vpc.install.setup import Setup

PIN, PASSWORD = "k3v9-pq7", "a long sentence that nobody guesses"
BUILD = "2026-12-25.1"


def made_release(folder: Path, build: str = BUILD):
    """The package as the planner's tests make it."""
    return Bench.make_release(SimpleNamespace(path=lambda path: folder / path.lstrip("/")), build)


class Root:
    """The other end of the socket: it remembers what it was asked."""

    def __init__(self):
        self.asked, self.at, self.ended, self.asks, self.rows = [], "running", None, None, []

    def state(self):
        at = self.at
        if self.ended and at == "running":                      # as serve.Running: a run that has ended is not running
            at = "done" if self.ended == "ok" else "failed"
        return {"at": at, "kind": self.kind, "step": 1, "of": 3, "say": "Making /etc/vpc"}

    def progress(self, after=0, wait=0):
        found = {"rows": self.rows or [{"n": 1, "state": "done", "say": "Making /etc/vpc"}], "ended": self.ended,
                 "seen": after + 1}
        return found | ({"asks": self.asks} if self.asks else {})

    def tests(self):
        return {"rows": [{"id": "bot", "say": "The bot answers.", "state": "works"}]}

    def retest(self, id):  # noqa: A002
        return {"id": id, "say": id, "state": "works"}

    def pair(self):
        return {"code": "AAAAABBBBBCCCCCDDDDDEEEEEF", "expires": 1_900_000_000}

    def log(self):
        return "the log"

    def secret(self, id, value):  # noqa: A002
        self.asked.append(("secret", id, value))
        self.asks = None

    def stop(self):
        self.asked.append(("stop",))

    def end(self):
        self.asked.append(("end",))


class World:
    def __init__(self, tmp_path: Path, monkeypatch, root_part: Root | None = None, **programs):
        self.root = made_pc(tmp_path / "pc")
        self.release = made_release(tmp_path / "release")
        self.front = Front(tmp_path)
        self.programs = Programs(**programs)
        self.part, self.launched = root_part or Root(), []
        monkeypatch.setattr(reach, "CONNECT", self.front.connect)
        monkeypatch.setattr(reach, "online", lambda *_: True)
        monkeypatch.setattr(reach, "config_of", lambda *a, **k: None)
        monkeypatch.setattr(remote, "SOCK", str(tmp_path / "no.sock"))

    def launch(self, kind, user, answers, front, staging, purge, sock=None):
        self.launched.append(SimpleNamespace(kind=kind, user=user, answers=answers, front=front, staging=staging,
                                             purge=purge))
        self.part.kind = kind
        return self.part

    def setup(self, **more) -> Setup:
        return Setup(self.release, root=self.root, run=self.programs,
                     look=lambda: facts.facts(self.root, self.programs), launch=self.launch, sock=remote.SOCK, **more)

    def line(self) -> str:
        return server_line(self.front.sha256)

    def close(self) -> None:
        self.front.close()


@pytest.fixture
def world(tmp_path, monkeypatch, fake):  # noqa: F811
    found = World(tmp_path, monkeypatch)
    found.telegram = fake
    yield found
    found.close()


def tap_start(world, setup, user: int = 7) -> dict:
    """He scans the code on his phone."""
    started = setup.start()
    world.telegram.tell(f"/start {started['link'].rpartition('=')[2]}", user)
    world.telegram.before = (None, -9.0)
    return setup.start()
