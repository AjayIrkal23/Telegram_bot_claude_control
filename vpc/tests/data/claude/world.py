"""The real agent with the area `claude`, the bot's real program and a real tmux, but with a home folder, a tmux server and
the programs `claude` and `gh` of the test's own. The bot's server `claude-rc`, his login and his settings are never met."""
import asyncio
import json
import os
import subprocess
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

import pytest
from leftovers import end_server, guard, programs, release
from test_agent_core_world import World

from vpc.agent.areas import claude as area
from vpc.agent.claude import bot
from vpc.agent.term.claude import key as mark

BIN = Path(__file__).parent / "bin"
CMD = "claude remote-control --spawn same-dir --permission-mode bypassPermissions"
NASTY = ("a b", "x;", "#(touch hacked)", "ünï")


class Home:
    def __init__(self, path: Path, socket: str):
        self.path, self.socket, self.code, self.fake = path, socket, path / "CODE_FILES", path / "fake"
        self.scopes: list[str] = []             # those that the agent has made for this test

    def tmux(self, *args: str) -> str:
        return subprocess.run(["tmux", "-u", "-L", self.socket, *args], capture_output=True, text=True, timeout=10).stdout

    def sessions(self) -> list[str]:
        return self.tmux("list-sessions", "-F", "#{session_name}").splitlines()

    def set(self, name: str, text: str | None) -> None:
        """What the fake programs shall do."""
        file = self.fake / name
        file.write_text(text) if text is not None else file.unlink(missing_ok=True)

    def ran(self, name: str = "ran") -> list[str]:
        file = self.fake / name
        return file.read_text().splitlines() if file.exists() else []

    def chat(self, folder: Path, chat: str, title: str, mtime: int) -> None:
        """A past chat of `folder`, as Claude leaves it."""
        kept = self.path / ".claude/projects" / "".join(c if c.isascii() and c.isalnum() else "-" for c in str(folder))
        kept.mkdir(parents=True, exist_ok=True)
        entry = {"type": "user", "cwd": str(folder), "message": {"content": title}}
        (kept / f"{chat}.jsonl").write_text(json.dumps(entry, separators=(",", ":")) + "\n")
        os.utime(kept / f"{chat}.jsonl", (mtime, mtime))


@pytest.fixture
def home(monkeypatch, tmp_path):
    here = Home(tmp_path / "home", f"vpct-{uuid.uuid4().hex[:8]}")
    for folder in ("CODE_FILES/GO_UDP", "CODE_FILES/other", ".local/bin", "fake", *(f"CODE_FILES/{name}" for name in NASTY)):
        (here.path / folder).mkdir(parents=True)
    for program in BIN.iterdir():
        (here.path / ".local/bin" / program.name).symlink_to(program)
    (here.path / ".bash_profile").write_text('export PATH="$HOME/.local/bin:$PATH"\n')
    for name, value in {"HOME": str(here.path), "SHELL": "/bin/bash", "LANG": "C.UTF-8", "VPC_TEST": "1",
                        "CLAUDE_RC_SOCKET": here.socket, "PATH": "/usr/bin:/bin"}.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "123:never-handed-on")
    scope = bot.scope
    monkeypatch.setattr(bot, "scope", lambda name, *more: here.scopes.append(name) or scope(name, *more))
    guarding = guard(here.socket)
    yield here
    end_server(here.socket)
    release(guarding)
    if here.scopes:         # where the inotify watches of a PC are used up, systemd never hears that one has emptied, and keeps it
        subprocess.run(["systemctl", "--user", "stop", "--no-block", *here.scopes], capture_output=True, timeout=30, check=False)
    left = programs(here.path)
    assert not left, "a test leaves nothing running"


@asynccontextmanager
async def desk(home: Home, **config):
    """The agent, and a browser that is unlocked: `w.b`."""
    given = {"projects_roots": [str(home.code)], "bot": {"env": str(home.path / "bot.env"), "claude_cmd": CMD}} | config
    async with World(areas={"claude": area}, **given) as w:
        w.root.answers["read"] = []
        w.b = await w.browser(unlocked=True)
        yield w


def scenario(work):
    """@scenario async def test_x(w, home): … runs at such a desk."""
    def test(home):
        async def run():
            async with desk(home) as w:
                await work(w, home)
        asyncio.run(run())
    test.__name__, test.__doc__ = work.__name__, work.__doc__
    return test


async def do(w, act: str, seconds: float = 20, **args):
    """The answer of an action, which has to be a good one."""
    answer = await w.b.ask("req", seconds, act=act, args=args)
    assert answer["ok"], answer
    return answer["data"]


async def refused(w, act: str, seconds: float = 20, **args) -> dict:
    answer = await w.b.ask("req", seconds, act=act, args=args)
    assert not answer["ok"], answer
    return answer


async def ended(w, answer: dict, seconds: float = 40) -> dict:
    """The job of this answer, when it is over."""
    assert set(answer) == {"job"}
    job, end = w.app.jobs.all[answer["job"]], asyncio.get_running_loop().time() + seconds
    while job["state"] == "running":
        assert asyncio.get_running_loop().time() < end, job
        await asyncio.sleep(0.02)
    return job


async def opened(w, name: str, chat: str | None = None) -> dict:
    """Starts Claude there -> the row that the job leaves."""
    job = await ended(w, await do(w, "claude.open", name=name, **({"chat": chat} if chat else {})))
    row, = job["rows"]
    return row


async def topic(w, name: str, **args):
    """One reading of a topic, as the browser gets it."""
    answer = await w.b.ask("sub", topic=name, args=args)
    assert answer["ok"], answer
    data = (await w.b.until(lambda m: m["t"] == "ev" and m["id"] == answer["id"], 10))["data"]
    await w.b.send(t="unsub", id=answer["id"])
    return data


def key_of(name: str) -> str:
    return mark(name)
