"""What the tests of the editor share: the real agent with the area `code`, repositories in a scratch folder with a home of
their own, never his. No tests in here."""
import asyncio
import os
import signal
import subprocess
from contextlib import suppress
from pathlib import Path

from test_agent_core_world import World, eventually

from vpc.agent.areas import code


class Repo:
    """A repository of the test. It is written with the home folder of the test, so nothing of his settings is in it."""

    def __init__(self, root: Path, home: Path):
        self.root, self.home = root, home
        root.mkdir(parents=True, exist_ok=True)
        self.git("init", "-q", "-b", "main")

    def git(self, *args: str, fails: bool = False) -> str:
        env = {"HOME": str(self.home), "PATH": "/usr/bin:/bin", "LC_ALL": "C.UTF-8"}
        child = subprocess.Popen(["git", "-C", str(self.root), "-c", "user.name=Test", "-c", "user.email=test@example.org", *args],
                                 env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, start_new_session=True)
        try:
            out, err = child.communicate(timeout=120)       # only against one that hangs: `add` of 50,000 files takes 14 s under load
        finally:
            with suppress(ProcessLookupError):
                os.killpg(child.pid, signal.SIGKILL)        # a `git fetch` that plain git has started can go on for hours
        assert fails or child.returncode == 0, err
        return out

    def write(self, name: str, text: str) -> Path:
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="")
        return path

    def commit(self, **files: str) -> None:
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "one")


def scenario(work):
    """async def test(w, tmp_path): `w` is the agent, `w.b` an unlocked browser, `w.home` his home folder of the test."""
    def test(tmp_path, monkeypatch):
        home = tmp_path / "home"
        home.mkdir()
        monkeypatch.setenv("HOME", str(home))
        monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)

        async def run():
            roots = [str(home / "CODE_FILES")]
            os.mkdir(roots[0])
            async with World(areas={"code": code}, env={"HOME": str(home)}, projects_roots=roots) as w:
                w.home, w.b, w.patch = home, await w.browser(unlocked=True), monkeypatch
                await work(w, tmp_path)
        asyncio.run(run())
    test.__name__, test.__doc__ = work.__name__, work.__doc__
    return test


async def do(w, act: str, **args):
    answer = await w.b.req(act, **args)
    assert answer["ok"], answer
    return answer["data"]


async def refused(w, act: str, **args) -> tuple[str, str | None]:
    answer = await w.b.req(act, **args)
    assert not answer["ok"], answer
    return answer["code"], answer["extra"].get("reason")


async def topic(w, name: str, **args):
    """The first reading of a topic, or the answer that says why there is none."""
    answer = await w.b.ask("sub", topic=name, args=args)
    first = await w.b.until(lambda m: m["t"] in ("ev", "res") and m["id"] == answer["id"], 15)
    await w.b.send(t="unsub", id=answer["id"])
    return first.get("data") or first


async def search(w, root, q: str, seconds: float = 30, **more) -> dict:
    """The finished job of a search."""
    args = {"case": True, "word": False, "regex": False, "only": []} | more
    answer = await do(w, "code.search", root=str(root), q=q, **args)
    assert set(answer) == {"job"}
    await eventually(lambda: w.app.jobs.all[answer["job"]]["state"] != "running", seconds)
    return w.app.jobs.all[answer["job"]]
